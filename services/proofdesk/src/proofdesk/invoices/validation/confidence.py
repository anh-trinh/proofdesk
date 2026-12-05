"""Flag fields the reader was unsure about or could not read."""

from decimal import Decimal

from proofdesk.invoices.model import Extracted, Invoice
from proofdesk.invoices.validation.codes import IssueCode
from proofdesk.invoices.validation.issues import ValidationIssue

# Below this the reviewer is asked to check the field.
LOW_CONFIDENCE = Decimal("0.80")

# Fields that may legitimately be absent from a document.
_OPTIONAL_FIELDS = frozenset({"due_date"})


def _check_low_confidence(name: str, field: Extracted[object]) -> ValidationIssue | None:
    if field.value is not None and field.confidence < LOW_CONFIDENCE:
        return ValidationIssue(IssueCode.LOW_CONFIDENCE, "warning", name)
    return None


def _check_required_field(name: str, field: Extracted[object]) -> ValidationIssue | None:
    if field.value is None:
        return ValidationIssue(IssueCode.MISSING_VALUE, "warning", name)
    return _check_low_confidence(name, field)


def check_confidence(invoice: Invoice) -> list[ValidationIssue]:
    """Warn about each unreadable required field and each field below the threshold."""
    found: list[ValidationIssue | None] = []
    for name in type(invoice).model_fields:
        value = getattr(invoice, name)
        if isinstance(value, Extracted):
            check = _check_low_confidence if name in _OPTIONAL_FIELDS else _check_required_field
            found.append(check(name, value))
    for index, line in enumerate(invoice.lines):
        for name in type(line).model_fields:
            found.append(_check_required_field(f"lines[{index}].{name}", getattr(line, name)))
    return [issue for issue in found if issue is not None]
