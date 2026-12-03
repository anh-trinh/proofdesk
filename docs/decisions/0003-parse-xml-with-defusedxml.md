---
status: accepted
date: 2026-12-02
decision-makers: Anh Trinh
---

# Parse e-invoice XML with defusedxml, with DTDs and entities forbidden

## Context and Problem Statement

E-invoice XML is uploaded by users and read by deterministic code, never by AI. The standard
library XML parsers expand entities, so a crafted file can read local files (XXE) or exhaust
memory (billion laughs). Which parser do we use, and how do we fail?

## Decision Drivers

* The threat model lists XXE and entity expansion for XML upload.
* NFR-01: XML is processed in under 3 s.
* Errors must never carry extracted values or personal data.

## Considered Options

* `defusedxml` with `forbid_dtd=True` and `forbid_entities=True`
* Standard library `xml.etree.ElementTree` with no extra checks
* `lxml` with `resolve_entities=False` and `no_network=True`

## Decision Outcome

Chosen option: "`defusedxml` with DTDs and entities forbidden", because it rejects both
attacks before any expansion happens and is already a dependency.

Parse failures raise `XmlParseError` with a stable code (`unsafe_xml`, `malformed_xml`,
`missing_field`, `invalid_value`). The error never contains file content.

### Consequences

* Good, because a document with a DTD is rejected outright, so no entity can expand.
* Bad, because a legitimate file that declares a DTD is rejected too. We accept this: our
  invoice format does not need one.

### Confirmation

Unit tests `test_xml_with_an_external_entity_is_rejected` and
`test_xml_with_entity_expansion_is_rejected`. Review rule: XML is parsed only with `defusedxml`.

## Pros and Cons of the Options

### `defusedxml`

* Good, because it is small and built for untrusted input.
* Bad, because it is pure Python and slower than `lxml` (fine for files up to 10 MB).

### Standard library only

* Bad, because it is unsafe against entity expansion.

### `lxml`

* Good, because it is fast.
* Bad, because safety depends on parser flags that are easy to forget, and it adds a
  dependency with a C extension.

## More Information

Issue #21. Threat model: `docs/threat-model.md`.
