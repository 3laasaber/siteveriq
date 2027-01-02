"""Measurements over what the browser showed. No model is asked here.

Each function returns suspects: something computed to be wrong, with the numbers that show it. A suspect becomes a
finding only after the same test gives the same result again in a fresh session (see runner.py). Weaker signals are
returned as `facts`: plain sentences for the model to weigh, never findings by themselves.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlsplit

from ..checks import ARABIC_DIGITS, parse_money

AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": None})
NEXT = re.compile(r"^(next|next page|older|more|load more|show more|›|»|→|>|التالي|المزيد|عرض المزيد|الصفحة التالية)\W*$", re.I)
AMOUNT = re.compile(r"[-−–]?\s*(?:[$€£]|EGP|USD|EUR|SAR|AED|ج\.م|ر\.س)?\s*[-−–]?\d[\d,٬]*(?:[.٫]\d+)?\s*(?:(?:[$€£]|EGP|USD|EUR|SAR|AED|جنيه|ريال|ج\.م|ر\.س)(?!\d))?", re.I)
SUB = re.compile(r"sub-?\s?total|items? total|المجموع الفرعي", re.I)
DUE = re.compile(r"(balance|amount) (due|owed|owing)|still to pay|المبلغ المستحق|الرصيد المستحق", re.I)
PAID = re.compile(r"payments? received|already paid|^paid\b|deposit paid|المدفوع|دفعة مستلمة", re.I)
TOTAL = re.compile(r"\btotal\b|(?:balance|amount) (?:due|owed|owing)|to pay|الإجمالي|الاجمالي|المجموع الكلي|المبلغ المستحق|الرصيد المستحق", re.I)
OFF = re.compile(r"discount|coupon|promo|saving|خصم|كوبون", re.I)
TAX = re.compile(r"\s*(?:vat|(?:sales )?tax|gst|ضريبة|القيمة المضافة)\b", re.I)
EXTRA = re.compile(r"shipping|delivery|tax|vat|fee|service|الشحن|التوصيل|ضريبة|رسوم", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
TOL = Decimal("0.011")


def fold(s: str) -> str:
    """Compare text the way a person reads it: no case, accents, Arabic letter variants or digit scripts."""
    s = unicodedata.normalize("NFKD", (s or "").casefold())
    s = "".join(c for c in s if not unicodedata.combining(c)).translate(AR_FOLD).translate(ARABIC_DIGITS)
    return re.sub(r"\s+", " ", s).strip()


def suspect(kind: str, severity: str, params: dict, expected: str, observed: str, quote: str = "", **evidence) -> dict:
    return {"kind": kind, "severity": severity, "params": params, "expected": expected, "observed": observed,
            "quote": quote, "evidence": evidence}


def main_list(obs: dict) -> dict | None:
    """The list the page is about: the one with most text that is not in the header or footer."""
    return next((c for c in obs.get("collections", []) if not c.get("footer")), None)


PAGE_NO = re.compile(r"(?:page|go to page|صفحة|الصفحة)?\s*(\d{1,3})", re.I)


def page_number(name: str) -> str | None:
    """"3", or "Page 3" as a screen reader hears it."""
    m = PAGE_NO.fullmatch(name.strip().translate(ARABIC_DIGITS))
    return m[1] if m else None


def next_control(obs: dict, page: int = 1) -> dict | None:
    """The control for the next page: one that says so, or the number after `page`."""
    inputs = {e.get("group") for e in obs.get("elements", []) if e["role"] == "field"} - {None}  # "More" beside a quantity is not a next page
    usable = [e for e in obs.get("elements", []) if not e.get("disabled") and e["role"] in ("link", "button", "clickable") and e.get("group") not in inputs]
    numbers = {n: e for e in usable if (n := page_number(e["name"]))}
    return next((e for e in usable if NEXT.match(e["name"].strip())), None) or (numbers.get(str(page + 1)) if len(numbers) >= 2 or page > 1 else None)


def has_more_pages(obs: dict) -> bool:
    nums = [e for e in obs.get("elements", []) if e["role"] in ("link", "button") and page_number(e["name"])]
    return next_control(obs) is not None or len(nums) >= 2


# ---------- search ----------
def not_searched(label: str, query: str, lst: dict | None, after: dict | None = None) -> bool:
    """The field says what it searches ("Number, subject or customer"), and in the entries that are not found the word stands only in
    another column ("Product"), or behind the customer's name: "Samira Khalaf, Mixer M1"."""
    parts = [x for x in re.split(r"\s*(?:[,،/]|\bor\b|\band\b|\bو(?=\w)|\bاو\b)\s*", fold(re.sub(r"\([^)]*\)", "", label))) if x]
    if len(parts) < 2 or not lst:
        return False
    if lst.get("kind") != "table" or not lst.get("headers"):
        return False
    heads = [fold(h) for h in lst["headers"]]
    named = [any(p in h or h in p for p in parts) if h else False for h in heads]
    if not any(named):
        return False
    q = fold(query)
    shown = {fold(t) for t in (after or {}).get("titles", [])}
    rows = [r for t, r in zip(lst["titles"], lst["cells"]) if fold(t) not in shown and any(q in fold(c) for c in r)]
    return bool(rows) and not any(named[i] and q in fold(re.split(r"[,،]", c)[0]) for r in rows for i, c in enumerate(r) if i < len(heads))


def check_search(query: str, before: dict | None, after: dict, corpus: list[str]) -> tuple[list[dict], list[str]]:
    """`corpus`: names of entries seen before on this list, in the same language and with the same filters."""
    now = main_list(after)
    shown = [fold(t) for t in (now or {}).get("titles", [])]
    q = fold(query)
    match = [t for t in dict.fromkeys(corpus) if q and q in fold(t)]
    out, facts = [], [f"The search for '{query}' shows {len(shown)} entries."]
    page = fold(after.get("text", ""))
    missing = [t for t in match if fold(t) not in shown and fold(t) not in page and not any(same_entry(t, x) for x in shown)]
    if missing and not has_more_pages(after):
        out.append(suspect("agent_search_miss", "high" if len(missing) == len(match) else "medium",
                           {"query": query, "missing": missing[0], "count": len(missing)},
                           f"'{missing[0]}' contains '{query}', so the search should show it.",
                           f"{len(missing)} of {len(match)} matching entries are not in the results."))
    old = {fold(x) for x in (before or {}).get("lines", [])}
    # An answer somewhere else on the page ("No tasks found" under a search field in the header): this list is not the one searched.
    answered = any(q not in x and not re.search(rf"\b{len(shown)}\b", x) for x in (fold(y) for y in after.get("lines", [])) if x and x not in old)
    if not match and now and shown and before and not answered and shown == [fold(t) for t in (main_list(before) or {}).get("titles", [])]:
        out.append(suspect("agent_search_ignored", "high", {"query": query, "count": len(shown)},
                           f"No entry contains '{query}', so the list should be empty.",
                           f"The same {len(shown)} entries are still shown."))
    odd = [t for t, full in zip((now or {}).get("titles", []), (now or {}).get("items", [])) if q not in fold(full)]
    if odd and match:
        facts.append(f"These results do not contain '{query}': {', '.join(odd[:4])}.")
    return out, facts


# ---------- filter ----------
def _values(options: list[str]) -> list[str]:
    return [o for o in options if len(fold(o)) > 1 and not re.match(r"(all|any(?:body|one|thing|time|where)?|every(?:body|one|thing|where)?|whole|choose|select|no (?:filter|preference)|--|—|كل|جميع|اختر|الكل|الجميع|اي)\b", fold(o))]


OPEN_STATE = re.compile(r"\b(?:open|waiting|unpaid|pending|outstanding|sent|issued|active|due|in progress)\b|مفتوح|انتظار|غير مدفوع|مستحق|جاري")
LATE_STATE = re.compile(r"\b(?:overdue|late|past due|urgent)\b|متاخر|فات موعد")


def _told_apart(lst: dict, names: list[str], like=None) -> tuple | None:
    """Where the entries say which option they belong to: a column of a table, or a line of its own in a card.
    (what was read, the option of every entry or None)"""
    if not lst or not lst["items"]:
        return None
    known = {fold(n): n for n in names}
    if lst["kind"] == "table":
        width = len(lst["cells"][0]) if lst.get("cells") else 0
        of = lambda i: [known.get(fold(r[i])) if len(r) > i else None for r in lst["cells"]]  # noqa: E731
        cols = [like[1]] if like and like[0] == "column" else range(width)
        best = max(((sum(x is not None for x in of(i)), -i) for i in cols), default=(0, 0))
        found, read = of(-best[1]) if width else [], ("column", -best[1])
    else:
        found, read = [next(iter(own)) if len(own := {known[fold(p)] for p in parts if fold(p) in known}) == 1 else None for parts in lst.get("parts") or []], ("line", 0)
    return (read, found) if (like and like[0] == read[0] and found) or sum(x is not None for x in found) >= max(2, 0.6 * len(lst["items"])) else None


def _compare_told(chosen: str, names: list[str], b: dict, before: list, a: dict | None, now: list, after: dict) -> list[dict]:
    want, out = fold(chosen), []
    fits = {fold(n) for n in names if fold(n) == want or (OPEN_STATE.search(want) and LATE_STATE.search(fold(n)))}
    items = a["items"] if a else []
    if wrong := [t for t, n in zip(items, now) if n and fold(n) not in fits]:
        out.append(suspect("agent_filter_wrong", "high", {"filter": chosen, "wrong": wrong[0][:90], "count": len(wrong)},
                           f"Only entries of '{chosen}' should be listed.", f"{len(wrong)} listed entries belong to something else.", wrong[0][:120]))
    shown = " \n ".join(fold(t) for t in [*(a["titles"] if a else []), *items]) + fold(after.get("text", ""))
    lost = [ti for ti, n in zip(b["titles"], before) if n and fold(n) == want and fold(ti) not in shown]
    if lost and not has_more_pages(after):
        out.append(suspect("agent_filter_drops", "high", {"filter": chosen, "missing": lost[0], "count": len(lost)},
                           f"'{lost[0]}' belongs to '{chosen}' and should stay in the list.", f"{len(lost)} matching entries disappeared."))
    return out


