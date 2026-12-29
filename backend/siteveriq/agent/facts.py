"""The same thing, shown in two places, must be the same. Nothing here knows what kind of site it is.

A row of a table that links to a page of its own gives facts about that page: (column, value). The page itself gives
pairs of a label and a value. Where a label has the name of a column, the two values are compared the way a person
reads them. What cannot be compared for certain says nothing.
"""

from __future__ import annotations

import re
from decimal import Decimal

from ..checks import ARABIC_DIGITS, parse_money
from .oracles import AMOUNT, dates, fold, suspect

NUMBER = re.compile(rf"^\s*(?:{AMOUNT.pattern})\s*%?\s*$", re.I)


def amount(value: str) -> Decimal | None:
    v = value.translate(ARABIC_DIGITS)
    return abs(n) if NUMBER.match(v) and (n := parse_money(re.sub(r"[-−–%]", "", v))) is not None else None


def same(a: str, b: str) -> bool | None:
    """None: a person would not be sure either."""
    da, db = dates(a), dates(b)
    if da and db:
        return bool(da & db)
    na, nb = amount(a), amount(b)
    if na is not None and nb is not None:
        rounded = bool(re.search(r"[.٫]\d", a)) != bool(re.search(r"[.٫]\d", b))
        return abs(na - nb) < (1 if rounded else Decimal("0.005"))
    if any(c.isdigit() for c in fold(a) + fold(b)) or not a.strip() or not b.strip():
        return None
    x, y = re.findall(r"\w+", fold(a)), re.findall(r"\w+", fold(b))
    short, long = sorted((x, y), key=len)
    return True if short and all(any(w.startswith(s) or s.startswith(w) for w in long) for s in short) else False


def rows_of(obs: dict) -> list[tuple[str, str, dict[str, str], set[str]]]:
    """(address, title, {column: value}, columns that hold one of a few states) of every row that opens a page of its own."""
    out = []
    for t in obs.get("collections", []):
        if t["kind"] != "table" or len(t["headers"]) < 2 or t.get("footer"):
            continue
        cells, heads = t["cells"], t["headers"]
        links = t.get("links") or []
        states = {fold(h) for i, h in enumerate(heads) if len(cells) >= 4 and len({fold(c[i]) for c in cells if len(c) > i}) <= max(2, len(cells) // 2)}
        for row, title, url in zip(cells, t["titles"], links):
            if url and len(row) == len(heads) and links.count(url) == 1:
                out.append((url, title, {h: v for h, v in zip(heads, row) if h.strip() and v.strip()}, states))
    return out


def differs(row: dict[str, str], states: set[str], pairs: list[list[str]], known: set[str] = frozenset()) -> tuple[str, str, str] | None:
    """(column, value in the list, value on the page). A label that the page uses for two things decides nothing."""
    for column, value in row.items():
        if fold(column) in known:
            continue
        said = [v for label, v in pairs if fold(label) == fold(column)]
        if len({fold(v) for v in said}) != 1:
            continue
        if same(value, said[0]) is False and (dates(value) or amount(value) is not None or fold(column) in states):
            return column, value, said[0]
    return None


def differing(title: str, found: tuple[str, str, str]) -> dict:
    column, listed, shown = found
    return suspect("agent_detail_differs", "high" if amount(listed) is not None else "medium", {"field": column, "entry": title[:80], "list": f"{column}: {listed}", "page": shown[:80]},
                   f"'{column}' of '{title[:80]}' should be '{listed}', as in the list.", f"Its own page says '{shown[:80]}'.", shown[:80])
