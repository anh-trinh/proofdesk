---
status: accepted
date: 2026-12-05
decision-makers: Anh Trinh
---

# Organise the code by business capability, with a dependency rule

## Context and Problem Statement

The Python package had folders named `contracts/`, `validation/` and `parsing/`. These names say
how the code is built, not what the system does. Later milestones add storage, AI extraction,
review, export and tenancy. How should the package be laid out, and what may depend on what?

## Decision Drivers

* A reader should see what the system does from the top-level folders.
* NFR-07: the domain code must stay testable without AWS or any infrastructure.
* The BFF contract is a JSON Schema generated from the domain types
  ([ADR-0001](0001-bff-invokes-python-lambda.md)).
* Moving files is cheap while the package is small.

## Considered Options

* Keep the technical folders
* Capability folders, with adapters inside each capability
* Top-level layer folders: `domain/`, `adapters/`, `handlers/`

## Decision Outcome

Chosen option: "Capability folders, with adapters inside each capability", because the top level
then shows what the system does and each later milestone mostly adds one folder.

Each capability keeps its domain code at its top level. Code that depends on a cloud SDK or a
third-party library lives in an `adapters/` subfolder, one module named after the technology. A
Lambda handler is a thin object inside the capability it serves.

The dependency rule: domain code does not import AWS SDKs, Powertools or `defusedxml`. Adapters
import them, and adapters depend on the domain, never the other way round.

**Pydantic.** A strict "no framework base classes in the domain" rule would forbid the domain
types, which are Pydantic v2 models. They stay: Pydantic does no I/O, it validates the values and
produces the JSON Schema for the BFF contract, and the domain stays testable without
infrastructure.

### Consequences

* Good, because the folders name capabilities, and code that changes together sits together.
* Good, because a hostile-input library is imported in one place.
* Bad, because the domain depends on Pydantic.
* Bad, because open branches that touch the old paths would need a rebase. None were open.

### Confirmation

Review checks the rule for now. An import-linter contract will enforce it in `make lint`.

## Pros and Cons of the Options

### Keep the technical folders

* Good, because nothing moves.
* Bad, because every new capability would spread across several folders.

### Capability folders, with adapters inside each capability

* Good, because a capability can be read and changed in one place.
* Bad, because each capability repeats the `adapters/` folder.

### Top-level layer folders

* Good, because the dependency direction is visible in the path.
* Bad, because the top level shows layers, not what the system does.

## More Information

* Issue #90
* [ADR-0001](0001-bff-invokes-python-lambda.md), [ADR-0003](0003-parse-xml-with-defusedxml.md),
  [ADR-0007](0007-money-is-decimal.md)