def check_filter(chosen: str, options: list[str], before: dict, after: dict) -> tuple[list[dict], list[str]]:
    b, a = main_list(before), main_list(after)
    names = _values(options)
    if fold(chosen) not in [fold(n) for n in names] or not b:
        return [], []
    if (told := _told_apart(b, names)) and (after_told := _told_apart(a, names, like=told[0]) if a and a["count"] else (told[0], [])):
        return _compare_told(chosen, names, b, told[1], a, after_told[1], after), []

    def word(n: str, t: str) -> bool:
        """The entry names this option, and not only as a part of a longer one: "Part received" is not "Received"."""
        longer = [fold(x) for x in names if fold(n) in fold(x) and fold(x) != fold(n)]
        rest = fold(t)
        for x in longer:
            rest = rest.replace(x, " ")
        return bool(re.search(rf"(?<!\w){re.escape(fold(n))}(?!\w)", rest))
    # Judge only when the entries themselves name their category; otherwise the page does not show what is right.
    told = [t for t in b["items"] if any(word(n, t) for n in names)]
    if len(told) < max(2, 0.6 * len(b["items"])):
        return [], [f"After choosing '{chosen}' the list went from {b['count']} to {(a or {}).get('count', 0)} entries."]
    out = []
    # Two labels side by side can be read as one word ("CodeBeginner"), so any trace of the chosen name counts for the entry.
    # What is overdue is still open: such an entry is not wrong under "Open".
    fits = {n for n in names if fold(n) == fold(chosen) or (OPEN_STATE.search(fold(chosen)) and LATE_STATE.search(fold(n)))}
    wrong = [t for t in (a or {}).get("items", []) if fold(chosen) not in fold(t) and any(word(n, t) for n in names if n not in fits) and not any(word(n, t) for n in fits)]
    if wrong:
        out.append(suspect("agent_filter_wrong", "high", {"filter": chosen, "wrong": wrong[0][:90], "count": len(wrong)},
                           f"Only entries of '{chosen}' should be listed.", f"{len(wrong)} listed entries belong to something else.",
                           wrong[0][:120]))
    shown = " \n ".join(fold(t) for k in ("titles", "items") for t in (a or {}).get(k, []))
    shown += fold(after.get("text", ""))  # one entry alone is not recognised as a list
    # An entry that names two of the options does not say which one it belongs to ("Ferrow Engineering, Office").
    lost = [ti for ti, t in zip(b["titles"], b["items"]) if word(chosen, t) and sum(word(n, t) for n in names) == 1 and fold(ti) not in shown]
    if lost and not has_more_pages(after):
        out.append(suspect("agent_filter_drops", "high", {"filter": chosen, "missing": lost[0], "count": len(lost)},
                           f"'{lost[0]}' belongs to '{chosen}' and should stay in the list.", f"{len(lost)} matching entries disappeared."))
    return out, []


def check_range(low: str | None, high: str | None, after: dict) -> list[dict]:
    a = main_list(after)
    lo, hi = parse_money(low or ""), parse_money(high or "")
    for item in (a or {}).get("items", []):
        p = price_of(item)
        if p is not None and ((lo is not None and p < lo) or (hi is not None and p > hi)):
            return [suspect("agent_filter_wrong", "high", {"filter": f"{low or '…'} – {high or '…'}", "wrong": item[:90], "count": 1},
                            f"Prices should be between {low or 'any'} and {high or 'any'}.", f"An entry with price {p} is listed.", item[:120])]
    return []


def price_of(item: str) -> Decimal | None:
    """The current price in an entry: an amount written with a currency; the last one when an old price is shown first."""
    cur = r"(?:[$€£]|EGP|USD|EUR|SAR|AED|جنيه|ريال|ج\.م|ر\.س)"
    num = r"\d[\d,٬]*(?:[.٫]\d+)?"
    text = (item or "").translate(ARABIC_DIGITS)
    found = re.findall(rf"{cur}\s*({num})|({num})\s*{cur}(?!\d)", text)  # "score 4.8 €120": the sign belongs to what it touches
    return parse_money(next(x for x in found[-1] if x)) if found else None


def name_in(lst: dict | None) -> tuple[str, str] | None:
    """(a name of two words as an entry shows it, the title of that entry): "Ines Marchetti" below a book."""
    if not lst:
        return None
    rows = lst["cells"] if lst["kind"] == "table" else lst.get("parts") or []
    for title, row in zip(lst["titles"], rows):
        for part in row:
            words_ = part.strip().split()
            if len(words_) == 2 and all(re.fullmatch(r"[A-ZÀ-Ý][a-zà-ÿ]{2,}|[\u0621-\u064a]{3,}", w) for w in words_) and fold(part) not in fold(title) and not any(c.isdigit() for c in part) \
                    and sum(fold(part) in [fold(x) for x in r] for r in rows) < len(rows):  # the same in every row: a state or a label
                return part.strip(), title
    return None


# ---------- sort ----------
def _key(text: str):
    t = text.translate(ARABIC_DIGITS).strip()
    if len(t) <= 40 and len(on := dates(t)) == 1:  # "Tue, 22 Sept 2026"; with a time of day behind it, that decides between two of one day
        at = re.search(r"\b(\d{1,2}):(\d\d)\b", t)
        y, m, d = next(iter(on))
        return ("d", (y, m, d, int(at[1]) if at else 0, int(at[2]) if at else 0))
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y", "%Y-%m-%d %H:%M"):
        try:
            d = datetime.strptime(t, f)
            return ("d", (d.year, d.month, d.day, d.hour, d.minute))
        except ValueError:
            continue
    if re.fullmatch(rf"\W*{AMOUNT.pattern}\W*%?", t, re.I) and (v := parse_money(t)) is not None:
        return ("n", float(v))
    return ("t", fold(t))


def ordered(values: list, down: bool | None) -> bool:
    up_ok = all(a <= b for a, b in zip(values, values[1:]))
    down_ok = all(a >= b for a, b in zip(values, values[1:]))
    return up_ok or down_ok if down is None else down_ok if down else up_ok


ARTICLE = re.compile(r"^(?:(?:the|an?|der|die|das|el|la|los|las|le|les)\s+|l['’]|ال(?=\w{3}))")


# States with an order of their own. Sorted by the alphabet, "Urgent" comes last.
SCALES = [{w: n for n, ws in enumerate(level) for w in ws.split("|")} for level in (
    ("low|minor|منخفض|منخفضه", "normal|medium|moderate|عادي|عاديه|متوسط|متوسطه", "high|major|عالي|عاليه|مرتفع|مرتفعه|مهم|مهمه", "urgent|critical|highest|blocker|عاجل|عاجله|حرج|حرجه"),)]
SCALE_NAME = re.compile(r"\burgen|\bpriorit|\bseverit|\bimportan|\bcritical|اولويه|عاجل|استعجال|الاهم|خطوره")


def on_scale(lst: dict) -> list[int] | None:
    """The place of every entry on such a scale, as far as the entries name one."""
    if lst["kind"] == "table":
        rows = [[fold(c) for c in r] for r in lst["cells"]]
    else:
        rows = [[fold(p) for p in parts] for parts in lst.get("parts") or []]
    for scale in SCALES:
        found = [next((scale[c] for c in r if c in scale), None) for r in rows]
        if len(found) >= 3 and None not in found and len(set(found)) >= 2:
            return found
    return None


def own_order(words_: list[str]) -> bool:
    """A few words that come again and again, each in one block: "Lead, Qualified, Proposal, Won" has an order of its own, which nobody can judge."""
    blocks = [w for i, w in enumerate(words_) if not i or words_[i - 1] != w]
    return len(blocks) == len(set(blocks)) < len(words_) and len(words_) >= 2 * len(blocks)


def check_sort(label: str, after: dict, column: str | None = None) -> tuple[list[dict], list[str]]:
    """`label` names the order asked for, e.g. "Price: low to high"; `column` a table header that was clicked."""
    a = main_list(after)
    if not a or a["count"] < 3:
        return [], []
    f = fold(label)
    down = True if re.search(r"high to low|highest|desc|newest|latest|z ?[-–to]+ ?a|من الاعلي|الاحدث|تنازلي", f) else \
        False if re.search(r"low to high|lowest|asc|oldest|a ?[-–to]+ ?z|من الاقل|الاقدم|تصاعدي", f) else None
    values: list | None = None
    if SCALE_NAME.search(f) and (places := on_scale(a)):
        if ordered(places, True if re.search(r"\bmost\b|highest|urgent first|الاكثر|الاعلي|عاجله? اولا|الاهم", f) else down if not column else None):
            return [], []
        i = next(i for i, (x, y) in enumerate(zip(places, places[1:])) if x < y)
        return [suspect("agent_sort_wrong", "medium", {"order": label, "first": a["titles"][i][:60], "second": a["titles"][i + 1][:60]}, f"The entries should be in the order '{label}'.",
                        f"A more urgent entry ('{a['titles'][i + 1][:60]}') comes after a less urgent one.", a["items"][i][:120])], []
    if column and a["kind"] == "table":
        heads = [fold(re.sub(r"[▲▼↑↓⇅↕]", "", h)) for h in a["headers"]]
        want = fold(re.sub(r"[▲▼↑↓⇅↕]", "", column))
        if want in heads:
            i = heads.index(want)
            keys = [_key(r[i]) for r in a["cells"] if i < len(r) and r[i].strip() not in ("", "-", "—")]
            if len({k[0] for k in keys}) == 1 and not (keys[0][0] == "t" and own_order([k[1] for k in keys])):
                values = [k[1] for k in keys]
    elif re.search(r"price|cost|سعر", f):
        prices = [price_of(t) for t in a["items"]]
        values = prices if all(p is not None for p in prices) else None
    elif re.search(r"name|title|alphabet|a ?[-–] ?z|الاسم|ابجدي", f):
        values = [fold(t) for t in a["titles"]]
        if ordered([ARTICLE.sub("", v) for v in values], down):  # libraries and shops file "The Clock" under C
            return [], []
    if values is None or len(values) < 3 or ordered(values, down):
        return [], [f"After sorting by '{label}' the first entries are: {'; '.join(a['titles'][:5])}."] if values is None else []
    i = next(i for i, (x, y) in enumerate(zip(values, values[1:])) if (x < y if down else x > y))
    return [suspect("agent_sort_wrong", "medium", {"order": label, "first": str(values[i]), "second": str(values[i + 1])},
                    f"The entries should be in the order '{label}'.", f"{values[i]} is directly before {values[i + 1]}.",
                    a["items"][i][:120], order=[str(v) for v in values[:12]])], []


