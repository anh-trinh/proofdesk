"""Deploy roles that GitHub Actions assumes through OIDC, so no AWS access key lives in GitHub."""

from typing import Any

from aws_cdk import DefaultStackSynthesizer, Duration, Stack
from aws_cdk import aws_iam as iam
from constructs import Construct

ISSUER = "token.actions.githubusercontent.com"
AUDIENCE = "sts.amazonaws.com"
REPOSITORY = "anh-trinh/proofdesk"
# The repository uses GitHub's immutable OIDC subject: owner and repository IDs follow the names,
# so a new repository that reuses the name cannot match. Source:
# GET repos/anh-trinh/proofdesk/actions/oidc/customization/sub (sub_claim_prefix).
SUBJECT_PREFIX = "repo:anh-trinh@13479665/proofdesk@1451097907"
ENVIRONMENTS = ("dev", "prod")
# The roles `cdk bootstrap` creates; deploying through them is all CI needs.
BOOTSTRAP_ROLES = ("deploy", "file-publishing", "image-publishing", "lookup")


class ProofdeskGithubOidcStack(Stack):
    """One GitHub OIDC provider per account and one deploy role per GitHub environment."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)
        provider = iam.OidcProviderNative(
            self, "GithubProvider", url=f"https://{ISSUER}", client_ids=[AUDIENCE]
        )
        qualifier = DefaultStackSynthesizer.DEFAULT_QUALIFIER
        bootstrap_role_arns = [
            self.format_arn(
                service="iam",
                region="",
                resource="role",
                resource_name=f"cdk-{qualifier}-{name}-role-{self.account}-{self.region}",
            )
            for name in BOOTSTRAP_ROLES
        ]
        for environment in ENVIRONMENTS:
            iam.Role(
                self,
                f"Deploy{environment.capitalize()}Role",
                role_name=f"proofdesk-deploy-{environment}",
                description=f"GitHub Actions deploys {REPOSITORY} to {environment}",
                # StringEquals, never StringLike: the sub must name this repository's environment.
                assumed_by=iam.OpenIdConnectPrincipal(
                    provider,
                    conditions={
                        "StringEquals": {
                            f"{ISSUER}:aud": AUDIENCE,
                            f"{ISSUER}:sub": f"{SUBJECT_PREFIX}:environment:{environment}",
                        }
                    },
                ),
                max_session_duration=Duration.hours(1),
                inline_policies={
                    "AssumeCdkBootstrapRoles": iam.PolicyDocument(
                        statements=[
                            iam.PolicyStatement(
                                actions=["sts:AssumeRole"], resources=bootstrap_role_arns
                            )
                        ]
                    )
                },
            )
