"""The XML parser reads a synthetic e-invoice exactly and refuses unsafe or broken files."""

from datetime import date
from decimal import Decimal

import pytest

from proofdesk.extraction.adapters.xml_invoice import XmlParseError, parse_invoice_xml

VALID = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice currency="AUD">
  <Number>INV-001</Number>
  <Series>A</Series>
  <IssueDate>2026-11-01</IssueDate>
  <DueDate>2026-11-30</DueDate>
  <Seller><Name>Acme Pty Ltd</Name><TaxId>51824753556</TaxId></Seller>
  <Buyer><Name>Beta Pty Ltd</Name></Buyer>
  <Lines>
    <Line>
      <Description>Widget</Description>
      <Quantity>2</Quantity>
      <UnitPrice>19.99</UnitPrice>
      <Amount>39.98</Amount>
    </Line>
  </Lines>
  <Subtotal>39.98</Subtotal>
  <TaxTotal>4.00</TaxTotal>
  <Total>43.98</Total>
</Invoice>
"""

XXE = """<?xml version="1.0"?>
<!DOCTYPE Invoice [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<Invoice currency="AUD"><Number>&xxe;</Number></Invoice>
"""

BILLION_LAUGHS = """<?xml version="1.0"?>
<!DOCTYPE Invoice [
  <!ENTITY a "lol">
  <!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">
  <!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">
]>
<Invoice currency="AUD"><Number>&c;</Number></Invoice>
"""


def test_valid_invoice_is_parsed_exactly() -> None:
    invoice = parse_invoice_xml(VALID.encode())

    assert invoice.invoice_number.value == "INV-001"
    assert invoice.series.value == "A"
    assert invoice.issue_date.value == date(2026, 11, 1)
    assert invoice.due_date.value == date(2026, 11, 30)
    assert invoice.seller_name.value == "Acme Pty Ltd"
    assert invoice.seller_tax_id.value == "51824753556"
    assert invoice.buyer_name.value == "Beta Pty Ltd"
    assert invoice.currency.value == "AUD"
    assert invoice.subtotal.value == Decimal("39.98")
    assert invoice.tax_total.value == Decimal("4.00")
    assert invoice.total.value == Decimal("43.98")
    assert len(invoice.lines) == 1
    line = invoice.lines[0]
    assert line.description.value == "Widget"
    assert line.quantity.value == Decimal("2")
    assert line.unit_price.value == Decimal("19.99")
    assert line.amount.value == Decimal("39.98")


def test_every_parsed_field_is_fully_confident() -> None:
    invoice = parse_invoice_xml(VALID.encode())

    assert invoice.invoice_number.confidence == Decimal(1)
    assert invoice.total.confidence == Decimal(1)
    assert invoice.lines[0].amount.confidence == Decimal(1)


def test_missing_due_date_is_left_empty() -> None:
    xml = VALID.replace("<DueDate>2026-11-30</DueDate>", "")

    invoice = parse_invoice_xml(xml.encode())

    assert invoice.due_date.value is None


def test_vnd_amounts_are_rounded_to_whole_dong() -> None:
    xml = VALID.replace('currency="AUD"', 'currency="VND"').replace("43.98", "44")

    invoice = parse_invoice_xml(xml.encode())

    assert invoice.currency.value == "VND"
    assert invoice.total.value == Decimal("44")


def test_xml_with_an_external_entity_is_rejected() -> None:
    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(XXE.encode())

    assert str(excinfo.value) == "unsafe_xml"


def test_xml_with_entity_expansion_is_rejected() -> None:
    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(BILLION_LAUGHS.encode())

    assert str(excinfo.value) == "unsafe_xml"


@pytest.mark.parametrize("data", [b"", b"not xml", b"<Invoice><Number></Invoice>"])
def test_malformed_xml_is_rejected(data: bytes) -> None:
    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(data)

    assert str(excinfo.value) == "malformed_xml"


def test_wrong_root_element_is_rejected() -> None:
    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(b"<Order currency='AUD'/>")

    assert str(excinfo.value) == "malformed_xml"


@pytest.mark.parametrize("tag", ["Number", "IssueDate", "Total"])
def test_missing_required_field_is_rejected(tag: str) -> None:
    start, end = VALID.index(f"<{tag}>"), VALID.index(f"</{tag}>") + len(tag) + 3
    xml = VALID[:start] + VALID[end:]

    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(xml.encode())

    assert str(excinfo.value) == "missing_field"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("2026-11-01", "01/11/2026"),
        ("<Total>43.98</Total>", "<Total>abc</Total>"),
        ("<Total>43.98</Total>", "<Total>NaN</Total>"),
        ('currency="AUD"', 'currency="EUR"'),
    ],
)
def test_invalid_value_is_rejected(old: str, new: str) -> None:
    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(VALID.replace(old, new).encode())

    assert str(excinfo.value) == "invalid_value"


def test_error_never_contains_file_content() -> None:
    xml = VALID.replace("<Total>43.98</Total>", "<Total>SECRET-9</Total>")

    with pytest.raises(XmlParseError) as excinfo:
        parse_invoice_xml(xml.encode())

    assert "SECRET" not in repr(excinfo.value)
