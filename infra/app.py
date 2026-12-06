"""CDK entry point. Pick the stage with `cdk synth -c stage=prod`; the default is dev."""

from aws_cdk import App, Validations
from cdk_nag import AwsSolutionsChecks

from proofdesk_infra import ProofdeskFoundationStack

app = App()
stage = str(app.node.try_get_context("stage") or "dev")
ProofdeskFoundationStack(app, f"ProofdeskFoundation-{stage}", stage=stage)
Validations.of(app).add_plugins(AwsSolutionsChecks(app))
app.synth()
