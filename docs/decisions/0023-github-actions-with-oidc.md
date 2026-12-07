---
status: accepted
date: 2026-12-07
decision-makers: Anh Trinh
---

# Deploy from GitHub Actions with OIDC roles and an approval for prod

## Context and Problem Statement

From Milestone 2, CI deploys the CDK stacks ([ADR-0008](0008-aws-cdk-in-python.md)) to AWS. A
deploy needs AWS credentials, and anything that can read those credentials can change the
account. One person maintains the project, so nobody rotates keys on a schedule. How should the
pipeline get AWS credentials, and what stops a deploy to prod that nobody approved?

## Decision Drivers

* No long-lived AWS secret stored in GitHub (playbook 6.4, threat T16 in
  [the threat model](../threat-model.md)).
* Only this repository, and only the named environment, may obtain deploy credentials.
* NFR-03: under 5 USD of infrastructure per month, so no paid pipeline service.
* A deploy to prod waits for a human approval.
* One person maintains the project: one place for CI and CD.

## Considered Options

* GitHub Actions with OIDC deploy roles and a GitHub environment approval for prod
* AWS CodePipeline with CodeBuild
* GitHub Actions with an IAM user's access keys stored as GitHub secrets

## Decision Outcome

Chosen option: "GitHub Actions with OIDC deploy roles and a GitHub environment approval for
prod", because CI gets credentials that expire within an hour, no secret is stored anywhere,
and the trust policy names this repository and one environment per role.

`ProofdeskGithubOidcStack` holds one OIDC provider for `token.actions.githubusercontent.com`
and two roles, `proofdesk-deploy-dev` and `proofdesk-deploy-prod`. Each trust policy uses
`StringEquals` on `aud` = `sts.amazonaws.com` and on
`sub` = `repo:anh-trinh@13479665/proofdesk@1451097907:environment:<env>`, so a token from
another repository, a fork, a branch job without an environment, or the other environment
cannot assume the role. The repository uses GitHub's immutable OIDC subject, which adds the
owner and repository IDs: a new repository that takes over the name `anh-trinh/proofdesk`
after a rename or deletion gets other IDs and cannot assume the role either (issue #109). A
role may only assume the four CDK bootstrap roles of its account and region. The `prod`
environment requires the maintainer's review and accepts only `v*` tags.

### Consequences

* Good, because there is no access key to leak or rotate; a session lasts at most one hour.
* Good, because CI and CD stay in GitHub Actions, with the same pinned actions and rulesets.
* Good, because the trust conditions are unit tested and checked by cdk-nag before deploy.
* Bad, because the CDK bootstrap roles are broad by design (CloudFormation with administrator
  rights by default), so a deploy role can change most of the account. The trust policy and
  the prod approval are the controls; a custom bootstrap execution policy can narrow it later.
* Bad, because the environments, their reviewers and the `AWS_DEPLOY_ROLE_ARN` variables live
  in GitHub settings, outside the repository. The operator creates them after deploying the
  stack.
* Bad, because the OIDC stack is deployed once by hand from the operator's machine: the
  pipeline cannot create the roles it uses. It could still change them, because the CDK
  bootstrap execution role has administrator rights, so deploy workflows name their stacks
  and never deploy `ProofdeskGithubOidcStack`.

### Confirmation

`infra/tests/test_github_oidc.py` fails when a trust policy drops the `aud` or `sub`
condition, uses `StringLike`, names another environment, or when any statement uses `*`. The
manual workflow `oidc-check` prints the assumed-role ARN for a chosen environment.

## Pros and Cons of the Options

### GitHub Actions with OIDC deploy roles

* Good, because credentials are short-lived and scoped by the token's claims.
* Good, because GitHub environments give approvals and tag rules at no cost.
* Bad, because a mistake in the `sub` condition (for example a wildcard) would open the role to
  other repositories, so the condition needs a test.

### AWS CodePipeline with CodeBuild

* Good, because credentials never leave AWS.
* Bad, because it is a second CI system to configure and keep in step with GitHub Actions.
* Bad, because a V2 pipeline is billed per action minute and CodeBuild per build minute, which
  works against NFR-03.

### IAM user access keys as GitHub secrets

* Good, because it is the simplest to set up.
* Bad, because the keys never expire, and anyone who can read the secret or run a workflow
  that uses it can deploy.
* Bad, because it fails the playbook rule and threat T16.

## More Information

* Issue #106
* Issue #109: the trust policy uses the immutable subject
* [ADR-0008](0008-aws-cdk-in-python.md): AWS CDK in Python
* [Configuring OpenID Connect in Amazon Web Services](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
* [aws-actions/configure-aws-credentials](https://github.com/aws-actions/configure-aws-credentials)