# ---------- pages of a list ----------
MONTHS = {m: i for i, names in enumerate((
    "january jan يناير", "february feb فبراير", "march mar مارس", "april apr ابريل", "may مايو", "june jun يونيو", "july jul يوليو",
    "august aug اغسطس", "september sep sept سبتمبر", "october oct اكتوبر", "november nov نوفمبر", "december dec ديسمبر"), 1) for m in names.split()}
_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))


def dates(text: str) -> set[tuple[int, int, int]]:
    """Dates written out unambiguously. 04/05/2026 is left out: nobody can tell which part is the day."""
    t = fold(text)
    out = {(int(y), int(m), int(d)) for y, m, d in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", t)}
    out |= {(int(y), MONTHS[m], int(d)) for d, m, y in re.findall(rf"\b(\d{{1,2}})\s+({_NAMES})\.?,?\s+(20\d\d)\b", t)}
    out |= {(int(y), MONTHS[m], int(d)) for m, d, y in re.findall(rf"\b({_NAMES})\.?\s+(\d{{1,2}}),?\s+(20\d\d)\b", t)}
    for a, b, y in re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", t):
        if int(a) > 12 or a == b:
            out.add((int(y), int(b), int(a)))
        elif int(b) > 12:
            out.add((int(y), int(a), int(b)))
    return out


def days_of(text: str) -> set[tuple[int, int]]:
    """(day, month) of every date that is written out, with or without its year."""
    t = fold(text)
    out = {(d, m) for _, m, d in dates(text)}
    out |= {(int(d), MONTHS[m]) for d, m in re.findall(rf"\b(\d{{1,2}})\s+({_NAMES})\b", t)}
    return out | {(int(d), MONTHS[m]) for m, d in re.findall(rf"\b({_NAMES})\.?\s+(\d{{1,2}})(?!\d|:)", t)}


DAYS = {n: i for i, names in enumerate((
    "monday mon الاثنين الإثنين", "tuesday tue tues الثلاثاء", "wednesday wed الاربعاء", "thursday thu thurs الخميس", "friday fri الجمعة", "saturday sat السبت", "sunday sun الاحد"))
        for n in (fold(x) for x in names.split())}
_DAYS = "|".join(sorted(DAYS, key=len, reverse=True))
SHUT = re.compile(rf"\b({_DAYS})\b(?:\s+(?:and|و|to|-|–)\s*({_DAYS})\b)?\W{{0,6}}(?:(?:is|are|we are|the \w+ is|العياده|المتجر|يوم)\s+)?(?:closed|day off|مغلق|مغلقه|عطله|اجازه)\b")
SHUT_ON = re.compile(rf"\b(?:closed (?:on )?|(?:مغلق|مغلقه|عطله) (?:يوم |ايام )?)({_DAYS})s?\b(?:\s+(?:and|و)\s*({_DAYS})s?\b)?")
SLOT = re.compile(r"\b(20\d\d-\d\d-\d\d)(?:t|%20|\+| )\d\d(?::|%3a)\d\d", re.I)


def check_weekday(obs: dict) -> list[dict]:
    """The day of the week written beside a date is simple to calculate."""
    t = fold(obs.get("text", ""))
    found = [(d, (int(y), MONTHS[m], int(n))) for d, n, m, y in re.findall(rf"\b({_DAYS})\b[,،]?\s+(\d{{1,2}})\s+({_NAMES})\.?,?\s+(20\d\d)\b", t)]
    found += [(d, (int(y), MONTHS[m], int(n))) for d, m, n, y in re.findall(rf"\b({_DAYS})\b[,،]?\s+({_NAMES})\.?\s+(\d{{1,2}}),?\s+(20\d\d)\b", t)]
    found += [(d, (int(y), int(m), int(n))) for d, y, m, n in re.findall(rf"\b({_DAYS})\b[,،]?\s+(20\d\d)-(\d\d)-(\d\d)\b", t)]
    for said, when in found:
        try:
            right = date(*when).weekday()
        except ValueError:
            continue
        if DAYS[said] != right:
            latin = said.isascii()
            name = next(n for n, i in DAYS.items() if i == right and n.isascii() == latin)
            shown = "-".join(f"{x:02d}" for x in when)
            return [suspect("agent_weekday", "high", {"date": shown, "shown": said, "right": name}, f"{shown} is a {name}.", f"The page says {said}.", "")]
    return []


def closed_days(obs: dict) -> set[int]:
    """Weekdays on which the site says it is closed."""
    text, out = fold(obs.get("text", "")), set()
    for a, b in [*SHUT.findall(text), *SHUT_ON.findall(text)]:
        out |= {DAYS[a], *([DAYS[b]] if b else [])}
    return out


def check_closed(obs: dict, closed: set[int]) -> list[dict]:
    """Times are offered on a day on which the site says it is closed."""
    for e in obs.get("elements", []):
        m = SLOT.search(e.get("href") or "")
        if m and not e.get("disabled") and date.fromisoformat(m[1]).weekday() in closed:
            day = next(n for n, i in DAYS.items() if i == date.fromisoformat(m[1]).weekday())
            return [suspect("agent_closed_day", "medium", {"date": m[1]}, f"Nothing is offered on {day}: the site says it is closed then.",
                            f"It offers {e['name'][:40]} on {m[1]}.", e["name"][:40])]
    return []


def check_declared(obs: dict) -> list[dict]:
    """The page says that it is English, and is written in Arabic, or the other way round. Screen readers then read it aloud wrongly."""
    lang, t = (obs.get("lang") or "").lower()[:2], obs.get("text", "")
    arabic, latin = len(re.findall(r"[\u0621-\u064A]", t)), len(re.findall(r"[A-Za-z]", t))
    real = "ar" if arabic > 80 and latin < 0.25 * arabic else "en" if latin > 80 and arabic < 0.1 * latin else ""
    if not real or lang not in ("ar", "en") or lang == real:
        return []
    return [suspect("agent_lang_wrong", "medium", {"declared": lang, "real": real}, f"The page says lang=\"{real}\".", f"It says lang=\"{lang}\".")]


def check_language(before: dict, after: dict) -> list[dict]:
    """The answer to a form is in the language of its page. Only whole sentences count, not names or codes."""
    arabic = (after.get("lang") or "").startswith("ar")
    if check_declared(after):  # the page only says that it is in another language: see there
        return []
    if not arabic and not (after.get("lang") or "").startswith("en"):
        return []
    other = re.compile(r"(?:\b[A-Za-z]+\b[ ,'’]+){3,}[A-Za-z]{2,}" if arabic else r"(?:[\u0621-\u064a]{2,}\s+){2,}[\u0621-\u064a]{2,}")
    own = re.compile(r"[\u0621-\u064a]" if arabic else r"[A-Za-z]")
    for line in added_lines(before, after, 40):
        if other.search(line) and not own.search(line) and (BAD.search(line) or _DONE_WORDS.search(line)):
            return [suspect("agent_untranslated", "medium", {"text": line[:120]},
                            f"The message is in {'Arabic' if arabic else 'English'}, like the page.", f"It says '{line[:120]}'.", line[:120])]
    return []


FINISHED = re.compile(r"^(?:(?:status|state|الحاله)\s*:?\s*)?(completed|delivered|finished|مكتمل|مكتمله|تم التسليم|تمت الزياره|منتهي|منتهيه)$")
CANCELLED = re.compile(r"\b(cancell?ed|called off)\b|ملغي|ملغاه|ملغى|تم (?:ال)?(?:الغاء|الإلغاء)")
CANCEL = re.compile(r"^(?:yes,? )?(?:cancel|call off)\b.{2,}|^(?:نعم[،,]? )?(?:الغاء|الغ) .{2,}")  # of folded text; "Cancel" alone closes a dialog


STEPS = re.compile(r"(?:order )?(?:received|placed|confirmed|accepted|approved|submitted|paid|processing|preparing|in preparation|packed|ready|shipped|sent|on the way|out for delivery|delivered|completed|collected|closed)"
                   r"|(?:تم )?(?:ال)?(?:استلام|استلمنا|مستلم|تاكيد|موكد|دفع|تجهيز|قيد التجهيز|جاهز|شحن|في الطريق|توصيل|التسليم|مكتمل|مكتمله|مغلق)(?: الطلب)?")


def finished(obs: dict) -> str | None:
    """The state "completed". Not when it stands in a row of steps: there it is what comes last, not what is."""
    lines = [fold(x) for x in obs.get("lines", [])]
    roads = [{fold(i) for i in c["items"]} for c in obs.get("collections", []) if c["kind"] == "list" and c["count"] >= 3]
    for i, x in enumerate(lines):
        if FINISHED.match(x):
            if any(x in road and all(len(y) <= 40 and not re.search(r"\d", y) for y in road) for road in roads):  # whatever words the site has for its steps
                continue
            near = {re.sub(r"^\d+[.)]?\s*", "", y) for y in lines[max(0, i - 6):i + 4]} - {x}
            if sum(bool(STEPS.fullmatch(y)) for y in near) < 2:
                return x
    return None


def check_finished(controls: list[str], before: dict, after: dict) -> list[dict]:
    """Something already completed cannot be cancelled any more."""
    was, control = finished(before), next((c for c in controls if CANCEL.match(fold(c))), "")
    old = {fold(x) for x in before.get("lines", [])}
    if not was or not control or finished(after):
        return []
    said = next((x for x in after.get("lines", []) if CANCELLED.search(fold(x)) and fold(x) not in old), None)
    return [suspect("agent_finished_changed", "medium", {"control": control, "before": was, "after": said[:80]}, f"What is '{was}' stays '{was}'.",
                    f"After '{control}' it says '{said[:80]}'.", "")] if said else []


ROOM = re.compile(r"\b\d+\s*(places?|seats?|spots?|left|remaining|available)\b|(متبقي|مقاعد|اماكن)", re.I)


def prices(text: str) -> set[Decimal]:
    cur, num = r"(?:[$€£]|egp|usd|eur|sar|aed|جنيه|ريال|ج\.م|ر\.س)", r"\d[\d,٬]*(?:[.٫]\d+)?"
    return {parse_money(a or b) for a, b in re.findall(rf"{cur}\s*({num})|({num})\s*{cur}(?!\s*\d)", fold(text))}  # "4.8 €120": the sign belongs to what follows


SURCHARGE = re.compile(r"\+\s*(?:(?:[$€£]|egp|usd|eur|sar|aed|جنيه|ريال)\s*\d|\d[\d,٬]*(?:[.٫]\d+)?\s*(?:[$€£]|egp|usd|eur|sar|aed|جنيه|درهم|ريال))")


WHAT_DAY = [re.compile(x) for x in (r"\b(?:due|back|return(?:ed)?|until|expires?|ends?)\b|تنتهي|الاعاده|حتي", r"\b(?:updated|modified|changed|edited)\b|تحديث|تعديل",
                                    r"\b(?:joined|member since|registered)\b|انضم", r"\b(?:posted|published|added|created)\b|نشر|اضيف")]


def says_same_day(row: str, text: str) -> bool:
    """A word that explains the date stands in the list and on the page."""
    near = lambda t: {w for line in t.splitlines() if dates(line) for w in re.findall(r"[^\W\d_]{4,}", re.sub(_NAMES, " ", fold(line)))}  # noqa: E731
    return bool(near(row) & near(text))


def check_detail(row: str, title: str, detail: dict) -> list[dict]:
    """An entry in a list and the page it opens must show the same dates and amounts."""
    if any(fold(row) == fold(i) for c in detail.get("collections", []) for i in c["items"]):
        return []  # still the list, or a page that repeats it: not what the entry's own page says
    if not re.search(r"[^\W\d_]", title) and prices(title):  # a tile such as "£6,362.20": a figure, not an entry
        return []
    text = "\n".join(detail.get("lines") or [detail.get("text", "")])  # line by line: which words explain a date
    choices = SURCHARGE.search(fold(text))  # "Garlic sauce +AED 4.00": the price of a line depends on what was chosen for it
    for what, read, show in (("date", dates, lambda v: "-".join(f"{x:02d}" for x in v)), ("amount", prices, str)):
        a, b = read(row), read(text)
        if what == "amount" and choices:
            continue
        if what == "amount":  # the amounts of a list on that page are those of other things
            inner = {p for c in detail.get("collections", []) if c["count"] >= 2 for i in c["items"] for p in prices(i)}
            b = b if a & b else b - inner
        if what == "date" and (word := next((w for w in WHAT_DAY if w.search(fold(text)) and not w.search(fold(row))), None)) and not says_same_day(row, text):
            b = {d for line in text.splitlines() if not word.search(fold(line)) for d in read(line)}  # "On loan, due 14 January" is not the day of the reservation
        if a and b and not a & b:
            in_list, in_page = show(sorted(a)[0]), ", ".join(show(v) for v in sorted(b)[:3])
            return [suspect("agent_detail_differs", "medium", {"entry": title, "list": in_list, "page": in_page},
                            f"The page of '{title}' should show the same {what} as the list: {in_list}.", f"It shows {in_page}.", title)]
    return []


# ---------- promises ----------
PROMISE = re.compile(r"(?:free (?:\w+ )?(?:delivery|shipping)[^.!\n]{0,40}?(?:over|above|from|of)|(?:delivery|shipping) is free[^.!\n]{0,30}?(?:over|above|from|of)|"
                     r"(?:التوصيل|الشحن|توصيل|شحن) (?:ال)?مجان\w*[^.\n]{0,40}?(?:فوق|من|عن))\s*(?:[$€£]|egp|usd|جنيه)?\s*(\d[\d,]*(?:\.\d+)?)", re.I)


def promises(obs: dict) -> list[tuple[Decimal, str]]:
    return [(parse_money(m.group(1)), line) for line in obs.get("lines", []) if (m := PROMISE.search(line.translate(ARABIC_DIGITS)))]


def just_above(least: Decimal, offers: list[tuple[str, Decimal]]) -> tuple[str, int] | None:
    """(which, how many) for a purchase a little above a limit: a wrong limit shows itself only close to the right one."""
    best = min(((p * n, n, which) for which, p in offers for n in range(1, 6) if least < p * n <= least * Decimal("1.5")), default=None)
    return (best[2], best[1]) if best else None


def check_promise(obs: dict, known: list[tuple[Decimal, str]]) -> list[dict]:
    """The site says from which amount delivery is free. Does it keep that where it charges?"""
    rows = amounts(obs)
    sub = [r for r in rows if SUB.search(r[0])]
    ship = [r for r in rows if re.search(r"shipping|delivery|الشحن|التوصيل", r[0], re.I) and not TOTAL.search(r[0]) and r[1] > 0]
    fast = re.compile(r"express|next.day|same.day|priority|fast|courier|سريع|مستعجل|نفس اليوم", re.I)
    known = [k for k in known if not ship or bool(fast.search(ship[0][0])) == bool(fast.search(k[1]))]  # free standard delivery says nothing about express
    if len(sub) != 1 or len(ship) != 1:
        return []
    for least, words in known:
        if least and sub[0][1] > least:
            return [suspect("agent_promise_broken", "high", {"promise": words[:120], "subtotal": str(sub[0][1]), "charged": str(ship[0][1])},
                            f"The site says: {words[:120]}", f"With {sub[0][1]} it charges {ship[0][1]} for delivery.", ship[0][2])]
    return []


def codes(obs: dict) -> list[tuple[str, int, str]]:
    """Discount codes the page advertises for the whole order: (code, percent, the words)."""
    out = []
    for line in obs.get("lines", []):
        code, pct = re.search(r"\b(?:code|coupon|promo|كود|كوبون)\s*:?\s+[\"'“]?([A-Z][A-Z0-9-]{3,15})\b", line), re.search(r"(\d{1,2})\s?[%٪]", line.translate(ARABIC_DIGITS))
        if code and pct and not re.search(r"up to|max|first|select|except|حتى|أول|مختار|ما عدا", line, re.I):
            out.append((code.group(1), int(pct.group(1)), line))
    return out


def check_code(code: tuple[str, int, str], after: dict) -> list[dict]:
    """The advertised percentage must be what the total really gets."""
    name, pct, words = code
    rows = amounts(after)
    sub, off = [r for r in rows if SUB.search(r[0])], [r for r in rows if (OFF.search(r[0]) or name in r[0]) and not TOTAL.search(r[0]) and r[1] != 0]
    if len(sub) != 1 or len(off) != 1:
        return []
    want, got = sub[0][1] * pct / 100, abs(off[0][1])
    if abs(want - got) <= Decimal("0.02"):
        return []
    return [suspect("agent_code_wrong", "high", {"code": name, "percent": pct, "subtotal": str(sub[0][1]), "shown": str(got), "expected": f"{want:.2f}"},
                    f"{pct}% off {sub[0][1]} is {want:.2f}. The site says: {words[:100]}", f"The code takes off {got}.", off[0][2])]


def check_choices(chosen: list[tuple[str, str, list[str]]], after: dict) -> list[dict]:
    """`chosen`: (group, chosen text, the other options). A page that repeats the choice must repeat the right one."""
    lines = [fold(x) for x in after.get("lines", [])]
    if any(re.search(r"\b(correct|incorrect|wrong|right) answer|answer (is|was)|\bscore\b|اجابه|النتيجه", x) for x in lines):
        return []  # a marked quiz names the right answers, not the chosen ones
    has = lambda o: any(re.search(rf"(?<!\w){re.escape(fold(o))}(?!\w)", x) for x in lines)  # noqa: E731
    controls = {fold(e["name"]) for e in after.get("elements", [])} | {fold(o["text"]) for e in after.get("elements", []) for o in e.get("options") or []}
    for group, want, others in chosen:
        if fold(want) in controls or any(fold(o) in controls for o in others) or has(want):
            continue  # still a form with every option, or the right one is shown
        bare = re.fullmatch(r"\d{1,3}", fold(want))  # "2" of "Number of people": any 1 on the next page, a house number too, says nothing
        if wrong := None if bare else next((o for o in others if has(o)), None):
            quote = next(x for x, f in zip(after["lines"], lines) if re.search(rf"(?<!\w){re.escape(fold(wrong))}(?!\w)", f))
            return [suspect("agent_choice_lost", "high", {"group": group, "chosen": want, "shown": wrong}, f"The choice '{want}' should be kept.",
                            f"The next page shows '{wrong}' instead: {quote[:120]}", quote[:120])]
    return []


def claimed_total(obs: dict) -> int | None:
    entries = [fold(i.replace(" | ", " ")) for c in obs.get("collections", []) for i in c["items"]]
    for line in obs.get("lines", []):
        if any(fold(line) in i for i in entries):  # "Screws, box of 200" is the name of a thing
            continue
        # "1–8 of 23", in this order: "Monday to Saturday from 8:00 to 18:00" is no count.
        m = re.search(r"(?<![\d:.,])(\d{1,6})\s*(?:-|–|to|الي|إلى)\s*(\d{1,6})\s+(?:of|from|out of|من(?: أصل)?)\s+(\d{1,3}(?:,\d{3})+|\d{1,6})\b(?!\s*%|[:.,]\d)", line.translate(ARABIC_DIGITS))
        if m and int(m[1]) <= int(m[2]) <= (n := int(m[3].replace(",", ""))):
            return n
    return None


def stated_total(pages: list[dict], counted: int) -> int | None:
    """"22 threads" above a list, the same on each of its pages, and more than one page holds."""
    size = (main_list(pages[0]) or {}).get("count", 0)
    same = set.intersection(*({x for x in o.get("lines", [])} for o in pages))
    inside = {fold(i) for o in pages for c in o.get("collections", []) for i in c["items"]}
    found = {int(m[1]) for x in same if (m := re.fullmatch(r"(\d{1,5}) [^\W\d_]{3,20}(?: found| in total| in all)?", fold(x.translate(ARABIC_DIGITS))))
             and not any(fold(x) in i for i in inside)}
    return next(iter(found)) if len(found) == 1 and all(n > size and abs(n - counted) < size for n in found) else None


def check_pages(pages: list[dict], complete: bool) -> list[dict]:
    """`pages`: observations of page 1, 2, 3… of one list; `complete`: the last page was reached."""
    seen: dict[str, int] = {}
    twins = 0  # two entries of one page that read alike are still two
    out = []
    for n, obs in enumerate(pages, 1):
        for item in (main_list(obs) or {}).get("items", []):
            k = fold(item)
            twins += seen.get(k) == n
            if k in seen and seen[k] != n and not out:
                out.append(suspect("agent_pages_repeat", "medium", {"entry": item[:90], "a": seen[k], "b": n},
                                   "Every entry should appear on one page only.", f"The same entry is on page {seen[k]} and page {n}.", item[:120]))
            seen.setdefault(k, n)
    total = (claimed_total(pages[0]) or stated_total(pages, len(seen))) if pages else None
    if complete and total and len(pages) > 1 and len(seen) + twins != total:
        out.append(suspect("agent_total_mismatch", "medium", {"claimed": total, "counted": len(seen)},
                           f"The page says there are {total} entries.", f"All pages together show {len(seen)} different entries."))
    return out


# ---------- money and percentages ----------
def amounts(obs: dict) -> list[tuple[str, Decimal, str]]:
    """(label, amount, line) for lines such as "Shipping  $5.00" or a label followed by a line with only the amount."""
    out, prev = [], ""
    for raw in obs.get("lines", []):
        line = raw.translate(ARABIC_DIGITS)
        nums = [m for m in AMOUNT.finditer(line) if re.search(r"\d", m.group())]
        money = [m for m in nums if re.search(r"[.٫]\d\d|[$€£]|[A-Za-zء-ي]{2,}", m.group())]
        if money:
            m = money[-1]
            label = line[:m.start()].strip(" :|\t") or (prev if len(line) == len(m.group().strip()) or not line[:m.start()].strip() else "")
            v = parse_money(m.group())
            # A long label or more words after the amount: a sentence ("free on orders of $100 or more"), not a row of a bill.
            if label and v is not None and len(label) <= 45 and len(line[m.end():].split()) <= 1:
                neg = bool(re.match(r"\s*[-−–]", m.group())) or bool(re.search(r"[-−–]\s*$", line[:m.start()]))
                out.append((label, -abs(v) if neg else v, raw))
        prev = line
    return out


def check_money(obs: dict, right: list | None = None) -> list[dict]:
    """Subtotal, discount, shipping, tax and total must add up. A bill that does is written to `right`."""
    rows = amounts(obs)
    sub = [r for r in rows if SUB.search(r[0])]
    tot = [r for r in rows if TOTAL.search(r[0]) and not SUB.search(r[0])]
    if len(sub) != 1 or len(tot) != 1:
        return []
    # What was paid already lowers only an amount that is still due.
    # "VAT, 20% of the amount after discount" is a tax, whatever else its name mentions.
    off = [r for r in rows if not TAX.match(r[0]) and (OFF.search(r[0]) or (DUE.search(tot[0][0]) and PAID.search(r[0]))) and not TOTAL.search(r[0])]
    # "VAT return, first quarter  1  $950  $950" is something that was sold, not a tax: a row with two amounts.
    single = lambda r: sum(bool(re.search(r"[.٫]\d\d|[$€£]", m.group())) for m in AMOUNT.finditer(r[2].translate(ARABIC_DIGITS))) < 2  # noqa: E731
    add = [r for r in rows if EXTRA.search(r[0]) and not TOTAL.search(r[0]) and r not in off and single(r)]
    s, t = sub[0][1], tot[0][1]
    out = []
    want = s - sum((abs(r[1]) for r in off), Decimal(0)) + sum((r[1] for r in add), Decimal(0))
    parts = [f"{r[0]} {r[1]}" for r in [*sub, *off, *add]]
    if abs(want - t) > TOL:
        incl = [r for r in add if re.search(r"incl|شامل", fold(r[0]))]
        if abs(want - sum((r[1] for r in incl), Decimal(0)) - t) > TOL:
            out.append(suspect("agent_sum_wrong", "high", {"rule": "total", "label": tot[0][0], "shown": str(t), "expected": str(want), "parts": "; ".join(parts)},
                               f"{' ; '.join(parts)} gives {want}.", f"The page shows {tot[0][0]} {t}.", tot[0][2]))
    elif right is not None:
        right.append(f"{' ; '.join(parts)} → {tot[0][0]} {t}")
    less = s - sum((abs(r[1]) for r in off), Decimal(0))
    taxes = [r for r in add if TAX.match(r[0]) and re.search(r"\d\s*%", r[0])]
    if off and len(taxes) == 1 and re.search(r"after (?:the )?(?:discount|coupon)|بعد الخصم", fold(taxes[0][0])):  # the page says itself of what
        r, pct = taxes[0], Decimal(re.search(r"(\d{1,2}(?:\.\d+)?)\s*%", taxes[0][0]).group(1))
        want = (less * pct / 100).quantize(Decimal("0.01"))
        if abs(want - r[1]) > Decimal("0.02"):
            out.append(suspect("agent_sum_wrong", "high", {"label": r[0], "shown": str(r[1]), "expected": str(want), "parts": f"({s} − {s - less}) × {pct}%"},
                               f"{pct}% of {less} is {want}.", f"The page shows {r[1]}.", r[2]))
    for r in off:
        pct = re.search(r"(\d{1,2}(?:\.\d+)?)\s*%", r[0])
        if pct and abs(abs(r[1]) - s * Decimal(pct.group(1)) / 100) > Decimal("0.02"):
            right = (s * Decimal(pct.group(1)) / 100).quantize(Decimal("0.01"))
            out.append(suspect("agent_sum_wrong", "high", {"label": r[0], "shown": str(abs(r[1])), "expected": str(right), "parts": f"{s} × {pct.group(1)}%"},
                               f"{pct.group(1)}% of {s} is {right}.", f"The page takes off {abs(r[1])}.", r[2]))
    return out


NOT_ADDED = re.compile(r"incl|of which|refund|return|optional|later|separate|monthly|per month|a month|شامل|منها|يسترد|اختياري|لاحقا|شهري")


def check_left_out(obs: dict) -> list[dict]:
    """A cost box without a subtotal: the total is the sum of all lines but one, and that one is a tax that the page adds on top.
    A tax that is part of the prices is also missing from such a sum, so it must be p% of a line, and not the p/(100+p) that is inside one."""
    def value(v: str) -> Decimal | None:  # one amount and at most the name of a currency: "2,450,000 riyals"
        m = re.fullmatch(r"[^\d\-−–]{0,8}(\d[\d,٬]*(?:[.٫]\d+)?)[^\d]{0,12}", v.strip().translate(ARABIC_DIGITS))
        return parse_money(m[1]) if m else None
    pairs = [(label, value(v)) for label, v in obs.get("pairs", [])]
    ends = [i for i, (label, n) in enumerate(pairs) if n is not None and re.match(r"(?:grand )?total\b|المجموع|الاجمالي", fold(label)) and not SUB.search(label)]
    if len(ends) != 1:
        return []
    rows, i = [], ends[0] - 1
    unit = lambda k: re.sub(r"[\d\s.,٫٬]", "", obs["pairs"][k][1].translate(ARABIC_DIGITS))  # noqa: E731
    while i >= 0 and pairs[i][1] is not None and pairs[i][1] > 0 and unit(i) == unit(ends[0]):  # "Bedrooms 3" above it is no cost
        rows.insert(0, pairs[i])
        i -= 1
    total = pairs[ends[0]][1]
    if len(rows) < 3 or any(OFF.search(label) or PAID.search(label) for label, _ in rows):
        return []
    want = sum(n for _, n in rows)
    for label, n in rows:
        pct = re.search(r"(\d{1,2}(?:\.\d+)?)\s*[%٪]", label.translate(ARABIC_DIGITS))
        if abs(want - n - total) > TOL or not TAX.match(label) or not pct or NOT_ADDED.search(fold(label)):
            continue
        base = [x for other, x in rows if other != label]
        p, tol = Decimal(pct[1]), Decimal("0.02") if any(x % 1 for _, x in rows) else Decimal("0.51")
        inside = any(abs(x * p / (100 + p) - n) <= tol for x in [*base, sum(base)])
        if not inside and any(abs(x * p / 100 - n) <= tol for x in [*base, sum(base)]):
            parts = " + ".join(f"{a} {b:,f}" for a, b in rows)
            return [suspect("agent_sum_wrong", "high", {"rule": "total", "label": pairs[ends[0]][0], "shown": f"{total:,f}", "expected": f"{want:,f}", "parts": parts},
                            f"{parts} gives {want:,f}.", f"The page shows {total:,f}: '{label}' is left out.", label)]
    return []


def check_lines(obs: dict, right: list | None = None) -> list[dict]:
    """A table with price, quantity and line total: each line is price times quantity, and the subtotal is their sum.
    What was calculated and is right is written to `right`."""
    for c in obs.get("collections", []):
        heads = [fold(h) for h in c.get("headers") or []]
        col = lambda rx: [i for i, h in enumerate(heads) if re.search(rx, h)]  # noqa: E731
        qty, line = col(r"quantity|qty|الكميه|الكمية"), col(r"total|amount|الاجمالي|الإجمالي|المجموع")
        price = [i for i in col(r"price|unit|سعر") if i not in line + qty]
        if c["kind"] != "table" or not (len(qty) == len(line) == len(price) == 1):
            continue
        sums, whole, each, good = Decimal(0), True, [], []
        for row in c["cells"]:
            if len(row) != len(heads):
                whole = whole and bool(SUB.search(row[0]) or TOTAL.search(row[0])) if row else whole
                continue
            q, p, t = (parse_money(row[i].translate(ARABIC_DIGITS)) for i in (qty[0], price[0], line[0]))
            if q is None or p is None or t is None:
                whole = False
                continue
            if q <= 0:  # typed into the field just now and not taken over
                whole = False
                continue
            sums += t
            each.append(str(t))
            if abs(q * p - t) > TOL:
                return [suspect("agent_sum_wrong", "high", {"rule": "line", "label": row[0], "shown": str(t), "expected": str(q * p), "parts": f"{p} × {q}"},
                                f"{q} × {p} is {q * p}.", f"The line of '{row[0]}' shows {t}.", row[line[0]])]
            good.append(f"{q} × {p} = {t}")
        sub = [r for r in amounts(obs) if SUB.search(r[0])] or [r for r in amounts(obs) if TOTAL.search(r[0])]
        if whole and sums and c["count"] < 60 and len(sub) == 1 and SUB.search(sub[0][0]):
            if abs(sub[0][1] - sums) <= TOL:
                good.append(f"{' + '.join(each)} = {sub[0][0]} {sub[0][1]}")
            else:
                return [suspect("agent_sum_wrong", "high", {"rule": "subtotal", "label": sub[0][0], "shown": str(sub[0][1]), "expected": str(sums), "parts": " + ".join(each[:6]) + (" + …" if len(each) > 6 else "")},
                                f"The lines add up to {sums}.", f"The page shows {sub[0][0]} {sub[0][1]}.", sub[0][2])]
        if right is not None:
            right += good
    return []


def check_foot(obs: dict) -> list[dict]:
    """The last line of a table names a total: it is the sum of the rows above it, when all of them are on the page."""
    for c in obs.get("collections", []):
        if c["kind"] != "table" or not c.get("foot") or c["count"] >= 60 or has_more_pages(obs):
            continue
        for foot in c["foot"] if len(c["foot"]) == 1 else []:  # several lines: subtotal, tax, total; see check_money
            words = " ".join(x["text"] for x in foot)
            named = re.search(r"\b(\d+) (?:[^\W\d_]+ )?[^\W\d_]{4,}s\b", fold(words))
            if named and int(named[1]) != c["count"]:  # it speaks of more than is listed here
                continue
            if not (TOTAL.search(words) or re.search(r"\b(sum|\d+ [^\W\d_]{4,}s)\b|المجموع|الاجمالي", fold(words))) or re.search(r"average|mean|paid|balance|متوسط", fold(words)):
                continue
            for x in foot:
                col = [r[x["col"]] for r in c["cells"] if len(r) > x["col"]]
                if not (AMOUNT.fullmatch(x["text"].translate(ARABIC_DIGITS)) and re.search(r"[.٫]\d\d|[$€£]", x["text"])) or len(col) != len(c["cells"]):
                    continue
                values = [parse_money(v.translate(ARABIC_DIGITS)) for v in col]
                shown = parse_money(x["text"].translate(ARABIC_DIGITS))
                if None in values or shown is None or any(re.search(r"[-−–(]", v) for v in col):
                    continue
                if abs(sum(values) - shown) > TOL:
                    name = c["headers"][x["col"]] if x["col"] < len(c["headers"]) else words[:60]
                    return [suspect("agent_sum_wrong", "high", {"rule": "column", "label": f"{words[:60]} ({name})", "shown": str(shown), "expected": str(sum(values)),
                                                               "parts": " + ".join(col[:6]) + (" + …" if len(col) > 6 else "")}, f"The {len(col)} rows add up to {sum(values)}.",
                                    f"The last line of the table shows {shown}.", x["text"])]
    return []


def check_wordless(obs: dict) -> list[dict]:
    """A column whose cells differ only in their colour."""
    name = next((h for c in obs.get("collections", []) for h in c.get("wordless") or []), None)
    return [suspect("agent_colour_only", "medium", {"column": name}, f"'{name}' is also written, or has a name for screen readers.", "Its cells hold only a colour.")] if name else []


def day_column(lst: dict, label: str) -> int | None:
    """The column of the list that a date field called `label` is about."""
    if lst["kind"] != "table":
        return None
    days = [i for i, h in enumerate(lst["headers"]) if sum(len(dates(r[i])) == 1 for r in lst["cells"] if len(r) > i) >= max(2, 0.8 * len(lst["cells"]))]
    named = [i for i in days if any(w[:5] in fold(label) for w in re.findall(r"[^\W\d_]{4,}", fold(lst["headers"][i])))]
    return named[0] if len(named) == 1 else days[0] if len(days) == 1 else None


def check_days(low: str | None, high: str | None, col: int, before: dict, after: dict) -> list[dict]:
    """Every entry from the first to the last day, both included, and nothing else. `low`, `high`: YYYY-MM-DD."""
    b, a = main_list(before), main_list(after)
    day = lambda r: "-".join(f"{n:02d}" for n in next(iter(dates(r[col])))) if len(r) > col and len(dates(r[col])) == 1 else None  # noqa: E731
    inside = lambda d: d is not None and (not low or d >= low) and (not high or d <= high)  # noqa: E731
    name = f"{low or '…'} – {high or '…'}"
    if a and a["kind"] == "table" and a["headers"] == b["headers"]:
        wrong = next((r for r in a["cells"] if day(r) and not inside(day(r))), None)
        if wrong:
            return [suspect("agent_filter_wrong", "high", {"filter": name, "wrong": " ".join(wrong)[:90], "count": 1}, f"Only entries from {low or 'any day'} to {high or 'any day'}.",
                            f"An entry of {day(wrong)} is listed.", " ".join(wrong)[:80])]
    text = fold(after.get("text", ""))
    lost = [t for t, r in zip(b["titles"], b["cells"]) if inside(day(r)) and fold(r[0]) not in text]
    if lost and not has_more_pages(after):
        return [suspect("agent_filter_drops", "high", {"filter": name, "missing": lost[0], "count": len(lost)}, f"'{lost[0]}' has a date from {low or 'any day'} to {high or 'any day'} and stays in the list.",
                        f"{len(lost)} matching entries disappeared.")]
    return []


def right_sums(obs: dict) -> str:
    """The calculation of a bill whose amounts are all right. Empty when there is none, or when one is wrong."""
    good: list[str] = []
    return "" if check_lines(obs, good) or check_money(obs, good) else "; ".join(good[:6])


def check_percent(obs: dict) -> list[dict]:
    """"3 of 8 lessons … 37%" in one entry or line must agree (any rounding is accepted)."""
    texts = [i for c in obs.get("collections", []) for i in c["items"]] + obs.get("lines", [])
    lines = obs.get("lines", [])
    texts += [f"{a} {b}" for a, b in zip(lines, lines[1:])]
    for raw in texts:
        t = raw.translate(ARABIC_DIGITS)
        part = re.findall(r"(?<![\d/.-])(\d{1,4})\s*(?:/|of|out of|من(?: أصل)?)\s*(\d{1,4})(?![\d/-])", t)
        pct = re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*[%٪]", t)
        if len(part) == 1 and len(pct) == 1 and int(part[0][1]) > 0 and int(part[0][0]) <= int(part[0][1]):
            real = 100 * int(part[0][0]) / int(part[0][1])
            if abs(real - float(pct[0])) > 1.01:
                return [suspect("agent_percent_wrong", "medium", {"part": part[0][0], "whole": part[0][1], "shown": pct[0], "expected": f"{real:.0f}"},
                                f"{part[0][0]} of {part[0][1]} is {real:.0f}%.", f"The page shows {pct[0]}%.", raw[:120])]
    return []


COUNTS = re.compile(r"\b(results?|items?|products?|courses?|users?|people|orders?|tasks?|projects?|members?|documents?|customers?|entries|records?|invoices?|articles?|posts?|number of|count)\b|عدد|نتيجة|نتائج", re.I)


def list_total(obs: dict) -> int | None:
    """How many entries the list has over all its pages, as far as this page can tell."""
    a = main_list(obs)
    if a is None or (n := claimed_total(obs)) is not None:
        return n if a else None
    return None if has_more_pages(obs) or a["count"] >= 60 else a["count"]


def check_count(before: dict, after: dict) -> list[dict]:
    """A line that counted the list before ("Courses: 9") and still says the same when the list has become shorter."""
    b, a = list_total(before), list_total(after)
    if not a or not b or a == b or claimed_total(after) is not None:
        return []
    names = {fold(e["name"]) for o in (before, after) for e in o["elements"]} | {fold(i) for o in (before, after) for c in o.get("collections", []) for i in c["items"]}
    same = {fold(x) for x in before.get("lines", [])}
    for line in after.get("lines", []):
        f = fold(line)
        if len(line) < 60 and f in same and f not in names and re.findall(r"\d+", f) == [str(b)] and COUNTS.search(f) \
                and not re.search(r"\b(all|total|every|over)\b|كل|جميع|اجمالي", f):
            return [suspect("agent_count_stale", "low", {"line": line, "count": a}, f"The number should become {a}, as {a} entries are listed.",
                            f"It still says '{line}'.", line)]
    return []


def tile_number(name: str, lines: list[str]) -> int | None:
    """The one count a link shows ("Pending orders 8"). It must stand on its own: the 15 of "iPhone 15" is part of a name."""
    t = re.sub(rf"\b(?:{_NAMES}|q[1-4])\W*20\d\d\b", "", fold(name))
    found = re.findall(r"(?<![\w.,/$€£%-])\d{1,6}(?![\w.,/%-]*[\d%])", t)
    if len(found) != 1 or "<" in name or re.search(r"\bof\b|\bpage\b|cart|bag|basket|سله|عربه|صفحه", t) or not re.search(r"[^\W\d_]{3}", t):
        return None
    whole, seen = fold(name), [fold(x) for x in lines]
    alone = any(x == found[0] and any(y and y in whole for y in [*seen[max(0, i - 1):i], *seen[i + 1:i + 2]]) for i, x in enumerate(seen))
    return int(found[0]) if alone or f"({found[0]})" in t else None


def check_tile(name: str, before: dict, after: dict) -> list[dict]:
    """A number on a link against the list that the link opens. Only for a filtered list: "Unread 3" may well open all messages."""
    n, total = tile_number(name, before.get("lines", [])), list_total(after)
    if n == 0 and re.search(r"\bno\b[^.]{0,40}\b(?:match|found|yet|here)|\b0 [^\W\d_]{3,}|nothing|لا (?:توجد|يوجد)|لم نجد|ليس هناك", fold(after.get("text", ""))):
        return []  # an empty list; what else is on the page is not it
    if n is None or total is None or n == total or not re.search(r"=[^&]", urlsplit(after["url"]).query):
        return []
    label = re.sub(r"\s+", " ", name)[:80]
    return [suspect("agent_tile_wrong", "medium", {"label": label, "claimed": n, "count": total}, f"'{label}' should open a list with {n} entries.",
                    f"The list it opens has {total}.", "")]


def check_direction(obs: dict) -> list[dict]:
    """English laid out from right to left, or Arabic from left to right."""
    t = obs.get("text", "")
    arabic, latin = len(re.findall(r"[\u0621-\u064A]", t)), len(re.findall(r"[A-Za-z]", t))
    want = "ltr" if latin > 200 and arabic < 0.1 * latin else "rtl" if arabic > 200 and latin < 0.1 * arabic else None
    if not want or not obs.get("flow") or obs["flow"] == want:
        return []
    lang = "English" if want == "ltr" else "Arabic"
    return [suspect("agent_direction", "medium", {"lang": lang, "shown": obs["flow"], "want": want, "rule": want},
                    f"{lang} text is laid out {'left to right' if want == 'ltr' else 'right to left'} ({want}).", f"The page is laid out as {obs['flow']}.")]


def check_table_file(text: str, complete: bool) -> tuple[int, int, int] | None:
    """(line, columns in the first row, columns there) of the first row of a CSV file that does not fit its header."""
    rows = text.lstrip("\ufeff").splitlines()
    if len(rows) < 3:
        return None
    sep = max(",;\t", key=rows[0].count)
    table = [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=sep)]
    table = [(i, r) for i, r in enumerate(table if complete else table[:-1], 1) if r]
    want = len(table[0][1])
    odd = [(i, len(r)) for i, r in table[1:] if len(r) != want]
    # Many files end with a line of totals or begin with a title: only a clear majority says what a row looks like.
    return (odd[0][0], want, odd[0][1]) if want > 1 and odd and odd != [(table[-1][0], len(table[-1][1]))] and len(odd) < 0.5 * len(table) else None


