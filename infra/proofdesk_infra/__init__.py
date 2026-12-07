"""ProofDesk AWS infrastructure."""

from typing import Any

from aws_cdk import Stack
from constructs import Construct

from proofdesk_infra.github_oidc import ProofdeskGithubOidcStack

__all__ = ["ProofdeskFoundationStack", "ProofdeskGithubOidcStack"]


class ProofdeskFoundationStack(Stack):
    """Shared foundation for one stage. Empty until Milestone 2 adds resources."""

    def __init__(self, scope: Construct, construct_id: str, *, stage: str, **kwargs: Any) -> None:
        if stage not in ("dev", "prod"):
            raise ValueError(f"Unknown stage {stage!r}; expected dev or prod")
        # Stack tags reach every taggable resource at deploy time (cost allocation, ownership).
        tags = {"project": "proofdesk", "environment": stage, "owner": "anh-trinh"}
        super().__init__(scope, construct_id, tags=tags, **kwargs)
