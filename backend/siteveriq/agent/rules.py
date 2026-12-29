"""Rules that a form states beside its own fields, turned into tests: "At least 10 characters with a letter and a digit",
"Repeat your email address", "Side dish (required)". A site that writes a rule and does not apply it breaks its own word, so no
opinion is needed. Nothing here knows a particular site.
"""

from __future__ import annotations

import re

from . import inputs
from .oracles import fold

AGAIN = re.compile(r"\b(?:repeat|confirm|re-?enter|re-?type|verify|again|second time)\b|تاكيد|اعاده|كرر|مره اخري")
NEEDED = re.compile(r"\b(?:required|mandatory|must choose|choose (?:one|1)\b|pick (?:one|1)\b|select (?:one|1)\b)|مطلوب|الزامي|اجباري|اختر واحد")
OPTIONAL = re.compile(r"\boptional\b|\bif you (?:like|want)\b|اختياري")
A_DIGIT = re.compile(r"\b(?:a|one|1) (?:digit|number)\b|\bletters? and (?:digits?|numbers?)\b|رقم")
A_LETTER = re.compile(r"\b(?:a|one|1) letter\b|\bletters? and\b|حرف و")


def beside(f: dict) -> str:
    """What stands with the field: its name and the small text that explains it."""
    return fold(f"{f['name']} {f.get('hint') or ''}")


def sentence(f: dict, rule: re.Match) -> str:
    """The words of the page that hold the rule, as they are written there."""
    text = f"{f.get('hint') or ''}\n{f['name']}"
    return next((x.strip() for x in re.split(r"[\n]|(?<=[.!؟])\s", text) if rule.group(0).split()[0] in fold(x)), text.strip())[:140]


def tests(fields: list[dict]) -> list[dict]:
    """(field, what to type instead of good data, the rule in the page's own words). At most one of each kind."""
    out: list[dict] = []
    for i, f in enumerate(fields):
        if f.get("disabled") or f["role"] != "field":
            continue
        said = beside(f)
        if (m := AGAIN.search(fold(f["name"]))) and any(g["role"] == "field" and g["type"] == f["type"] and not AGAIN.search(fold(g["name"])) for g in fields[max(0, i - 2):i]):
            if f["type"] == "password":
                out.append({"field": f, "bad": "Other-pass-4711", "why": "a second entry that differs from the first", "rule": sentence(f, m)})
            elif f["type"] == "email" or re.search(r"e-?mail|البريد|بريد", said):
                out.append({"field": f, "bad": "qa.somebody-else@example.test", "why": "a second entry that differs from the first", "rule": sentence(f, m)})
            continue
        if (m := inputs.MORE_LETTERS.search(said)) and (n := int(next(x for x in m.groups() if x))) >= 3 and f["type"] in ("password", "text", ""):
            out.append({"field": f, "bad": ("Qa7" + "k" * n)[: n - 1], "why": f"{n - 1} characters instead of at least {n}", "rule": sentence(f, m)})
            if f["type"] == "password" and A_DIGIT.search(said) and A_LETTER.search(said):
                out.append({"field": f, "bad": "Qa" + "k" * n, "why": "letters only", "rule": sentence(f, m)})
    return out


def needed_choices(fields: list[dict]) -> list[dict]:
    """Groups of choices that the page calls required, with nothing chosen yet: what happens without them?"""
    out, seen = [], set()
    for f in fields:
        group = f.get("legend") or ""
        if f["role"] not in ("radio", "select") or f["field_name"] in seen or f.get("disabled"):
            continue
        seen.add(f["field_name"])
        said = fold(f"{group} {f.get('hint') or ''} {f['name'] if f['role'] == 'select' else ''}")
        same = [g for g in fields if g["field_name"] == f["field_name"]]
        chosen = any(g.get("checked") for g in same) if f["role"] == "radio" else bool(f["options"] and next((o["value"] for o in f["options"] if o["text"] == f["value"]), "x"))
        if (m := NEEDED.search(said)) and not OPTIONAL.search(said) and not chosen:
            name = (group or f["name"])[:80]
            out.append({"field": f, "bad": "", "why": f"nothing chosen under \"{name}\"", "rule": sentence({"name": name, "hint": f.get("hint") or ""}, m), "left_out": f["field_name"]})
    return out[:2]