COUNT = re.compile(r"(?<![\d.,/%-])(\d{1,5})\s+(results?|items?|products?|courses?|users?|orders?|tasks?|projects?|members?|documents?|"
                   r"lessons?|customers?|entries|records?|invoices?|requests?|نتائج|نتيجة|منتجات|منتج|دورات|دورة|درس|دروس|مستخدم|طلبات|مهام|عنصر|عناصر)\b", re.I)


def count_facts(obs: dict) -> list[str]:
    """What the page says about its list against what is there. Only a hint: the number may be about something else."""
    a = main_list(obs)
    if not a or has_more_pages(obs):
        return []
    items = {fold(i) for c in obs.get("collections", []) for i in c["items"]}
    out = []
    for line in obs.get("lines", []):
        if len(line) < 80 and fold(line) not in items and (m := COUNT.search(line.translate(ARABIC_DIGITS))) and int(m.group(1)) != a["count"]:
            out.append(f"The page says '{line}', but its main list has {a['count']} entries.")
    return out[:2]


# ---------- controls and forms ----------
QUIET = re.compile(r"\b(?:pause|stop)\b|ايقاف|إيقاف|copy|share|print|download|export|play|mute|نسخ|مشاركة|طباعة|تحميل|تصدير", re.I)


def check_dead(el: dict, before: dict, after: dict, act: dict) -> list[dict]:
    if el["role"] not in ("button", "clickable", "link", "tab", "menuitem") or not act.get("ok") or QUIET.search(el["name"]) or el.get("current") \
            or el.get("disabled") or not el["name"]:
        return []
    if after["state"] != before["state"] or act.get("requests") or act.get("dialogs") or after.get("invalid") \
            or abs(after["scroll"]["y"] - before["scroll"]["y"]) > 20 or after["signals"].get("page_errors"):
        return []
    if el["role"] == "link" and (el.get("href") or "").split("#")[0] == before["url"].split("#")[0] and not (el.get("href") or "").endswith("#"):
        return []  # a link to the page that is already open
    return [suspect("agent_dead_control", "medium", {"control": el["name"][:80]}, f"'{el['name'][:80]}' should do something.",
                    "Nothing changed on the page, no request was sent and no message appeared.", el["name"][:80])]


