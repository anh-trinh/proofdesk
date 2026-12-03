"""Deterministic readers for structured documents. No AI is used here."""

from proofdesk.parsing.xml_invoice import XmlParseError, parse_invoice_xml

__all__ = ["XmlParseError", "parse_invoice_xml"]
