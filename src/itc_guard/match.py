"""Pair each booked invoice with at most one invoice in GSTR-2B."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

from .model import Invoice


@dataclass(frozen=True)
class Pair:
    book: Invoice
    portal: Invoice
    score: float
    how: str


def similarity(a: Invoice, b: Invoice) -> tuple[float, str]:
    """Score a possible pair from 0 to 1. Identity evidence matters more than the amount."""
    same_party = a.gstin == b.gstin
    if not same_party and a.gstin[2:12] != b.gstin[2:12]:  # The PAN sits inside the GSTIN.
        return 0.0, ""
    number = SequenceMatcher(None, a.key, b.key).ratio()
    if a.key == b.key:
        number = 1.0
    elif min(len(a.key), len(b.key)) >= 2 and (a.key.endswith(b.key) or b.key.endswith(a.key)):
        number = max(number, 0.9)
    gap = abs(a.taxable - b.taxable) / max(a.taxable, b.taxable, 1)
    amount = 1.0 if gap < 0.0005 else max(0.0, 0.8 - gap * 2)
    days = abs((a.date - b.date).days)
    when = 1.0 if days == 0 else 0.7 if days <= 5 else 0.3 if days <= 31 else 0.0
    score = 0.5 * number + 0.3 * amount + 0.2 * when
    if number < 0.6 and not (amount == 1 and days == 0):
        return 0.0, ""
    if not same_party:
        score -= 0.1
    how = "exact" if a.number == b.number and same_party else "normalised number"
    return score, how if a.key == b.key else "similar number"


def match(books: list[Invoice], portal: list[Invoice], threshold: float = 0.72):
    """Greedy one-to-one matching from the strongest pair down. Ties are left for a person."""
    groups = defaultdict(list)
    for index, invoice in enumerate(portal):
        groups[invoice.gstin[2:12]].append(index)
    options = []
    for i, invoice in enumerate(books):
        for j in groups[invoice.gstin[2:12]]:
            score, how = similarity(invoice, portal[j])
            if score >= threshold:
                options.append((score, i, j, how))
    options.sort(key=lambda o: (-o[0], o[1], o[2]))
    used_books, used_portal, pairs = set(), set(), []
    for score, i, j, how in options:
        if i in used_books or j in used_portal:
            continue
        pairs.append(Pair(books[i], portal[j], round(score, 3), how))
        used_books.add(i)
        used_portal.add(j)
    return (
        pairs,
        [b for i, b in enumerate(books) if i not in used_books],
        [p for j, p in enumerate(portal) if j not in used_portal],
    )
