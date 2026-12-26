from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import bench, sample
from .audit import audit, supplier_messages
from .model import BadInput, read_2b, read_books, rupees
from .report import LABELS, render


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="itc-guard")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="compare a purchase register with GSTR-2B")
    check.add_argument("books", type=Path, help="purchase register (CSV)")
    check.add_argument("portal", type=Path, help="GSTR-2B (JSON download or CSV)")
    check.add_argument("--state", default="", help="your two-digit state code, such as 27")
    check.add_argument("--today", type=date.fromisoformat, default=date.today())
    check.add_argument("--report", type=Path, help="write an HTML report")
    check.add_argument("--messages", type=Path, help="write draft supplier messages here")
    make = commands.add_parser("sample", help="write synthetic sample files")
    make.add_argument("folder", type=Path)
    run = commands.add_parser("bench", help="score on labelled synthetic data")
    run.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.command == "sample":
        sample.write(args.folder)
        print(f"Wrote purchases.csv and gstr2b.json to {args.folder}")
        return 0
    if args.command == "bench":
        result = bench.run()
        print(json.dumps(result, indent=1))
        if args.out:
            args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        return 0
    try:
        result = audit(read_books(args.books), read_2b(args.portal), args.today, args.state)
    except (BadInput, OSError) as error:
        print(f"Cannot read the input: {error}", file=sys.stderr)
        return 2
    print(f"Booked credit    {rupees(result.booked):>16}")
    print(f"Matches 2B       {rupees(result.safe):>16}")
    print(f"At risk          {rupees(result.at_risk):>16}\n")
    for status, label in LABELS.items():
        print(f"{label:16} {result.count(status):>5}")
    print("\nLargest risks")
    for item in result.items[:5]:
        if item.at_risk:
            print(f"  {rupees(item.at_risk):>14}  {item.shown.number:20} {item.reasons[0]}")
    if args.report:
        args.report.write_text(render(result), encoding="utf-8")
    if args.messages:
        args.messages.mkdir(parents=True, exist_ok=True)
        for gstin, text in supplier_messages(result).items():
            (args.messages / f"{gstin}.txt").write_text(text, encoding="utf-8")
    return 1 if result.at_risk else 0
