---
status: accepted
date: 2026-12-05
decision-makers: Anh Trinh
---

# Write the business logic in Python 3.14

## Context and Problem Statement

The domain core already exists in Python (pull requests #34 to #41, and #75), and the web app
will be written in TypeScript. No infrastructure exists yet, so changing the language or the
runtime version is as cheap now as it will ever be. Which language and version should the
business logic use on AWS Lambda (arm64)?

## Decision Drivers

* Money is exact: it must never be a `float` ([ADR-0007](0007-money-is-decimal.md)).
* NFR-01: XML is processed in under 3 s, a one-page image or PDF in under 20 s (p95).
* NFR-03: under 0.01 USD per document and under 5 USD of infrastructure per month.
* NFR-07: Python coverage of 90% or more, and CI blocks a merge on red.
* One person maintains the project.

## Considered Options

* Python 3.14
* Python 3.13
* TypeScript on Node.js 24

## Decision Outcome

Chosen option: "Python 3.14", because `Decimal` and Pydantic already carry the domain core,
Lambda offers 3.14 as a managed runtime, and the version is supported for longer than 3.13.

The two languages were scored from 1 (poor) to 5 (strong):

| Criterion | Weight | Python 3.14 | TypeScript on Node.js 24 |
| --- | --- | --- | --- |
| Fit to requirements and NFRs | 25% | 5 | 4 |
| Security | 20% | 4 | 4 |
| Cost at demo and at 100 users | 15% | 5 | 5 |
| Maintainability | 15% | 4 | 4 |
| How well AI coding tools handle it | 10% | 5 | 5 |
| Performance | 10% | 3 | 4 |
| Adoption and hiring demand | 5% | 5 | 5 |
| **Weighted score** | | **4.45** | **4.30** |

Python 3.13 was not scored separately: it differs from 3.14 only in how long it is supported.

### Consequences

* Good, because the existing code and tests carry over with no rewrite.
* Good, because Python 3.14 stays supported longer than 3.13.
* Bad, because the repository needs two languages and two toolchains.
* Bad, because every new dependency must ship an aarch64 wheel for 3.14. This is checked again
  in Milestone 3, before the PDF and image libraries are added.

### Confirmation

`requires-python`, `.python-version`, the ruff target and the mypy version all name 3.14, and CI
runs the checks on that version. A dry-run install for `aarch64-manylinux2014` on 3.14, run on
5 December 2026, found a wheel for every runtime dependency.

## Pros and Cons of the Options

### Python 3.14

* Good, because `Decimal` is in the standard library.
* Good, because Lambda and Powertools for AWS Lambda have supported it since 18 November 2025
  ([announcement](https://aws.amazon.com/about-aws/whats-new/2025/11/aws-lambda-python-314)).
* Bad, because it is the newer version, so some libraries may not publish wheels for it yet.

### Python 3.13

* Good, because more libraries have had time to publish wheels for it.
* Bad, because its support ends earlier. Not verified: the exact Lambda deprecation dates, which
  the AWS Lambda runtimes page would confirm.

### TypeScript on Node.js 24

* Good, because it is one language with the web app.
* Bad, because the language has no decimal type.
* Bad, because the domain core would have to be rewritten.

## More Information

* Issue #82
* [ADR-0007](0007-money-is-decimal.md): money is `Decimal`
* [ADR-0001](0001-bff-invokes-python-lambda.md): the web app calls Python with a Lambda invoke
