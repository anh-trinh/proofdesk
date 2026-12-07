---
status: accepted
date: 2026-12-07
decision-makers: Anh Trinh
---

# Define the AWS infrastructure with AWS CDK in Python

## Context and Problem Statement

Milestone 2 creates the first real AWS resources: deploy roles, storage, queues and Lambda
functions. The business logic is Python 3.14 ([ADR-0017](0017-python-314-for-business-logic.md))
and the web app will be TypeScript. One person maintains the project. Which tool and language
should define the infrastructure, so that it is tested and checked in CI before any deploy?

## Decision Drivers

* NFR-03: under 5 USD of infrastructure per month, so no extra paid service for state or
  pipelines.
* NFR-07: CI blocks a merge on red, so infrastructure needs unit tests and a security check that
  run without AWS credentials.
* No `*` in IAM actions or resources (CLAUDE.md), checked by a tool, not only by review.
* One person maintains the project: fewer toolchains means less to learn and update.

## Considered Options

* AWS CDK in Python
* AWS CDK in TypeScript
* OpenTofu

## Decision Outcome

Chosen option: "AWS CDK in Python", because it ties with CDK in TypeScript on the weighted score
and keeps one toolchain (uv, ruff, mypy, pytest) for both the code and the infrastructure tests.

The options were scored from 1 (poor) to 5 (strong), with the same criteria and weights as
ADR-0017:

| Criterion | Weight | CDK Python | CDK TypeScript | OpenTofu |
| --- | --- | --- | --- | --- |
| Fit to requirements and NFRs | 25% | 5 | 4 | 3 |
| Security | 20% | 4 | 4 | 4 |
| Cost at demo and at 100 users | 15% | 5 | 5 | 4 |
| Maintainability | 15% | 4 | 5 | 4 |
| How well AI coding tools handle it | 10% | 4 | 5 | 4 |
| Performance | 10% | 3 | 3 | 3 |
| Adoption and hiring demand | 5% | 4 | 4 | 5 |
| **Weighted score** | | **4.30** | **4.30** | **3.70** |

### Consequences

* Good, because the same `make check` runs the domain tests and the infrastructure tests, and
  cdk-nag `AwsSolutionsChecks` runs inside pytest.
* Good, because CloudFormation holds the state: no state bucket or lock table to run.
* Bad, because CDK runs on jsii, so every synth and test also needs Node.js and the CDK CLI. The
  CLI is pinned in `infra/package.json` with a lockfile and updated by Dependabot.
* Bad, because Python has fewer CDK examples than TypeScript.
* Bad, because cdk-nag 3 runs as a CDK policy validation plugin, an API AWS marks experimental.
  Acknowledgements use `Validations.of(...).acknowledge(id=..., reason=...)`, not the v2
  `NagSuppressions`.

### Confirmation

`infra/tests/test_foundation.py` fails when the default tags are missing or when cdk-nag reports
an unacknowledged finding. The CI job `infra` runs `make infra-test` and `make infra-synth` on
every pull request, with no AWS credentials, and the `main` ruleset requires it.

## Pros and Cons of the Options

### AWS CDK in Python

* Good, because it shares uv, ruff, mypy and pytest with the business logic.
* Good, because constructs such as `grant_*` write least-privilege IAM policies.
* Bad, because the Python bindings run the TypeScript library through jsii, which adds Node.js
  and startup time to every test run.

### AWS CDK in TypeScript

* Good, because it is the first-class CDK language, with the most examples.
* Good, because the web app will also be TypeScript.
* Bad, because infrastructure tests would need a second toolchain (npm, a TypeScript test runner
  and linter) before the web app exists.

### OpenTofu

* Good, because it is open source, works across providers and is widely adopted.
* Bad, because it needs a remote state backend with locking.
* Bad, because the same serverless resources take more code than CDK L2 constructs.

## More Information

* Issue #97
* [ADR-0017](0017-python-314-for-business-logic.md): Python 3.14 for the business logic
* [Testing CDK applications](https://docs.aws.amazon.com/cdk/v2/guide/testing.html)
* [cdk-nag](https://github.com/cdklabs/cdk-nag)
