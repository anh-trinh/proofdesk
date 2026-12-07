"""GitHub OIDC deploy roles: only this repository's environments may assume them (threat T16)."""

import copy
import json
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from aws_cdk import App
from aws_cdk.assertions import Template
from cdk_nag import AwsSolutionsChecks

from proofdesk_infra import ProofdeskGithubOidcStack

ISSUER = "token.actions.githubusercontent.com"
# Immutable subject (owner and repository IDs), as GET repos/{repo}/actions/oidc/customization/sub
# reports it; the mutable form repo:anh-trinh/proofdesk must not match.
SUBJECT_PREFIX = "repo:anh-trinh@13479665/proofdesk@1451097907"
BOOTSTRAP_ROLES = ("deploy", "file-publishing", "image-publishing", "lookup")
ENVIRONMENTS = ("dev", "prod")


def assert_trusts_only(trust: dict[str, Any], provider_id: str, environment: str) -> None:
    """Fail unless the trust policy lets only `environment` of this repository assume the role."""
    statements = trust["Statement"]
    assert len(statements) == 1
    statement = statements[0]
    assert statement["Effect"] == "Allow"
    assert statement["Action"] == "sts:AssumeRoleWithWebIdentity"
    assert statement["Principal"] == {"Federated": {"Ref": provider_id}}
    # StringEquals only: StringLike would let a wildcard in sub match other repositories.
    assert statement["Condition"] == {
        "StringEquals": {
            f"{ISSUER}:aud": "sts.amazonaws.com",
            f"{ISSUER}:sub": f"{SUBJECT_PREFIX}:environment:{environment}",
        }
    }


def render(value: Any) -> Any:
    """Flatten Fn::Join and pseudo-parameter refs into a readable string such as ${AWS::Region}."""
    if isinstance(value, dict) and "Fn::Join" in value:
        separator, parts = value["Fn::Join"]
        return separator.join(render(part) for part in parts)
    if isinstance(value, dict) and set(value) == {"Ref"} and value["Ref"].startswith("AWS::"):
        return "${" + value["Ref"] + "}"
    return value


def all_statements(template: Mapping[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("Statement"), list):
                found.extend(node["Statement"])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(template)
    return found


@pytest.fixture(scope="module")
def template() -> Template:
    return Template.from_stack(ProofdeskGithubOidcStack(App(), "GithubOidc"))


@pytest.fixture(scope="module")
def provider_id(template: Template) -> str:
    providers = template.find_resources("AWS::IAM::OIDCProvider")
    assert len(providers) == 1
    return next(iter(providers))


@pytest.fixture(scope="module")
def roles(template: Template) -> dict[str, dict[str, Any]]:
    resources = template.find_resources("AWS::IAM::Role")
    return {role["Properties"]["RoleName"]: role["Properties"] for role in resources.values()}


def test_provider_trusts_github_tokens_for_sts(template: Template) -> None:
    template.has_resource_properties(
        "AWS::IAM::OIDCProvider",
        {"Url": f"https://{ISSUER}", "ClientIdList": ["sts.amazonaws.com"]},
    )


def test_only_the_two_deploy_roles_exist(roles: dict[str, dict[str, Any]]) -> None:
    assert set(roles) == {f"proofdesk-deploy-{env}" for env in ENVIRONMENTS}


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_role_trusts_only_its_environment_of_this_repository(
    roles: dict[str, dict[str, Any]], provider_id: str, environment: str
) -> None:
    trust = roles[f"proofdesk-deploy-{environment}"]["AssumeRolePolicyDocument"]

    assert_trusts_only(trust, provider_id, environment)


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_role_session_lasts_at_most_one_hour(
    roles: dict[str, dict[str, Any]], environment: str
) -> None:
    assert roles[f"proofdesk-deploy-{environment}"]["MaxSessionDuration"] == 3600


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_role_may_only_assume_the_named_cdk_bootstrap_roles(
    roles: dict[str, dict[str, Any]], environment: str
) -> None:
    policies = roles[f"proofdesk-deploy-{environment}"]["Policies"]
    statements = [s for policy in policies for s in policy["PolicyDocument"]["Statement"]]

    assert len(statements) == 1
    assert statements[0]["Effect"] == "Allow"
    assert statements[0]["Action"] == "sts:AssumeRole"
    assert sorted(render(arn) for arn in statements[0]["Resource"]) == sorted(
        "arn:${AWS::Partition}:iam::${AWS::AccountId}:role/"
        f"cdk-hnb659fds-{name}-role-${{AWS::AccountId}}-${{AWS::Region}}"
        for name in BOOTSTRAP_ROLES
    )


def test_no_statement_uses_a_wildcard(template: Template) -> None:
    statements = all_statements(template.to_json())

    assert statements
    for statement in statements:
        for key in ("Action", "Resource"):
            values = statement.get(key, [])
            values = values if isinstance(values, list) else [values]
            assert all("*" not in json.dumps(value) for value in values), statement


@pytest.mark.parametrize(
    "weaken",
    [
        pytest.param(lambda c: c["StringEquals"].pop(f"{ISSUER}:sub"), id="sub-missing"),
        pytest.param(lambda c: c["StringEquals"].pop(f"{ISSUER}:aud"), id="aud-missing"),
        pytest.param(lambda c: c.update(StringLike=c.pop("StringEquals")), id="string-like"),
        pytest.param(
            lambda c: c["StringEquals"].update(
                {f"{ISSUER}:sub": "repo:anh-trinh/proofdesk:environment:dev"}
            ),
            id="mutable-sub",
        ),
    ],
)
def test_check_rejects_a_weakened_trust_policy(
    roles: dict[str, dict[str, Any]],
    provider_id: str,
    weaken: Callable[[dict[str, Any]], object],
) -> None:
    trust = copy.deepcopy(roles["proofdesk-deploy-dev"]["AssumeRolePolicyDocument"])
    weaken(trust["Statement"][0]["Condition"])

    with pytest.raises(AssertionError):
        assert_trusts_only(trust, provider_id, "dev")


def test_check_rejects_the_other_environment(
    roles: dict[str, dict[str, Any]], provider_id: str
) -> None:
    trust = roles["proofdesk-deploy-dev"]["AssumeRolePolicyDocument"]

    with pytest.raises(AssertionError):
        assert_trusts_only(trust, provider_id, "prod")


def test_cdk_nag_reports_no_unsuppressed_error() -> None:
    app = App()
    stack = ProofdeskGithubOidcStack(app, "GithubOidc")

    report = AwsSolutionsChecks(app).validate_scope(stack)

    assert report.success, [violation.rule_name for violation in report.violations]