DONE = re.compile(r"\b(saved|sent|updated|created|added|moved|deleted|removed|archived|done|success(ful(ly)?)?|thank you)\b|^تم |تم (حفظ|إرسال|الحفظ|الإرسال|تحديث|إضافة|نقل)|بنجاح", re.I)


def _claims(before: dict, after: dict) -> str:
    """The message with which the page just said that something worked."""
    old = {fold(x) for x in before.get("lines", [])}
    new = [x for x in [*after.get("messages", []), *after.get("lines", [])] if fold(x) not in old]
    if any(BAD.search(x) for x in new):
        return ""
    return next((x for x in new if len(x) < 140 and DONE.search(x)), "")


def confirmed(before: dict, after: dict) -> str:
    """Words that are new on the page and say that it was taken: "Your tour was booked"."""
    new = [x for x in [*after.get("messages", []), *added_lines(before, after)] if len(x) < 200]
    return _claims(before, after) or ("" if any(BAD.search(x) for x in new) else next((x for x in new if CONFIRMS.search(fold(x))), ""))


def check_told(before: dict, after: dict, act: dict) -> list[dict]:
    """The server refused or failed, and the page says that it worked."""
    failed = next((r for r in act.get("requests", []) if r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 0) >= 400), None)
    if not failed or any(r["method"] == failed["method"] and 200 <= (r["status"] or 0) < 400 for r in act["requests"]):
        return []
    said = _claims(before, after)
    return [suspect("agent_false_success", "high", {"message": said[:120], "status": failed["status"]}, "The page says that it did not work, and why.",
                    f"The server answered HTTP {failed['status']}, and the page says '{said[:120]}'.", said[:120])] if said else []


