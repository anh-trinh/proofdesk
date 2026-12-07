import pytest
from aws_cdk import App
from cdk_nag import AwsSolutionsChecks

from proofdesk_infra import ProofdeskFoundationStack


@pytest.mark.parametrize("stage", ["dev", "prod"])
def test_stack_carries_the_default_tags(stage: str) -> None:
    stack = ProofdeskFoundationStack(App(), "Foundation", stage=stage)

    assert stack.tags.tag_values() == {
        "project": "proofdesk",
        "environment": stage,
        "owner": "anh-trinh",
    }


def test_cdk_nag_reports_no_unsuppressed_error() -> None:
    app = App()
    stack = ProofdeskFoundationStack(app, "Foundation", stage="dev")

    # cdk-nag 3 runs as a CDK policy validation plugin; validate_scope is its test entry point.
    report = AwsSolutionsChecks(app).validate_scope(stack)

    assert report.success, [violation.rule_name for violation in report.violations]


def test_rejects_an_unknown_stage() -> None:
    with pytest.raises(ValueError, match="Unknown stage"):
        ProofdeskFoundationStack(App(), "Foundation", stage="prd")
