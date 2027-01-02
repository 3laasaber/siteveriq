"""The rules that a site writes about itself, on any of its pages: "Members are at least 16 years old", "The late charge is never
more than €5.00", "Calls take place from Monday to Friday between 9:00 and 17:00". They are read wherever they stand and tried out
where they apply, which often is another page. The site's own words are the measure, so no opinion is needed.

Reading is done by patterns here and, when a model is at hand, by the model as well; what the model returns must be quoted from the
page (see `from_model`). Whether a rule is kept is always decided here. Nothing in this file knows a particular site.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from ..checks import ARABIC_DIGITS, parse_money
from . import inputs, limits
from .oracles import AMOUNT, DAYS, amounts, fold, suspect

RULE_PAGE = re.compile(r"\b(?:rules?|terms|conditions|polic(?:y|ies)|promises?|guarantees?|how it works|faq|help|questions|good to know|prices and fees)\b|شروط|قواعد|سياسه|احكام|ضمان|اسئله|تعليمات|كيف يعمل")
NUMBERS = {w: n for n, words in enumerate(("one واحد واحده", "two اثنين اثنان", "three ثلاثه ثلاث", "four اربعه اربع", "five خمسه خمس", "six سته ست"), 1) for w in words.split()}
_N = rf"(\d{{1,3}}|{'|'.join(NUMBERS)})"
_CUR = r"(?:[$€£]|egp|usd|eur|gbp|sar|aed|riyals?|pounds?|euros?|dollars?|dirhams?|جنيها?|ريالا?|درهما?|ر\.س|ج\.م)"
_AMOUNT = rf"(?:{_CUR}\s*(\d[\d,٬]*(?:[.٫]\d+)?)|(\d[\d,٬]*(?:[.٫]\d+)?)\s*{_CUR})"
MOST = r"(?:(?:never|not|no|cannot be|can't be) (?:be )?(?:more|higher|greater) than|does not exceed|never exceeds?|cannot exceed|at most|up to|maximum(?: of| is)?|limited to|لا (?:يزيد|تزيد|يتجاوز|تتجاوز) (?:عن |علي )?|بحد اقصي|حتي|الحد الاقصي)"
AGE = re.compile(rf"\b(?:at least|minimum age(?: is| of)?:?|from the age of|must be|over the age of|older than|aged)\s+{_N}(?: years?)?(?: of age| old| or (?:older|over|above)| and (?:over|older|above))\b"
                 rf"|\b(?:at least|minimum age(?: is| of)?:?)\s+{_N} years\b(?! of (?:experience|service))|\bminimum age(?: is| of)?:?\s+{_N}\b"
                 rf"|(?:لا يقل (?:عمره?ا?|السن|سنه?ا?|العمر)(?: [^\\W\\d_]+)? عن|الحد الادني (?:للعمر|للسن)(?: هو)?:?)\s*{_N}|(?:عمره?ا?|العمر|السن) {_N} (?:سنه|عاما?) (?:علي الاقل|فاكثر|او اكثر)")
CAP = re.compile(rf"(.{{0,110}}?)\b{MOST}\s*{_AMOUNT}")
TOGETHER = re.compile(r"\b(?:at the same time|at once|at a time|at any time|per (?:member|person|customer|account|user)|for (?:each|one) (?:member|person|customer|account))\b|في نفس الوقت|في الوقت نفسه|في وقت واحد|لكل (?:عضو|عميل|حساب|شخص)")
COUNT = re.compile(rf"\b(?:(?:can|may) (?:only )?(?:have|keep|hold)|at most|no more than|not more than|up to|a maximum of|maximum(?: of)?|only|(?:تكون |يكون )?لديك|بحد اقصي|لا يزيد عن|حتي|طلب|حجز)\s+(?:up to |at most |only |a maximum of )?{_N}\s+((?:[^\W\d_]+\s+){{0,2}}[^\W\d_]{{4,}})")
CLOSED = re.compile(r"\b(?:there are |we (?:have|offer|do) )?no ((?:[^\W\d_]+ ){0,2}[^\W\d_]{4,}) (?:are possible |take place )?on (.+)|لا (?:توجد )?([^\W\d_]{4,}) (?:في |ايام |يومي |يوم |ايام )+(.+)")
HOURS = re.compile(r"(?:between|from|بين|من)\s+(?:الساعه )?(\d{1,2})(?::(\d\d))?\s*(am|pm|صباحا|مساء)?\s*(?:and|to|until|-|–|و|الي|حتي)\s*(?:الساعه )?(\d{1,2})(?::(\d\d))?\s*(am|pm|صباحا|مساء)?(?!\s*(?:%|\d|characters|letters|years|days|people|guests|minutes|hours|percent))")
_DAY = "|".join(sorted(map(re.escape, DAYS), key=len, reverse=True))
WEEK = re.compile(rf"\b({_DAY})\s*(?:to|until|through|-|–|الي|حتي)\s*(?:يوم )?({_DAY})\b")
SECRET = re.compile(r"^(?P<what>.{4,90}?)\s+(?:is|are|stays?|remains?)\s+(?:strictly )?(?:confidential|only (?:known|visible|shown) to|(?:known|visible|shown) only to)\b|^(?P<ar>.{4,90}?)\s+(?:سريه?|لا يعرفه?ا? الا|لا يظهر الا|لا تظهر الا)(?:\s|$)")
HEDGED = re.compile(r"\b(?:usually|normally|about|around|approximately|for example|e\.g\.|unless|except|recommend\w*|should|try to|may take)\b|عاده|حوالي|تقريبا|مثلا|ما لم|الا اذا|ننصح")
STAFF = re.compile(r"\b(?:agents?|employees?|staff|team|assistants?|clerks?|managers?|coach(?:es)?|librarians?)\b|موظف|وكيل|مدير|مدرب")  # a rule for some accounts, though none of ours has that name
_DULL = {"this", "that", "with", "from", "your", "their", "them", "they", "than", "then", "will", "have", "what", "when", "each", "every", "price", "amount", "amounts", "total", "give", "gives", "given",
         "save", "send", "submit", "add", "apply", "search", "update", "change", "get", "least", "year", "years", "old", "take", "place", "between", "only", "more", "most", "less", "over", "under", "one", "for", "the", "and", "are", "can", "may", "our", "you", "who", "accepts", "accept", "item", "time", "same", "never", "which", "site", "page",
         "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "hours", "working", "الاثنين", "الثلاثاء", "الاربعاء", "الخميس", "الجمعه", "السبت", "الاحد", "الساعه",
         "upcoming", "active", "new", "current", "different", "most", "هذا", "هذه", "قادمه", "الاكثر", "الوقت", "نفسه", "الذي", "التي", "سعر", "مبلغ", "المبلغ", "اجمالي", "الاجمالي", "علي", "الي", "عند", "لكل", "يمكن"}


def stems(text: str) -> set[str]:
    """What a sentence is about, without the ending of each word: viewing, viewings."""
    out = set()
    for w in re.findall(r"[^\W\d_]{3,}", fold(text)):
        if w in _DULL:
            continue
        w = re.sub(r"^(?:وال|بال|لل|ال)(?=\w{3})", "", w)
        out.add(re.sub(r"(?:ings|ies|es|s|ed|ing|y|e|ات|ون|ين|ه)$", "", w) if len(w) > 4 else w)
    return {w for w in out if len(w) >= 3}


def _number(x: str) -> int:
    return NUMBERS.get(x) or int(x)


def _hour(h: str, m: str | None, half: str | None) -> int | None:
    n = int(h) % 12 + 12 if half in ("pm", "مساء") else int(h) % 12 if half in ("am", "صباحا") else int(h)
    return n * 60 + int(m or 0) if n <= 24 and int(m or 0) < 60 else None


def sentences(obs: dict) -> list[tuple[str, str]]:
    """The sentences of a page as they are written there, each with the heading above it. Names of controls and entries of a list of records are no rules."""
    controls = {fold(e["name"]) for e in obs.get("elements", [])}
    heads, above = {fold(h) for h in obs.get("headings", [])}, ""
    out = []
    for line in obs.get("lines", []):
        if fold(line) in heads:
            above = line
            continue
        if fold(line) in controls:
            continue
        out += [(x.strip(), above) for x in re.split(r"(?<=[.!?؟])\s+(?=[^\W\d_a-z])|\s*[;؛]\s*", line) if 12 <= len(x.strip()) <= 220]
    return out


def _roles(text: str, roles: list[str]) -> list[str]:
    """Accounts named in the text: "Agents may ..." for the account "agent"."""
    words_ = stems(text)
    return [r for r in roles if stems(re.sub(r"\d+", "", r)) & words_]


def read(obs: dict, roles: list[str] = ()) -> list[dict]:
    """Every rule on this page that can be tried out: {kind, ..., quote, about, roles}."""
    out: list[dict] = []
    head = " ".join(obs.get("headings", [])[:1])
    for said, above in sentences(obs):
        f = fold(said)
        if said.endswith("?") or said.endswith("؟") or HEDGED.search(f):
            continue
        base = {"quote": said[:200], "url": obs["url"], "about": stems(said), "page": stems(head), "roles": []}
        if (m := AGE.search(f)) and 5 <= (n := _number(next(x for x in m.groups() if x))) <= 21:
            out.append({**base, "kind": "age", "n": n})
            continue
        if m := CAP.search(f):
            n = parse_money((m[2] or m[3]).replace("٬", ","))
            loose = re.search(rf"\b(?:up to|حتي)\s*{_AMOUNT}", m.group()) and not re.search(r"\b(?:can|may|allowed|limit\w*|entitled)\b|يمكن|يسمح|يحق", m[1])  # "Save up to $30" is advertising
            if n and n > 0 and not loose:
                named = _roles(m[1], list(roles)) or (["?"] if STAFF.search(m[1]) else [])
                out.append({**base, "kind": "most", "n": n, "about": stems(m[1]) or stems(above) or base["about"], "subject": stems(_subject(m[1])) or (set() if stems(m[1]) else stems(above)), "roles": named[-1:]})
                continue
        if TOGETHER.search(f) and (m := COUNT.search(f)):
            n = _number(m[1])
            if 1 <= n <= 5:
                out.append({**base, "kind": "count", "n": n, "about": stems(TOGETHER.sub(" ", m[2]))})
                continue
        if (m := HOURS.search(f)) and (":" in m.group() or m[3] or m[6] or re.search(r"clock|hours|call|open|time|الساعه|مواعيد", f)):
            lo, hi = _hour(m[1], m[2], m[3] or (m[6] if m[6] and int(m[1]) < int(m[4]) else None)), _hour(m[4], m[5], m[6])
            if lo is not None and hi is not None and hi - lo >= 120:
                w = WEEK.search(f)
                days = None
                if w:
                    a, b = DAYS[w[1]], DAYS[w[2]]
                    days = {(a + i) % 7 for i in range((b - a) % 7 + 1)}
                out.append({**base, "kind": "hours", "from": lo, "to": hi, "days": days})
                continue
        if (m := CLOSED.search(f)) and (shut := {DAYS[d] for d in re.findall(rf"\bو?({_DAY})s?\b", m[2] or m[4])}):
            out.append({**base, "kind": "closed", "days": shut, "about": stems(m[1] or m[3])})
            continue
        if m := SECRET.search(f):
            what, named = m["what"] or m["ar"], _roles(f[m.end("what") if m["what"] else m.end("ar"):], list(roles))
            if named and len(stems(what)) >= 2:
                out.append({**base, "kind": "secret", "about": stems(what), "roles": named})
            continue
        if got := limits.read(f):
            out.append({**base, **got, "about": base["about"] | stems(above), "roles": _roles(f, list(roles))[:2] or (["?"] if STAFF.search(f) else [])})
    return out


def _subject(before: str) -> str:  # one word alone names too much
    """"The late charge is never more than": late charge."""
    m = re.search(r"(?:^|[.,:]\s*)(?:the|a|an|our|your)?\s*((?:[^\W\d_]+ ){1,3}?[^\W\d_]+)\s+(?:is|are|can|will|may)?\s*$", before)
    return m[1].strip() if m and len(m[1].split()) >= 2 else ""


# ---------- what the model reads ----------
KINDS = ["minimum_age", "maximum_amount", "maximum_number_at_the_same_time", "opening_hours"]


def question(obs: dict) -> str:
    return "\n".join([
        "This page of a website holds rules or promises. List only rules with a number that a visitor could break by using a form of the site.",
        "quote: the whole sentence, copied exactly from the page. kind: what it limits. number: the limit, digits only. about: the thing that is limited, in one or two words of the page.",
        "Leave out descriptions, examples and prices. An empty list is a good answer.",
        f"<page>\nTitle: {obs['title']}\nText: {obs['text'][:3500]}\n</page>"])


def from_model(ans: dict, obs: dict, known: list[dict]) -> list[dict]:
    """What the model read, as far as the page really says it: the sentence stands there, and so does its number."""
    out, text = [], fold(obs["text"])
    for r in ans.get("rules", []):
        q = fold(r["quote"]).strip(" .\"'")
        n = parse_money(str(r["number"]).translate(ARABIC_DIGITS))
        if len(q) < 12 or q not in text or n is None or any(fold(k["quote"]).strip(" .") in q or q in fold(k["quote"]) for k in known):
            continue
        said = {_number(x) for x in re.findall(rf"\b{_N}\b", q)} | {parse_money(x.group()) for x in AMOUNT.finditer(q) if re.search(r"\d", x.group())}
        about = stems(r["about"])
        if n not in said or not about or not about <= stems(q) or HEDGED.search(q):
            continue
        base = {"quote": r["quote"][:200], "url": obs["url"], "about": about, "page": set(), "roles": [], "by": "model"}
        if r["kind"] == "minimum_age" and 5 <= n <= 21:
            out.append({**base, "kind": "age", "n": int(n)})
        elif r["kind"] == "maximum_amount" and n > 0 and re.search(_CUR, q):
            out.append({**base, "kind": "most", "n": n, "subject": set()})
        elif r["kind"] == "maximum_number_at_the_same_time" and 1 <= n <= 5:
            out.append({**base, "kind": "count", "n": int(n)})
    return out


# ---------- where a rule applies ----------
BIRTH = re.compile(r"birth|\bdob\b|\bborn\b|الميلاد")
OLD = re.compile(r"^(?:your |the )?age\b|\bage\b(?! group)|^(?:ال)?(?:عمر|سن)\b")


WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _minutes(value: str) -> int | None:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d\d)\s*(am|pm)?\s*", fold(value))
    return _hour(m[1], m[2], m[3]) if m else None


def same_rule(a: dict, b: dict) -> bool:
    """One rule, written on two pages or in two ways: "at most 3 viewings at the same time", "3 upcoming viewings at the same time"."""
    keys = ("kind", "n", "from", "to", "days")
    return all(a.get(k) == b.get(k) for k in keys) and bool(a["about"] & b["about"]) and set(a["roles"]) == set(b["roles"])


def applies(rule: dict, role: str) -> bool:
    mine = stems(re.sub(r"\d+", "", role))
    return not rule["roles"] or bool(mine) and any(stems(re.sub(r"\d+", "", r)) == mine for r in rule["roles"])


def years_ago(n: int, today: date) -> date:
    return today.replace(year=today.year - n) if (today.month, today.day) != (2, 29) else date(today.year - n, 2, 28)


def tests(rule: dict, fields: list[dict], button: str, place: set[str], same_page: bool, today: date) -> list[dict]:
    """[{field, bad, why, also: [(field, value)]}]: how this form would break the rule. `place`: what the page with the form is about."""
    usable = [f for f in fields if not f.get("disabled") and f["role"] in ("field", "select")]
    text = lambda f: fold(f"{f['name']} {f.get('field_name') or ''}".replace("_", " "))  # noqa: E731
    out: list[dict] = []
    if rule["kind"] in limits.KINDS:
        return limits.tests(rule, [f for f in fields if not f.get("disabled")] if rule["kind"] == "picks" else usable, same_page or bool((rule["about"] | rule["page"]) & (place | stems(button))), today, stems)
    if rule["kind"] == "age":
        for f in usable:
            if f["role"] == "field" and BIRTH.search(text(f)) and f["type"] in ("date", "text", ""):
                young = years_ago(rule["n"], today) + timedelta(30)
                form = inputs.DAY_FORMAT.search(f"{f['name']} {f.get('placeholder') or ''} {f.get('hint') or ''}")
                if f["type"] != "date" and not form:
                    continue
                out.append({"field": f, "bad": str(young) if f["type"] == "date" else inputs.written(young, form), "why": f"a date of birth {rule['n'] - 1} years ago"})
            elif f["role"] == "field" and OLD.search(text(f)) and f["type"] in ("number", "text", ""):
                out.append({"field": f, "bad": str(rule["n"] - 1), "why": f"the age {rule['n'] - 1}"})
    elif rule["kind"] == "most":
        for f in usable:
            if inputs.is_money(f) or (f["role"] == "field" and f["type"] in ("number", "text", "") and re.search(_CUR, fold(f.get("hint") or ""))):
                mine = stems(f"{f['name']} {button} {f.get('hint') or ''}")
                top = parse_money(f.get("max") or "")
                if (mine & rule["about"] or (same_page and fold(rule["quote"]) in fold(f.get("hint") or ""))) and (top is None or top > rule["n"]):
                    out.append({"field": f, "bad": f"{rule['n'] + 1:f}", "why": f"{rule['n'] + 1:f}, above the limit of {rule['n']:f}"})
    elif rule["kind"] == "closed":
        for f in usable:
            if f["type"] == "date" and (same_page or rule["about"] & (place | stems(button))) and (shut := next((d for i in range(10, 17) if (d := today + timedelta(i)).weekday() in rule["days"]), None)):
                out.append({"field": f, "bad": str(shut), "why": f"a {WEEKDAYS[shut.weekday()]}"})
    elif rule["kind"] == "hours":
        clock = next((f for f in usable if f["type"] in ("time", "datetime-local") or (f["role"] == "select" and sum(_minutes(o["text"]) is not None for o in f["options"] or []) >= 3)), None)
        if clock and (same_page or (rule["about"] - stems("hours between monday friday")) & (place | stems(button))):
            day = next((f for f in usable if f["type"] == "date"), None)
            late = 23 * 60 if rule["to"] <= 22 * 60 else 3 * 60 if rule["from"] >= 4 * 60 else None
            if clock["role"] == "select":
                pick = next((o for o in clock["options"] if (m := _minutes(o["text"])) is not None and not rule["from"] <= m <= rule["to"]), None)
                if pick:
                    out.append({"field": clock, "bad": pick["value"], "why": f"the time {pick['text']}"})
            elif late is not None:
                t = f"{late // 60:02d}:00"
                out.append({"field": clock, "bad": t if clock["type"] == "time" else f"{inputs.soon()}T{t}", "why": f"the time {t}"})
            if rule["days"] and day and clock["type"] != "datetime-local" and (shut := next((d for i in range(10, 17) if (d := today + timedelta(i)).weekday() not in rule["days"]), None)):
                fine = f"{(rule['from'] + 60) // 60:02d}:00"
                out.append({"field": day, "bad": str(shut), "why": f"a {WEEKDAYS[shut.weekday()]}", "also": [(clock, fine)] if clock["role"] == "field" else []})
    return out


EDITS = re.compile(r"\b(?:save|change|move|update|edit|reschedule|cancel|remove|delete)\b|حفظ|تعديل|تغيير|نقل|تحديث|الغاء|حذف")


def counted(rule: dict, button: str, url: str, headings: list[str]) -> bool:
    """Is this the form with which one more of them is made?"""
    if rule["kind"] != "count" or EDITS.search(fold(button)):  # a new time for one viewing does not make a second viewing
        return False
    return bool(rule["about"] & stems(f"{button} {' '.join(headings[:1])} {re.sub(r'[/_-]', ' ', url)}"))


# ---------- what the pages show ----------
def check_shown(obs: dict, rules: list[dict], role: str) -> list[dict]:
    """A value on this page that the site's own rule excludes."""
    text = [x for x in obs.get("lines", []) if len(x) <= 160]
    for r in rules:
        if r["kind"] == "most" and len(r.get("subject") or ()) >= 2 and not r["roles"]:
            same = lambda label: r["subject"] <= stems(label) and len(label.split()) <= 5 and not re.search(r"total|sum|اجمالي|مجموع", fold(label))  # noqa: E731
            rows = [(a, v, line) for a, v, line in amounts({"lines": [x for x in text if fold(x) not in fold(r["quote"])]}) if same(a)]
            for c in obs.get("collections", []):
                if c["kind"] == "table":
                    for i, h in enumerate(c["headers"]):
                        if same(h):
                            rows += [(h, v, " | ".join(cells)) for cells in c["cells"] if i < len(cells) and (v := parse_money(cells[i].translate(ARABIC_DIGITS))) is not None and re.search(r"\d", cells[i])]
            over = next(((a, v, line) for a, v, line in rows if v > r["n"]), None)
            if over:
                return [suspect("agent_house_rule", "high", {"rule": r["quote"], "shown": f"{over[0]}: {over[1]}"}, f"The site says: {r['quote']}", f"The page shows '{over[0]}: {over[1]}'.", "")]
        if r["kind"] == "secret" and not any(stems(re.sub(r"\d+", "", x)) == stems(re.sub(r"\d+", "", role)) for x in r["roles"]):
            own = {fold(e["name"]) for e in obs.get("elements", [])}
            for label, value in obs.get("pairs", []):
                if r["about"] <= stems(label) and re.search(r"\d", value) and fold(label) not in own and len(label) <= 80:
                    return [suspect("agent_secret_shown", "critical", {"rule": r["quote"], "label": label[:80], "visitor": role or ""}, f"The site says: {r['quote']}",
                                    f"The page shows '{label[:80]}' to {'the account ' + role if role else 'every visitor'}.", label[:80])]
    return []
