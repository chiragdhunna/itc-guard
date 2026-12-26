<p align="center">
  <img src="docs/cover.svg" width="100%" alt="itc-guard: finds the GST input tax credit you could lose, before you file the return">
</p>

<p align="center">
  <a href="https://github.com/chiragdhunna/itc-guard/actions/workflows/ci.yml"><img src="https://github.com/chiragdhunna/itc-guard/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/cost-free%2C%20runs%20locally-2e7d32" alt="Free, runs locally">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-444" alt="MIT license"></a>
</p>

<p align="center"><a href="#results">Results</a> &nbsp;·&nbsp; <a href="#quick-start">Quick start</a> &nbsp;·&nbsp; <a href="#use-your-own-files">Your files</a> &nbsp;·&nbsp; <a href="#what-it-checks">What it checks</a> &nbsp;·&nbsp; <a href="#limits">Limits</a></p>

Indian businesses can claim input tax credit only when the supplier has reported the invoice. Since April 2026, a claim above GSTR-2B [blocks the return](https://taxguru.in/goods-and-service-tax/mandatory-ims-invoice-review-critical-protect-itc-avoid-gst-return-blocks.html), and doing nothing in the Invoice Management System counts as accepting an invoice.

**itc-guard compares your purchase register with GSTR-2B**, explains every difference in rupees and suggests what to do. It files nothing and sends nothing. Your invoices never leave your computer.

![Report showing tax credit at risk, with a reason and a suggested action for each invoice](docs/report.png)

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/results-dark.svg">
  <img src="docs/results-light.svg" width="100%" alt="Bar chart. Exact lookup let 77.7 lakh rupees of tax on problem invoices pass and sent 524 correct invoices for review. itc-guard had none of either.">
</picture>

Ten synthetic months with 3,944 booked invoices and 1,408 planted problems. "Exact lookup" is the usual spreadsheet method: find the GSTIN and invoice number, then compare the tax.

| | Problems found | Correct invoices sent for review |
| --- | ---: | ---: |
| Exact lookup | 1,108 of 1,408 | 524 |
| **itc-guard** | **1,408 of 1,408** | **0** |

**Read this score with care.** I wrote both the generator and the matcher, so a perfect result shows that the ten planted error types are handled, not that real registers will be this clean.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Everything runs on your computer, with no account and no API key.

```sh
git clone https://github.com/chiragdhunna/itc-guard.git
cd itc-guard
uv sync
uv run itc-guard sample demo
uv run itc-guard check demo/purchases.csv demo/gstr2b.json --state 27 --today 2026-12-12 --report report.html
```

```text
Booked credit       ₹16,34,135.24
Matches 2B          ₹11,15,630.82
At risk              ₹4,03,749.81
```

The command exits with 1 while credit is at risk, so you can use it in a script.

## Use your own files

1. **Purchase register:** export a CSV from Tally, Zoho Books, Busy or a spreadsheet. Common column names such as `GSTIN`, `Invoice No` and `Taxable Value` are recognised.
2. **GSTR-2B:** download the JSON from the GST portal. A CSV with the same columns also works.
3. Run `check` with your own two-digit state code. Add `--messages drafts` to write one message per supplier who has not reported an invoice.

## What it checks

```mermaid
flowchart LR
    B[Purchase register] --> D[Duplicates]
    D --> M[One-to-one matching<br/>number, amount, date, PAN]
    G[GSTR-2B] --> M
    M --> C{Compare}
    C --> A[Accept]
    C --> P[Pending]
    C --> R[Reject]
    C --> S[Chase supplier]
    C --> F[Fix books]
```

- **Different spellings of one number:** `INV/26-27/0042` and `inv-26-27-42` match.
- **Typing errors:** similar numbers are suggested as a match, but never accepted without a person.
- **Wrong tax type:** IGST and CGST/SGST are compared with the place of supply.
- **Wrong branch:** the same company under another state's GSTIN.
- **Bad GSTIN:** the check digit is recalculated.
- **Late or blocked credit:** the 30 November deadline, and credit that 2B marks as unavailable.

Amounts are stored as whole paise, so no rupee is lost to rounding. No AI model takes part: tax decisions should be repeatable and explainable.

## Limits

- This is a checking tool, **not tax advice**. Confirm actions with your tax adviser.
- It covers B2B invoices. Credit notes, imports, ISD and amendments are not handled yet.
- It was tested with synthetic files in the GSTR-2B layout, not with real taxpayer data.
- An early annual return can move the claim deadline forward. These files do not show that.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

CI runs the same checks on Linux and Windows with Python 3.11 and 3.13.

## License

[MIT](LICENSE) © 2026 Chirag Dhunna
