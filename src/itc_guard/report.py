"""A single-file HTML report for the person who files the return."""

from __future__ import annotations

from html import escape

from .audit import Audit
from .model import rupees

LABELS = {
    "duplicate": "Booked twice",
    "review": "Needs review",
    "missing_in_2b": "Not in 2B",
    "missing_in_books": "Not in books",
    "matched": "Matched",
}
CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#0e1220);--ink:light-dark(#12172b,#edf0fa);
--mute:light-dark(#535a72,#a0a8c0);--line:light-dark(#dadfeb,#2a3148);--blue:#1f3fae;--risk:light-dark(#b3261e,#ff8f85)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Hind","Nirmala UI",system-ui,sans-serif}
header{background:var(--blue);color:#fff;padding:48px max(5vw,20px)}header>div{max-width:1200px;margin:auto}main{max-width:calc(1200px + 10vw);margin:auto}
header p{margin:0}.big{font-size:clamp(40px,8vw,84px);line-height:1.05;font-weight:700;letter-spacing:-.02em;margin:4px 0 24px}
.bar{display:flex;gap:2px;height:20px;margin:0 0 12px}.bar i{display:block;background:#fff}.bar i+i{background:#ffb4a9}
main{padding:32px max(5vw,20px) 64px}h2{font-size:26px;margin:32px 0 12px}
nav{display:flex;flex-wrap:wrap;gap:8px}button{font:inherit;min-height:44px;padding:0 16px;border:1px solid var(--line);background:transparent;color:inherit;border-radius:4px;cursor:pointer}
button[aria-pressed=true]{background:var(--blue);color:#fff;border-color:var(--blue)}:focus-visible{outline:3px solid #ff9f1c;outline-offset:2px}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;margin-top:16px}th,td{text-align:left;vertical-align:top;padding:12px 12px 12px 0;border-bottom:1px solid var(--line)}
th{color:var(--mute);font-weight:600}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.risk{color:var(--risk);font-weight:700}small{color:var(--mute);display:block}
@media(max-width:700px){thead{display:none}tr{display:grid;padding:12px 0;border-bottom:1px solid var(--line)}td,td.n{border:0;padding:2px 0;text-align:left}}
"""


def render(result: Audit, title: str = "GST credit check") -> str:
    rows = []
    for item in result.items:
        invoice = item.shown
        risk = f'<span class="risk">{rupees(item.at_risk)}</span>' if item.at_risk else "None"
        rows.append(
            f'<tr data-s="{item.status}"><td>{escape(invoice.supplier or "Unknown")}'
            f"<small>{escape(invoice.gstin)}</small></td><td>{escape(invoice.number)}"
            f"<small>{invoice.date:%d %b %Y}</small></td><td>{LABELS[item.status]}"
            f"<small>{escape('. '.join(item.reasons))}</small></td>"
            f'<td>{escape(item.action.capitalize())}</td><td class="n">{risk}</td></tr>'
        )
    safe = 100 * result.safe / result.booked if result.booked else 0
    buttons = '<button aria-pressed="true" data-f="">All</button>' + "".join(
        f'<button aria-pressed="false" data-f="{k}">{v} ({result.count(k)})</button>'
        for k, v in LABELS.items()
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>
<style>{CSS}</style><header><div><p>Tax credit at risk before filing</p>
<p class="big">{rupees(result.at_risk)}</p><div class="bar"><i style="width:{safe:.1f}%"></i>
<i style="width:{100 - safe:.1f}%"></i></div><p>{rupees(result.safe)} of {rupees(result.booked)}
booked credit matches GSTR-2B. The rest needs a decision.</p></div></header><main>
<nav aria-label="Filter">{buttons}</nav><div class="wrap"><table><thead><tr><th>Supplier<th>Invoice
<th>Finding<th>Suggested action<th class="n">At risk</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<p><small>Suggestions only. Nothing is filed or sent. Confirm with your tax adviser.</small></p></main>
<script>document.querySelector("nav").onclick=e=>{{const b=e.target.closest("button");if(!b)return;
document.querySelectorAll("nav button").forEach(x=>x.setAttribute("aria-pressed",x===b));
document.querySelectorAll("tbody tr").forEach(r=>r.hidden=!!b.dataset.f&&r.dataset.s!==b.dataset.f)}}</script></html>"""
