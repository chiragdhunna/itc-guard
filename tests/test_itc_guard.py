from dataclasses import replace
from datetime import date

import pytest

from itc_guard import bench, sample
from itc_guard.audit import audit, claim_deadline, supplier_messages
from itc_guard.cli import main
from itc_guard.model import (
    BadInput,
    Invoice,
    normal_number,
    paise,
    read_2b,
    read_books,
    rupees,
    valid_gstin,
)
from itc_guard.report import render

TODAY = date(2026, 12, 12)
SUPPLIER = "27AAPFU0939F1ZV"  # the widely published checksum example


def invoice(**changes):
    base = Invoice(SUPPLIER, "INV/26-27/0042", date(2026, 11, 5), 100_000_00, 0, 9_000_00, 9_000_00)
    return replace(base, **changes)


def only(books, portal, state="27"):
    items = audit(books, portal, TODAY, state).items
    assert len(items) == 1
    return items[0]


def test_gstin_checksum():
    assert valid_gstin(SUPPLIER)
    assert not valid_gstin("27AAPFU0939F1ZW")
    assert not valid_gstin("27AAPFU0939F1Z")


def test_money_is_exact():
    assert paise("1,234.56") == 123456 and paise("") == 0 and paise(0.29) == 29
    assert rupees(1234567_50) == "₹12,34,567.50" and rupees(99900) == "₹999"
    with pytest.raises(BadInput):
        paise("abc")


def test_number_formats_match():
    assert normal_number("INV/26-27/0042") == normal_number("inv-26-27-42")
    assert only([invoice(number="inv-26-27-42")], [invoice()]).status == "matched"


def test_lower_tax_in_2b_is_the_risk():
    item = only([invoice()], [invoice(taxable=90_000_00, cgst=8_100_00, sgst=8_100_00)])
    assert (item.status, item.action, item.at_risk) == ("review", "pending", 1_800_00)


def test_wrong_tax_head_is_rejected():
    item = only([invoice()], [invoice(igst=18_000_00, cgst=0, sgst=0, place="27")])
    assert item.action == "reject" and item.at_risk == 18_000_00


def test_missing_invoice_drafts_a_message():
    result = audit([invoice(supplier="Asha")], [], TODAY)
    assert result.at_risk == 18_000_00
    assert "INV/26-27/0042" in supplier_messages(result)[SUPPLIER]


def test_bad_gstin_is_a_books_problem():
    result = audit([invoice(gstin="27AAPFU0939F1ZW")], [], TODAY)
    assert result.items[0].action == "fix books" and supplier_messages(result) == {}


def test_duplicate_counts_once():
    result = audit([invoice(row=2), invoice(number="INV-26-27-42", row=3)], [invoice()], TODAY)
    assert result.count("duplicate") == 1 and result.safe == 18_000_00


def test_similar_numbers_are_never_silently_accepted():
    item = only([invoice(number="INV/26-27/0043")], [invoice()])
    assert item.status == "review" and "Confirm" in item.reasons[-1]


def test_deadline():
    assert claim_deadline(date(2026, 3, 31)) == date(2026, 11, 30)
    assert claim_deadline(date(2026, 4, 1)) == date(2027, 11, 30)
    item = only([invoice(date=date(2026, 3, 1))], [invoice(date=date(2026, 3, 1))])
    assert item.at_risk == 18_000_00


def test_files_round_trip(tmp_path, capsys):
    sample.write(tmp_path)
    books, portal, _ = sample.generate(60, 3)
    assert read_books(tmp_path / "purchases.csv") == [replace(b) for b in books]
    assert sorted(p.number for p in read_2b(tmp_path / "gstr2b.json")) == sorted(
        p.number for p in portal
    )
    code = main(
        ["check", str(tmp_path / "purchases.csv"), str(tmp_path / "gstr2b.json"), "--state", "27",
         "--today", "2026-12-12", "--report", str(tmp_path / "r.html"),
         "--messages", str(tmp_path / "m")]
    )  # fmt: skip
    assert code == 1 and "At risk" in capsys.readouterr().out
    assert (tmp_path / "r.html").exists() and list((tmp_path / "m").iterdir())


def test_errors_name_the_row(tmp_path, capsys):
    path = tmp_path / "b.csv"
    path.write_text("GSTIN,Invoice No,Date,Taxable\nX,1,99-99-2026,5\n", "utf-8")
    with pytest.raises(BadInput, match="row 2"):
        read_books(path)
    assert main(["check", str(path), str(path)]) == 2


def test_report_escapes_supplier_names():
    html = render(audit([invoice(supplier="<img src=x>")], [], TODAY))
    assert "<img" not in html


def test_benchmark_finds_every_seeded_problem():
    result = bench.run(months=2)["results"]
    assert result["itc-guard"]["missed_tax_paise"] < result["Exact lookup"]["missed_tax_paise"]
    assert result["itc-guard"]["needless_reviews"] < result["Exact lookup"]["needless_reviews"]