def order_of(obs: dict) -> list[str]:
    """The entries on the page, in the order in which a person sees them."""
    return [fold(e["name"]) for e in obs.get("elements", []) if e["role"] == "link" and not e["nav"]] or [fold(t) for c in obs.get("collections", []) for t in c["titles"]]


def check_undone(control: str, before: dict, after: dict, later: dict) -> list[dict]:
    """The page moved or added something and said so; after a reload everything is where it was."""
    said, was, now = _claims(before, after), order_of(before), order_of(after)
    if not said or was == now or order_of(later) != was:
        return []
    return [suspect("agent_undone", "high", {"control": control[:80], "message": said[:120]}, "The change is still there after reloading the page.",
                    f"The page said '{said[:120]}', but after reloading everything is as it was before.", said[:120])]


def check_menu(el: dict, before: dict, after: dict, act: dict) -> list[dict]:
    """An entry of an open menu that closes the menu and does nothing else."""
    if el["role"] != "menuitem" or not act.get("ok") or QUIET.search(el["name"]) or act.get("requests") or act.get("dialogs") or after["url"] != before["url"] \
            or after["signals"].get("page_errors") or added_lines(before, after) or order_of(after) != order_of(before):
        return []
    state = lambda o: {(e["selector"], str(e["value"]), str(e["checked"]), str(e["current"])) for e in o["elements"] if e["role"] != "menuitem"}  # noqa: E731
    if not state(after) >= state(before) or len(state(after)) != len(state(before)) or any(e["selector"] == el["selector"] for e in after["elements"]):
        return []
    return [suspect("agent_dead_control", "medium", {"control": el["name"][:80]}, f"'{el['name'][:80]}' should do something.",
                    "The menu closed. Nothing changed on the page, no request was sent and no message appeared.", "")]


