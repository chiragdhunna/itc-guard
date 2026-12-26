"""Compare exact lookup with this matcher on labelled synthetic months."""

from __future__ import annotations

from datetime import date

from .audit import audit
from .sample import CLEAN, generate

TODAY = date(2026, 12, 12)


def exact_lookup(books, portal) -> tuple[set, set]:
    """The usual spreadsheet: look up GSTIN + number, then compare the tax."""
    known = {(p.gstin, p.number): p for p in portal}
    settled, flagged = set(), set()
    for book in books:
        other = known.get((book.gstin, book.number))
        (settled if other and abs(other.tax - book.tax) <= 100 else flagged).add(book.row)
    return settled, flagged


def _score(books, truth, settled: set, flagged: set) -> dict:
    kinds = {}
    rows = iter(books)
    for entry in truth:
        if entry["kind"] == "missing_in_books":
            continue
        kinds[next(rows).row] = "same" if entry["kind"] == "duplicate" else entry["kind"]
        if entry["kind"] == "duplicate":
            kinds[next(rows).row] = "duplicate"
    problems = {row for row, kind in kinds.items() if kind not in CLEAN}
    clean = set(kinds) - problems
    tax = {b.row: b.tax for b in books}
    return {
        "problems": len(problems),
        "problems_found": len(problems & flagged),
        "missed": sorted({kinds[r] for r in problems & settled}),
        "clean": len(clean),
        "needless_reviews": len(clean & flagged),
        "missed_tax_paise": sum(tax[r] for r in problems & settled),
    }


def run(months: int = 10, invoices: int = 400) -> dict:
    totals: dict[str, dict] = {}
    booked = 0
    for seed in range(100, 100 + months):
        books, portal, truth = generate(invoices, seed)
        booked += len(books)
        result = audit(books, portal, TODAY, "27")
        settled = {i.book.row for i in result.items if i.status == "matched"}
        flagged = {i.book.row for i in result.items if i.book and i.status != "matched"}
        for name, sets in (
            ("Exact lookup", exact_lookup(books, portal)),
            ("itc-guard", (settled, flagged)),
        ):
            scored = _score(books, truth, *sets)
            total = totals.setdefault(name, {k: [] if k == "missed" else 0 for k in scored})
            for key, value in scored.items():
                total[key] = (
                    sorted({*total[key], *value}) if key == "missed" else total[key] + value
                )
    return {"synthetic": True, "months": months, "booked_invoices": booked, "results": totals}
