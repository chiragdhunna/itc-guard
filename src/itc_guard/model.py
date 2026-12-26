"""Invoices in integer paise. Money is never a float in this project."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]")


class BadInput(ValueError):
    pass


@dataclass(frozen=True)
class Invoice:
    gstin: str
    number: str
    date: date
    taxable: int
    igst: int
    cgst: int
    sgst: int
    supplier: str = ""
    place: str = ""  # two-digit state code of the place of supply
    credit_available: bool = True
    reverse_charge: bool = False
    row: int = 0

    @property
    def tax(self) -> int:
        return self.igst + self.cgst + self.sgst

    @property
    def key(self) -> str:
        return normal_number(self.number)


def check_digit(first14: str) -> str:
    """The GSTIN checksum: weights 1 and 2 alternate, in base 36."""
    total = 0
    for index, char in enumerate(first14):
        product = CHARS.index(char) * (index % 2 + 1)
        total += product // 36 + product % 36
    return CHARS[-total % 36]


def valid_gstin(gstin: str) -> bool:
    return bool(GSTIN.fullmatch(gstin)) and check_digit(gstin[:14]) == gstin[14]


def normal_number(number: str) -> str:
    """'INV/2026-27/0042' and 'inv-2026-27-42' are the same invoice."""
    parts = re.findall(r"[A-Z]+|\d+", number.upper())
    return "".join(p.lstrip("0") or "0" if p.isdigit() else p for p in parts)


def paise(value) -> int:
    text = str(value if value not in (None, "") else 0).replace(",", "").replace("₹", "").strip()
    try:
        return int((Decimal(text) * 100).to_integral_value())
    except InvalidOperation:
        raise BadInput(f"'{value}' is not an amount") from None


def rupees(value: int) -> str:
    """Indian digit grouping: 1234567.50 becomes ₹12,34,567.50."""
    sign, value = "-" if value < 0 else "", abs(value)
    whole, fraction = str(value // 100), value % 100
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{sign}₹{','.join([*groups, tail])}" + (f".{fraction:02}" if fraction else "")


def parse_date(text: str) -> date:
    for pattern in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d-%b-%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            continue
    raise BadInput(f"'{text}' is not a date such as 31-12-2026")


ALIASES = {
    "gstin": ("gstin", "supplier gstin", "party gstin", "gstin/uin", "gstin of supplier", "gst no"),
    "number": (
        "invoice number",
        "invoice no",
        "inv no",
        "bill no",
        "number",
        "supplier invoice no",
    ),
    "date": ("invoice date", "date", "bill date", "inv date"),
    "taxable": ("taxable value", "taxable", "taxable amount", "assessable value"),
    "igst": ("igst", "igst amount", "integrated tax"),
    "cgst": ("cgst", "cgst amount", "central tax"),
    "sgst": ("sgst", "sgst amount", "sgst/utgst", "state tax", "state/ut tax"),
    "supplier": ("supplier", "supplier name", "party name", "trade name", "particulars"),
    "place": ("place of supply", "pos", "state code"),
}


def read_books(path: Path) -> list[Invoice]:
    """Read a purchase register exported as CSV from Tally, Zoho, Busy or a spreadsheet."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        columns = {re.sub(r"[\s_.]+", " ", h).strip().lower(): h for h in reader.fieldnames or []}
        found = {
            f: next((columns[a] for a in al if a in columns), None) for f, al in ALIASES.items()
        }
        missing = [f for f in ("gstin", "number", "date", "taxable") if not found[f]]
        if missing:
            raise BadInput(f"{path.name}: no column for {', '.join(missing)}")
        invoices = []
        for index, row in enumerate(reader, 2):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue

            def get(name, row=row):
                return (row.get(found[name]) or "").strip() if found[name] else ""

            try:
                invoices.append(
                    Invoice(
                        get("gstin").upper().replace(" ", ""),
                        get("number"),
                        parse_date(get("date")),
                        *(paise(get(k)) for k in ("taxable", "igst", "cgst", "sgst")),
                        supplier=get("supplier"),
                        place=get("place")[:2],
                        row=index,
                    )
                )
            except BadInput as error:
                raise BadInput(f"{path.name} row {index}: {error}") from None
    return invoices


def read_2b(path: Path) -> list[Invoice]:
    """Read B2B invoices from a GSTR-2B JSON download, or a CSV with the same columns as books."""
    if path.suffix.lower() == ".csv":
        return read_books(path)
    try:
        payload = json.loads(path.read_text("utf-8-sig"))
        suppliers = payload.get("data", payload)["docdata"].get("b2b", [])
    except (ValueError, KeyError, AttributeError):
        raise BadInput(f"{path.name} is not a GSTR-2B JSON file") from None
    invoices = []
    for supplier in suppliers:
        for item in supplier.get("inv", []):
            lines = item.get("items") or [item]
            invoices.append(
                Invoice(
                    supplier["ctin"],
                    item["inum"],
                    parse_date(item["dt"]),
                    *(
                        sum(paise(x.get(k)) for x in lines)
                        for k in ("txval", "igst", "cgst", "sgst")
                    ),
                    supplier=supplier.get("trdnm", ""),
                    place=str(item.get("pos", "")),
                    credit_available=item.get("itcavl", "Y") != "N",
                    reverse_charge=item.get("rev", "N") == "Y",
                    row=len(invoices) + 1,
                )
            )
    return invoices