def check_badge(obs: dict) -> list[dict]:
    """"To do 4" above three cards: a heading, a number of its own, then the entries it counts."""
    if next_control(obs):
        return []
    lines = [fold(x.translate(ARABIC_DIGITS)) for x in obs.get("lines", [])]
    found = []
    for c in obs.get("collections", []):
        first = fold(c["titles"][0]) if c["titles"] else ""
        if c["kind"] != "list" or first not in lines or lines.count(first) != 1:
            continue
        i = lines.index(first)
        if i >= 2 and re.fullmatch(r"\d{1,4}", lines[i - 1]) and not re.search(r"\d", lines[i - 2]) and len(lines[i - 2]) < 40:
            found.append((lines[i - 2], int(lines[i - 1]), c["count"], obs["lines"][i - 2]))
    # One group whose number fits shows that these numbers do count the entries.
    if not any(n == count for _, n, count, _ in found):
        return []
    return [suspect("agent_badge_wrong", "medium", {"label": label, "shown": n, "count": count}, f"'{label}' has {count} entries.", f"The number beside it is {n}.", label)
            for _, n, count, label in found if n != count][:1]


GARBLED = re.compile(r"(?:[ØÙ][\u0080-\u00bf\u0152-\u0192\u02c6\u02dc\u2013-\u2122 ]\s?){3,}|Ã[\u0080-\u00bf]|�{2,}")


