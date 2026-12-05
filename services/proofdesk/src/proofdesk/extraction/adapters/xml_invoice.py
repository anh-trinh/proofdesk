"""Read a synthetic e-invoice XML file into the invoice contract (ADR-0003).

Parsing uses `defusedxml` with DTDs forbidden, so entity attacks are refused. Every value in
the file is exact, so every field gets confidence 1. No AI is used here.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from xml.etree.ElementTree import Element

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring

from proofdesk.invoices.model import Extracted, Invoice, LineItem
from proofdesk.invoices.money import CURRENCY_EXPONENTS, MoneyError, to_money

_CERTAIN = Decimal(1)


class XmlParseError(ValueError):
    """The XML cannot be read. The message is a stable code, never file content."""


def _field[T](value: T) -> Extracted[T]:
    return Extracted[T](value=value, confidence=_CERTAIN)


def _text(parent: Element, path: str) -> str:
    node = parent.find(path)
    text = node.text.strip() if node is not None and node.text else ""
    if not text:
        raise XmlParseError("missing_field")
    return text


def _convert[T](raw: str, convert: Callable[[str], T]) -> T:
    try:
        return convert(raw)
    except (ValueError, MoneyError) as exc:
        raise XmlParseError("invalid_value") from exc


def _amount(parent: Element, path: str, currency: str) -> Extracted[Decimal]:
    return _field(_convert(_text(parent, path), lambda raw: to_money(raw, currency)))


def _line(node: Element, currency: str) -> LineItem:
    return LineItem(
        description=_field(_text(node, "Description")),
        quantity=_field(_convert(_text(node, "Quantity"), Decimal)),
        unit_price=_amount(node, "UnitPrice", currency),
        amount=_amount(node, "Amount", currency),
    )


def _due_date(root: Element) -> Extracted[date]:
    if root.find("DueDate") is None:
        return Extracted[date]()
    return _field(_convert(_text(root, "DueDate"), date.fromisoformat))


def _load(data: bytes) -> Element:
    try:
        root = fromstring(data, forbid_dtd=True)
    except DefusedXmlException as exc:
        raise XmlParseError("unsafe_xml") from exc
    except ParseError as exc:
        raise XmlParseError("malformed_xml") from exc
    if root.tag != "Invoice":
        raise XmlParseError("malformed_xml")
    return root


def parse_invoice_xml(data: bytes) -> Invoice:
    """Parse e-invoice XML bytes into an `Invoice`, or raise `XmlParseError`."""
    root = _load(data)
    currency = root.get("currency")
    if not currency:
        raise XmlParseError("missing_field")
    if currency not in CURRENCY_EXPONENTS:
        raise XmlParseError("invalid_value")
    lines = root.find("Lines")
    if lines is None:
        raise XmlParseError("missing_field")
    return Invoice(
        invoice_number=_field(_text(root, "Number")),
        series=_field(_text(root, "Series")),
        issue_date=_field(_convert(_text(root, "IssueDate"), date.fromisoformat)),
        due_date=_due_date(root),
        seller_name=_field(_text(root, "Seller/Name")),
        seller_tax_id=_field(_text(root, "Seller/TaxId")),
        buyer_name=_field(_text(root, "Buyer/Name")),
        currency=_field(currency),
        subtotal=_amount(root, "Subtotal", currency),
        tax_total=_amount(root, "TaxTotal", currency),
        total=_amount(root, "Total", currency),
        lines=tuple(_line(node, currency) for node in lines.findall("Line")),
    )
