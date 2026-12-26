"""Explain each difference, size the credit at risk and suggest an IMS action for a person."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from .match import match
from .model import Invoice, rupees, valid_gstin

TOLERANCE = 100  # one rupee, for rounding


@dataclass
class Item:
    status: str  # matched | review | missing_in_2b | missing_in_books | duplicate
    action: str  # accept | pending | reject | chase supplier | fix books
    reasons: list[str]
    at_risk: int
    book: Invoice | None = None
    portal: Invoice | None = None

    @property
    def shown(self) -> Invoice:
        return self.book or self.portal


@dataclass
class Audit:
    items: list[Item] = field(default_factory=list)
    booked: int = 0
    safe: int = 0

    @property
    def at_risk(self) -> int:
        return sum(item.at_risk for item in self.items)

    def count(self, status: str) -> int:
        return sum(item.status == status for item in self.items)


def claim_deadline(invoice_date: date) -> date:
    """Section 16(4): 30 November after the end of the invoice's financial year.

    An earlier annual return moves the date forward. That is not visible in these files.
    """
    return date(invoice_date.year + (1 if invoice_date.month >= 4 else 0), 11, 30)


def audit(books: list[Invoice], portal: list[Invoice], today: date, home_state: str = "") -> Audit:
    result = Audit(booked=sum(b.tax for b in books))
    unique, seen = [], {}
    for invoice in books:
        key = (invoice.gstin, invoice.key, invoice.taxable)
        if key in seen:
            result.items.append(
                Item(
                    "duplicate",
                    "fix books",
                    [f"Booked twice, first in row {seen[key].row} as {seen[key].number}"],
                    invoice.tax,
                    invoice,
                )
            )
        else:
            seen[key] = invoice
            unique.append(invoice)
    pairs, only_books, only_portal = match(unique, portal)
    for pair in pairs:
        result.items.append(_compare(pair, today, home_state))
    for invoice in only_books:
        reasons = ["The supplier has not reported this invoice"]
        if not valid_gstin(invoice.gstin):
            reasons = ["The supplier GSTIN fails its checksum, so check for a typing error"]
        action = "chase supplier" if valid_gstin(invoice.gstin) else "fix books"
        if today > claim_deadline(invoice.date):
            reasons.append(f"The claim deadline was {claim_deadline(invoice.date):%d %b %Y}")
        result.items.append(Item("missing_in_2b", action, reasons, invoice.tax, invoice))
    for invoice in only_portal:
        reasons = ["Reported by the supplier but not in your books"]
        if invoice.reverse_charge:
            reasons.append("Reverse charge invoices do not appear in IMS")
        else:
            reasons.append("Taking no action in IMS counts as accepting it")
        result.items.append(Item("missing_in_books", "pending", reasons, 0, None, invoice))
    result.safe = sum(min(i.book.tax, i.portal.tax) for i in result.items if i.status == "matched")
    result.items.sort(key=lambda i: (-i.at_risk, i.status, i.shown.gstin, i.shown.number))
    return result


def _compare(pair, today: date, home_state: str) -> Item:
    book, portal = pair.book, pair.portal
    reasons, action, risk = [], "accept", 0
    if book.gstin != portal.gstin:
        reasons.append(f"Same company, different GSTIN: 2B has {portal.gstin}")
        action, risk = "fix books", book.tax
    if abs(book.taxable - portal.taxable) > TOLERANCE:
        reasons.append(f"Taxable value: books {rupees(book.taxable)}, 2B {rupees(portal.taxable)}")
        action = "pending"
    if abs(book.tax - portal.tax) > TOLERANCE:
        reasons.append(f"Tax: books {rupees(book.tax)}, 2B {rupees(portal.tax)}")
        action, risk = "pending", max(risk, book.tax - portal.tax)
    if bool(book.igst) != bool(portal.igst) and book.tax and portal.tax:
        reasons.append("Books and 2B disagree on IGST versus CGST and SGST")
        action, risk = "pending", max(risk, book.tax)
    place = portal.place or book.place
    if home_state and place and portal.tax:
        interstate = portal.gstin[:2] != place
        if interstate != bool(portal.igst):
            wanted = "IGST" if interstate else "CGST and SGST"
            reasons.append(f"Place of supply {place} calls for {wanted}")
            action, risk = "reject", max(risk, book.tax)
    if not portal.credit_available:
        reasons.append("2B marks this credit as not available")
        risk = max(risk, book.tax)
    if today > claim_deadline(book.date):
        reasons.append(f"The claim deadline was {claim_deadline(book.date):%d %b %Y}")
        risk = max(risk, book.tax)
    if abs((book.date - portal.date).days) > 0:
        reasons.append(f"Date: books {book.date:%d %b %Y}, 2B {portal.date:%d %b %Y}")
    if pair.how == "similar number":
        reasons.append(
            f"Numbers differ: books {book.number}, 2B {portal.number}. Confirm the match"
        )
        if action == "accept":
            action = "pending"
    settled = action == "accept" and risk <= 0
    status = "matched" if settled else "review"
    if settled and not reasons:
        reasons = ["Matches 2B"]
    return Item(status, action, reasons, max(risk, 0), book, portal)


def supplier_messages(result: Audit) -> dict[str, str]:
    """One draft message per supplier. Nothing is sent."""
    grouped = defaultdict(list)
    for item in result.items:
        if item.status == "missing_in_2b" and item.action == "chase supplier":
            grouped[item.book.gstin].append(item.book)
    drafts = {}
    for gstin, invoices in grouped.items():
        lines = [f"- {i.number}, dated {i.date:%d %b %Y}, tax {rupees(i.tax)}" for i in invoices]
        name = invoices[0].supplier or "Accounts team"
        drafts[gstin] = (
            f"Dear {name},\n\nThese invoices are in our purchase records but not in our GSTR-2B:\n\n"
            + "\n".join(lines)
            + "\n\nPlease check whether they were reported in GSTR-1 against our GSTIN. If they were "
            "missed, please include them in your next GSTR-1 or GSTR-1A.\n\nThank you"
        )
    return drafts