def check_garbled(obs: dict) -> list[dict]:
    """Arabic or accented text that was read with the wrong character set."""
    line = next((x for x in obs.get("lines", []) if GARBLED.search(x)), None)
    return [suspect("agent_garbled", "medium", {"text": line[:80]}, "Names are shown in their own letters.", f"The page shows '{line[:80]}'.", line[:80])] if line else []


def check_keyboard(obs: dict) -> list[dict]:
    """Something that looks and works like a button for the mouse only."""
    for e in obs.get("elements", []):
        if e["role"] == "clickable" and e["tag"] in ("div", "span", "p", "i") and e.get("focusable") is False and (2 <= len(e["name"]) <= 40 or re.fullmatch(r"[^\w\s]", e["name"])) and not e["nav"]:
            return [suspect("agent_no_keyboard", "medium", {"control": e["name"]}, "Every button can be reached with the Tab key.",
                            f"'{e['name']}' is a plain <{e['tag']}>: it takes no focus and is not announced as a button.", e["name"])]
    return []


_DONE_WORDS = re.compile(r"\b(saved|sent|updated|created|booked|confirmed|received|thank)\b|تم |شكرا")
BAD = re.compile(r"error|\bnot (sent|saved|added|created|moved)|could ?n[o']t|invalid|required|must|please|cannot|can't|failed|not (?:an? )?valid|(?:is|are|was|were) not (?:correct|right|known|allowed|possible|available|accepted)|too (short|long)|already|incorrect|wrong|"
                 r"خطأ|غير صالح|غير صحيح|مطلوب|يجب|يرجى|فشل|الرجاء|لا يمكن", re.I)
# "Enter a price of at least 1,000 riyals": a refusal when it is new on the same page, and nothing was confirmed there.
ENTER = re.compile(r"^\W*(?:enter|type|write|choose|select|pick|give|add|use)\b.{3,}|\b(?:at least|at most|no more than|no less than|or more|only between)\b|^\W*(?:اكتب|ادخل|اختر|حدد|استخدم|اضف)\s.{3,}|علي (?:الاقل|الاكثر)|لا (?:يقل|يزيد) عن")
ASKS = re.compile(r"\b(?:please|required|must|cannot|can't)\b|مطلوب|يجب|يرجى|الرجاء|لا يمكن", re.I)  # also how a page explains its next form


CONFIRMS = re.compile(r"\b(?:was|were|is|are|has been|have been) (?:now )?(?:saved|sent|added|created|published|updated|changed|booked|received|confirmed)\b|\bthank you\b|^تم |بنجاح")


def next_step(before: dict, after: dict, fields: list[str] | None) -> bool:
    """Another page with a form of its own, that asks for other things than the form that was sent, and not for a password."""
    if fields is None or urlsplit(after["url"]).path == urlsplit(before["url"]).path:
        return False
    new = [e for e in after.get("elements", []) if e["role"] in ("field", "select", "radio") and not e.get("nav")]
    return bool(new) and not any(e["type"] == "password" for e in new) and not {e["name"] for e in new} & set(fields)


def refused(before: dict, after: dict, act: dict, fields: list[str] | None = None) -> bool:
    """The site turned the input down: the browser or the page said so, or the server answered 4xx.
    `fields`: names in the form that was sent. An empty newsletter field in the footer is not about this form."""
    here = urlsplit(after["url"]).path == urlsplit(before["url"]).path  # an empty field on the next page is no refusal
    # The browser holds a form back before anything is sent. After that, an empty required field is only the same form, ready for the next one.
    sent = any(r["method"] not in ("GET", "HEAD", "OPTIONS") or r.get("type") == "document" for r in act.get("requests", []))
    if (here and not sent and any(fields is None or i["name"] in fields for i in after.get("invalid") or [])) or any((r["status"] or 0) in range(400, 500) for r in act.get("requests", [])):
        return True
    old = {fold(x) for x in before.get("lines", [])}
    says = [x for x in after.get("lines", []) if fold(x) not in old]
    news = [x for x in after.get("messages", []) if fold(x) not in old]
    if any(CONFIRMS.search(fold(x)) for x in news) and not any(BAD.search(x) for x in news) and urlsplit(after["url"]).path != urlsplit(before["url"]).path:
        return False  # "The vacancy was published." The rest of that page is about the vacancy
    if next_step(before, after, fields):  # "We send the tickets to this address, so please check it" is no refusal
        says = [ASKS.sub("", x) for x in says]
    controls = {fold(e["name"]) for e in after.get("elements", [])}
    if here and not any(CONFIRMS.search(fold(x)) for x in [*news, *says]) and any(ENTER.search(fold(x)) for x in [*news, *says] if fold(x) not in controls):
        return True
    return any(BAD.search(x) for x in [*news, *says])


def _same_value(a: str, b: str) -> bool:
    """A number that the site writes in groups ("1234 5678 90") is the number that was typed."""
    bare = lambda x: re.sub(r"[\s\-]", "", fold(x))  # noqa: E731
    return fold(a) == fold(b) or bool(re.search(r"\d{5}", bare(a))) and bare(a) == bare(b)


def check_saved(typed: list[tuple[str, str, str]], later: dict, message: str) -> list[dict]:
    """`typed`: (selector, label, value). The same form after a reload must still hold what was saved."""
    now = {e["selector"]: e for e in later.get("elements", [])}
    lost = [(label, v, now[s].get("value") or "") for s, label, v in typed
            if s in now and now[s].get("value") is not None and not _same_value(now[s]["value"], v)]
    if not lost:
        return []
    label, v, got = lost[0]
    return [suspect("agent_not_saved", "high", {"field": label, "entered": v, "found": got or "—", "message": message},
                    f"'{label}' should still be '{v}' after reloading the page.", f"It is '{got}'.", message)]


def half_saved(picks: list[tuple[str, str, str]], later: dict, message: str) -> list[dict]:
    """A form of lists only may be for changing or for adding, and one for adding starts afresh each time.
    When one list kept the choice, the form is for changing, and a list beside it that did not has lost it."""
    lost = [p for p in picks if check_saved([p], later, message)]
    return check_saved(lost, later, message) if 0 < len(lost) < len(picks) else []


def added_lines(before: dict, after: dict, limit: int = 14) -> list[str]:
    old = {fold(x) for x in before.get("lines", [])}
    return [x for x in after.get("lines", []) if fold(x) not in old][:limit]


def echoes(line: str, value: str) -> bool:
    """The line only shows what was entered, as a row of a list does. "The meals of this day are in C-2046" is not the echo of 'Meal'."""
    v, x = fold(value), fold(line)
    return bool(v) and bool(m := re.search(rf"(?<!\w){re.escape(v)}(?!\w)", x)) and len((x[:m.start()] + x[m.end():]).split()) < 6


def same_entry(a: str, b: str) -> bool:
    """One entry before and after it changed: both begin with the same number, "C-2048 Visit €29.26 Sent" and "C-2048 Visit €25.00 Approved"."""
    number = lambda x: next((w for w in re.findall(r"[\w#/-]+", fold(x))[:2] if re.search(r"[^\W\d].*\d\d|^(?!(?:19|20)\d\d$)\d{4,}$", w)), "")  # noqa: E731
    return bool(n := number(a)) and n == number(b)


def quoted(quote: str, *observations: dict) -> bool:
    """The model must quote the page. A quote that is not there means the problem was imagined."""
    q = fold(quote).strip(" .\"'«»“”")
    return len(q) >= 2 and any(q in fold(o.get("text", "")) or any(q in fold(e["name"]) for e in o.get("elements", [])) for o in observations)
