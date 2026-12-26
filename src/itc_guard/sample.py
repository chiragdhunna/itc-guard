"""Synthetic suppliers and invoices with labelled errors. No real GSTIN is used on purpose."""

from __future__ import annotations

import csv
import json
import random
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from .model import Invoice, check_digit

NAMES = """Asha Paper Mart|Bharat Fasteners|Chirayu Packaging|Deccan Tools|Eastern Lights|Fulmala Textiles|
Girnar Steel|Himadri Foods|Indus Cables|Jyoti Prints|Kaveri Chemicals|Lotus Office Supplies""".replace(
    "\n", ""
).split("|")
HOME = "27"
CLEAN = ("same", "format")
MIX = {
    "same": 46, "format": 14, "typo": 6, "amount": 6, "tax_head": 4, "missing_in_2b": 8,
    "missing_in_books": 6, "duplicate": 4, "branch_gstin": 3, "blocked": 3,
}  # fmt: skip


def make_gstin(state: str, rng: random.Random) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    pan = "".join(rng.choices(letters, k=5)) + f"{rng.randrange(10000):04}" + rng.choice(letters)
    first = f"{state}{pan}1Z"
    return first + check_digit(first)


def generate(count: int = 200, seed: int = 3):
    """Return books, portal invoices and the true label of every document."""
    rng = random.Random(seed)
    suppliers = [(n, make_gstin(rng.choice(["27", "27", "29", "24"]), rng)) for n in NAMES]
    books, portal, truth = [], [], []
    kinds = rng.choices(list(MIX), MIX.values(), k=count)
    for index, kind in enumerate(kinds):
        name, gstin = rng.choice(suppliers)
        taxable = rng.randrange(1_500, 250_000) * 100
        tax = taxable * rng.choice([5, 18, 18, 40]) // 100
        inter = gstin[:2] != HOME
        half = tax // 2
        prefix = name[:3].upper()
        base = Invoice(
            gstin,
            f"{prefix}/26-27/{rng.randrange(1, 9000):04}",
            date(2026, 11, 1) + timedelta(days=rng.randrange(30)),
            taxable,
            tax if inter else 0,
            0 if inter else half,
            0 if inter else half,
            name,
            HOME,
        )
        book, record = base, base
        serial = base.number.rsplit("/", 1)[1]
        if kind == "format":
            shapes = [f"{prefix}-26-27-{int(serial)}", f"{prefix.lower()} 26-27 {serial}"]
            book = replace(base, number=rng.choice(shapes))
        elif kind == "typo":
            place = rng.randrange(4)
            digit = rng.choice([d for d in "123456789" if d != serial[place]])
            book = replace(
                base, number=f"{prefix}/26-27/{serial[:place]}{digit}{serial[place + 1 :]}"
            )
        elif kind == "amount":
            factor = rng.choice([90, 95, 110])
            record = replace(
                base,
                taxable=taxable * factor // 100,
                igst=base.igst * factor // 100,
                cgst=base.cgst * factor // 100,
                sgst=base.sgst * factor // 100,
            )
        elif kind == "tax_head":
            swapped = (0, half, half) if inter else (half * 2, 0, 0)
            record = replace(base, igst=swapped[0], cgst=swapped[1], sgst=swapped[2])
        elif kind == "branch_gstin":
            other = ("29" if gstin[:2] == "27" else "27") + gstin[2:14]
            book = replace(base, gstin=other + check_digit(other))
        elif kind == "blocked":
            record = replace(base, credit_available=False)
        number = index + 1
        if kind != "missing_in_books":
            books.append(replace(book, row=len(books) + 2))
        if kind != "missing_in_2b":
            portal.append(replace(record, row=len(portal) + 1))
        if kind == "duplicate":
            books.append(replace(book, number=book.number.replace("/", "-"), row=len(books) + 2))
        truth.append({"id": number, "kind": kind, "number": base.number, "gstin": gstin})
    return books, portal, truth


def write(folder: Path, count: int = 60, seed: int = 3) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    books, portal, _ = generate(count, seed)
    with (folder / "purchases.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["Supplier Name", "GSTIN", "Invoice No", "Invoice Date", "Taxable Value", "IGST", "CGST",
             "SGST", "Place of Supply"]
        )  # fmt: skip
        for i in books:
            amounts = [f"{v / 100:.2f}" for v in (i.taxable, i.igst, i.cgst, i.sgst)]
            writer.writerow(
                [i.supplier, i.gstin, i.number, f"{i.date:%d-%m-%Y}", *amounts, i.place]
            )
    suppliers: dict[str, dict] = {}
    for i in portal:
        entry = suppliers.setdefault(i.gstin, {"ctin": i.gstin, "trdnm": i.supplier, "inv": []})
        line = {"num": 1, "txval": i.taxable / 100, "igst": i.igst / 100}
        line |= {"cgst": i.cgst / 100, "sgst": i.sgst / 100, "cess": 0}
        entry["inv"].append(
            {
                "inum": i.number,
                "dt": f"{i.date:%d-%m-%Y}",
                "pos": i.place,
                "rev": "N",
                "itcavl": "Y" if i.credit_available else "N",
                "items": [line],
            }
        )
    payload = {"data": {"rtnprd": "112026", "docdata": {"b2b": list(suppliers.values())}}}
    (folder / "gstr2b.json").write_text(json.dumps(payload, indent=1) + "\n", "utf-8")
