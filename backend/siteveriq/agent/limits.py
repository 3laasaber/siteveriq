"""Limits with a border that a site states about itself: "Tell us at least 3 days before", "Homes can be booked for up to 30 nights", "You can bring
1 to 8 guests", "from 80% to 150% of our suggestion". The border is worked out here, in code, and the value just outside of it is entered.

Part of the site's own rules (house.py): no model is asked, and nothing here knows a particular site.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from math import ceil, floor

from ..checks import ARABIC_DIGITS
from . import inputs
from .oracles import fold, prices

WORDS = {w: n for n, words in enumerate(("one واحد واحده", "two اثنين اثنان", "three ثلاثه ثلاث", "four اربعه اربع", "five خمسه خمس", "six سته ست", "seven سبعه سبع", "eight ثمانيه ثماني",
                                         "nine تسعه تسع", "ten عشره عشر", "eleven", "twelve"), 1) for w in words.split()}
_N = rf"(\d{{1,3}}|{'|'.join(WORDS)})"
DAYS_IN = {"day": 1, "يوم": 1, "ايام": 1, "night": 1, "ليله": 1, "ليال": 1, "ليالي": 1, "week": 7, "اسبوع": 7, "اسابيع": 7, "month": 31, "شهر": 31, "اشهر": 31, "شهور": 31, "year": 366, "سنه": 366, "سنوات": 366}
_UNIT = r"(?:working |business |full |calendar )?(days?|nights?|weeks?|months?|years?|يوما?|ايام|ليله|ليال(?:ي)?|اسبوعا?|اسابيع|شهرا?|اشهر|شهور|سنه|سنوات)['’]?"
_LEAST = r"(?:at least|a minimum of|minimum(?: of)?|no (?:less|fewer|later) than|not (?:less|fewer|later) than|لا (?:يقل|تقل) عن|علي الاقل)"
_MOST = r"(?:at most|up to|no more than|not more than|never more than|a maximum of|maximum(?: of)?|not longer than|no longer than|لا (?:يزيد|تزيد) عن|بحد اقصي|حتي)"
_AHEAD = r"(?:before(?:hand)?|in advance|ahead|earlier|prior|notice|مسبقا|مقدما|قبل)"
LEAD = re.compile(rf"\b{_LEAST} {_N} {_UNIT}(?: [^\W\d_]+){{0,2}}? {_AHEAD}\b|\b{_N} {_UNIT} (?:or more|at least) {_AHEAD}\b|\bقبل {_N} {_UNIT} علي الاقل\b")
FAR = re.compile(rf"\b{_MOST} {_N} {_UNIT}(?: [^\W\d_]+)?? {_AHEAD}\b|\bwithin the next {_N} {_UNIT}\b|\bخلال (?:ال)?{_N} {_UNIT} (?:ال)?قادمه\b")
STAY = re.compile(rf"\b({_LEAST}|{_MOST}) {_N} {_UNIT}")
KEEPS = re.compile(r"\b(?:book|rent|hire|stay|borrow|lend|loan|keep|holiday|leave|absen\w+|reserv\w+)(?:ed|s|ing)?\b|حجز|ايجار|استئجار|اقامه|استعاره|اجازه")
SPAN = re.compile(rf"\b(?:from |between |من )?{_N} ?(?:to|and|-|–|الي) ?{_N} ([^\W\d_]{{3,}})")
SIDE = re.compile(rf"\b({_LEAST}|{_MOST}) {_N} ([^\W\d_]{{3,}})")
SHARE = re.compile(r"(?:(?:from|between|من) (\d{1,3}) ?%? (?:to|and|الي) (\d{1,3}) ?%|\b(" + _LEAST + "|" + _MOST + r") (\d{1,3}) ?%) (?:of|من) (?:the |our |your |its )?([^\W\d_]{3,}(?: [^\W\d_]{3,})?)")
PICKS = re.compile(rf"\b(?:choose|select|pick|tick|check|mark|اختر|حدد) (?:your |one or more, )?{_MOST} {_N}\b|\b{_MOST} {_N} (?:answers?|choices?|options?|boxes|اجابات|خيارات|اختيارات)\b|\b(?:اختر|حدد) {_N} (?:علي الاكثر|كحد اقصي|بحد اقصي)")
MAY = re.compile(r"\b(?:can|may|must|cannot|only|maximum|minimum|limit\w*|allowed|accept|need|choose|enter|possible|please)\b|يمكن|يجب|يسمح|فقط|اختر|ادخل")
GIVES_BACK = re.compile(r"\b(?:cancel\w*|refund\w*|return\w*|withdraw\w*|answer\w*|reply|deliver\w*|arriv\w* in)\b|الغاء|تلغي|استرداد|استرجاع|ارجاع|نرد|توصيل")  # limits for something else than an entry in a form
IN_CASE = re.compile(r"\b(?:if|when|whenever|groups? of|orders? (?:of|over|above)|more than one|otherwise)\b|\bاذا\b|\bعند\b")
NO_NOUN = re.compile(r"^(?:days?|nights?|weeks?|months?|years?|hours?|minutes?|characters?|letters?|digits?|signs?|euros?|dollars?|pounds?|times?|percent|and|the|working|يوم|ايام|ساع\w+|دقيقه|دقائق|حرف\w*|احرف|رقم|ارقام)$")
PAST = re.compile(r"birth|\bborn\b|invoice|bought|purchase|since|issued|reading|الميلاد|الفاتوره|شراء")


def number(x: str) -> int:
    return WORDS.get(x) or int(x)


def days(n: int, unit: str) -> int:
    u = unit.rstrip("'’")
    return n * next((d for name, d in DAYS_IN.items() if u in (name, name + "s", name + "ا")), 1)


def read(f: str) -> dict | None:
    """The limit in one folded sentence: {kind, ...}, or None."""
    if IN_CASE.search(f):
        return None
    if (m := SHARE.search(f)):
        lo, hi = (int(m[1]), int(m[2])) if m[1] else (int(m[4]), None) if re.fullmatch(_LEAST, m[3]) else (None, int(m[4]))
        if (lo or hi) and (lo is None or hi is None or lo < hi):
            return {"kind": "share", "n": f"{lo or ''}-{hi or ''}", "lo": lo, "hi": hi, "of": m[5]}
        return None
    if (m := PICKS.search(f)) and not re.match(r" ?(?:characters?|letters?|words?|files?|mb|kb)\b", f[m.end():]):
        return {"kind": "picks", "n": number(next(x for x in m.groups() if x))}
    if GIVES_BACK.search(f):
        return None
    if m := LEAD.search(f):
        n, unit = [x for x in m.groups() if x][:2]
        return {"kind": "lead", "n": days(number(n), unit)}
    if m := FAR.search(f):
        n, unit = [x for x in m.groups() if x][:2]
        return {"kind": "far", "n": days(number(n), unit)}
    if (m := STAY.search(f)) and ("night" in m[3] or "لي" in m[3] or KEEPS.search(f)):
        return {"kind": "stay_least" if re.fullmatch(_LEAST, m[1]) else "stay_most", "n": days(number(m[2]), m[3])}
    if MAY.search(f) or len(f.split()) <= 5:
        if (m := SPAN.search(f)) and not NO_NOUN.match(m[3]) and number(m[1]) < number(m[2]):
            return {"kind": "number", "n": f"{number(m[1])}-{number(m[2])}", "lo": number(m[1]), "hi": number(m[2]), "noun": m[3]}
        if (m := SIDE.search(f)) and not NO_NOUN.match(m[3]):
            n, least = number(m[2]), bool(re.fullmatch(_LEAST, m[1]))
            return {"kind": "number", "n": f"{n}-" if least else f"-{n}", "lo": n if least else None, "hi": None if least else n, "noun": m[3]}
    return None


KINDS = ("picks", "lead", "far", "stay_least", "stay_most", "number", "share")


def tests(rule: dict, usable: list[dict], here: bool, today: date, stems) -> list[dict]:
    """[{field, bad, why, also}]: the value just outside of the limit. `here`: the rule is about the form with these fields."""
    k, n = rule["kind"], rule["n"]
    text = lambda f: fold(f"{f['name']} {f.get('field_name') or ''}".replace("_", " "))  # noqa: E731
    when = [f for f in usable if f["type"] == "date" and not PAST.search(text(f))]
    if k in ("lead", "far") and here and when:
        day = today + timedelta(n - 1 if k == "lead" else n + 3)
        if k == "lead" and n < 1:
            return []
        also = [(when[1], str(day + timedelta(2)))] if len(when) > 1 else []
        return [{"field": when[0], "bad": str(day), "also": also, "why": f"the day {day}, {(day - today).days} days from today"}]
    if k == "picks" and here:
        groups: dict[str, list[dict]] = {}
        for f in usable:
            if f["type"] == "checkbox" and not f.get("checked"):
                groups.setdefault(f.get("legend") or f.get("field_name") or "", []).append(f)
        mine = [g for name, g in groups.items() if len(g) > n and (fold(rule["quote"]) in fold(f"{name} {g[0].get('hint') or ''}") or len(groups) == 1)]
        return [{"field": mine[0][n], "bad": "true", "also": [(f, "true") for f in mine[0][:n]], "why": f"{n + 1} boxes ticked"}] if len(mine) == 1 else []
    if k.startswith("stay") and here and len(when) == 2:
        long = n + 1 if k == "stay_most" else n - 1
        start = inputs.soon()
        return [{"field": when[1], "bad": str(start + timedelta(long)), "also": [(when[0], str(start))], "why": f"{long} days from the first to the last"}] if long >= 1 else []
    if k == "number":
        noun, out = stems(rule["noun"]), []
        for f in usable:
            if not noun or not noun <= stems(f"{f['name']} {f.get('field_name') or ''}") or inputs.is_money(f):
                continue
            for bad, border in ((None if rule["hi"] is None else rule["hi"] + 1, f.get("max")), (None if rule["lo"] is None or rule["lo"] < 2 else rule["lo"] - 1, f.get("min"))):
                if bad is None or out:
                    continue
                if f["role"] == "select":
                    value = next((o["value"] for o in f["options"] or [] if re.match(rf"{bad}\b", o["text"].strip().translate(ARABIC_DIGITS)) and o["value"]), None)
                else:
                    value = None if border or not (f["type"] == "number" or re.search(r"\b(?:number|how many|quantity|count)\b|عدد|كم", text(f))) else str(bad)  # a border of the field itself is tried anyway
                if value:
                    out.append({"field": f, "bad": value, "why": f"{bad} in \"{f['name'][:60]}\""})
        return out
    if k == "share" and here:
        for f in usable:
            if f["role"] == "field" and f["type"] in ("number", "text", "") and (inputs.is_money(f) or re.search(r"[€$£]|\b(?:euros?|dollars?|pounds?|riyals?)\b|ريال|جنيه|يورو", text(f))):
                side = "hi" if rule["hi"] and (rule["hi"] > 100 or not rule["lo"]) else "lo"
                return [{"field": f, "bad": "", "why": f"less than {rule['lo']}% of it" if side == "lo" else f"more than {rule['hi']}% of it", "share": {"side": side, "rate": rule[side], "of": rule["of"], "quote": rule["quote"]}}]
    return []


def part_of(share: dict, obs: dict) -> str | None:
    """The amount just outside of "from 80% to 150% of our suggestion", when the page names one single suggestion."""
    root = lambda w: fold(w)[:6]  # noqa: E731
    want, quote = {root(w) for w in share["of"].split()[:1]}, fold(share["quote"])
    found = {p for line in obs.get("lines", []) if fold(line) not in quote and quote not in fold(line) and len(line) <= 200 and want & {root(w) for w in re.findall(r"[^\W\d_]{3,}", line)}
             and len(got := set(prices(line))) == 1 for p in got}
    if len(found) != 1:
        return None
    x = Decimal(next(iter(found))) * share["rate"] / 100
    bad = ceil(x) + 1 if share["side"] == "hi" else floor(x) - 1
    return str(bad) if bad > 0 else None
