"""What a form wants, read from its own words. A person who is told "Enter an amount, for example 48.20" does so and
sends the form again; a scan that does not has never used the site. Nothing here knows a particular site.

The values that a form took are kept (see memory.py), so the next scan fills it in right at once and asks no model.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from ..checks import parse_money
from .oracles import added_lines, fold

MONEY = re.compile(r"[$€£]|\b(amounts?|price|cost|fee|budget|salary|wage|deposit|payment|spent|total|rent|tip)\b|\b(usd|eur|gbp|egp|sar|aed)\b|مبلغ|سعر|تكلفه|قيمه|ميزانيه|راتب|رسوم|جنيه|ريال")
EXAMPLE = re.compile(r"(?:for example|for instance|e\.\s?g\.|such as|مثال|مثلا|علي سبيل المثال)\s*[:,،]?\s*(?:[\"“'«]([^\"”'»]{1,80})[\"”'»]|([^\s\"“”'«»،؛;()]+))", re.I)
DAY_FORMAT = re.compile(r"\b(dd|mm|yyyy)([/.-])(dd|mm)\2(yyyy|dd)\b", re.I)
NOT_FUTURE = re.compile(r"(?:not|n't|never) be (?:in the future|after today|later than today)|(?:must|should|has to) be (?:in the past|before today|today or earlier)|future dates? (?:is|are) not|في المستقبل")
NOT_PAST = re.compile(r"(?:not|n't|never) be (?:in the past|before today|earlier than today)|(?:must|should|has to) be (?:in the future|after today|today or later)|past dates? (?:is|are) not|already (?:passed|over)|في الماضي")
MORE_LETTERS = re.compile(r"(?:at least|minimum(?: of)?|no (?:less|fewer) than|علي الاقل)\s*(\d{1,3}) (?:characters|letters|حرف|احرف|حروف)|(\d{1,3}) (?:characters|letters) or more|(\d{1,3}) (?:حرف|احرف|حروف) علي الاقل"
                          r"|(?:between )?\b(\d{1,3}) ?(?:to|and|-|–) ?\d[\d,]* (?:characters|letters)|(?:من|بين) (\d{1,3}) (?:الي|و) ?\d[\d,]* (?:حرف|احرف|حروف)")
FEWER_LETTERS = re.compile(r"(?:at most|maximum(?: of)?|no more than|up to|بحد اقصي|لا يزيد عن)\s*(\d{1,3}) (?:characters|letters|حرف|احرف|حروف)|(\d{1,3}) (?:characters|letters) or (?:less|fewer)")
DIGITS = re.compile(r"\b(\d{1,2})[- ](?:digits?|ارقام|رقما?)\b")
RANGE = re.compile(r"(?:between|from|بين|من)\s*[$€£]?(\d[\d,.]*)\s*(?:and|to|-|–|و|الي)\s*[$€£]?(\d[\d,]*(?:\.\d+)?)")
AT_LEAST = re.compile(r"(?:at least|minimum(?: is| of)?|no less than|or more than|علي الاقل|الحد الادني)\s*[$€£]?(\d[\d,]*(?:\.\d+)?)")
AT_MOST = re.compile(r"(?:at most|maximum(?: is| of)?|no more than|not (?:be )?more than|up to|بحد اقصي|الحد الاقصي|لا يزيد عن)\s*[$€£]?(\d[\d,]*(?:\.\d+)?)")
WHOLE = re.compile(r"whole number|integer|without decimals|عدد صحيح|رقم صحيح")
NUMBER = re.compile(r"\bnumbers?\b|\bdigits?\b|\b(?:above|greater than|more than) (?:zero|0)\b|\bpositive\b|رقم|اكبر من صفر")
MEASURES = re.compile(r"\b(?:weight|length|width|height|depth|area|size|distance|amount|sum|price|value|hours|litres?|volume)\b|وزن|طول|عرض|ارتفاع|مساحه|مسافه|مبلغ|سعر|قيمه")
IN_UNITS = re.compile(r"(?:\bin |\()\s*(?:mm|cm|m|km|kg|g|lbs?|inch(?:es)?|feet|ft|met(?:er|re)s|kilos?|kilograms?|grams?|hours|minutes|days|litres?|%|m²|square met(?:er|re)s)\b\)?|(?:بال|ب|\()(?:سنتيمتر|سم|متر|كيلوغرام|كجم|كغ|كيلو|ساعات?|دقائق|ايام)")
ALREADY = re.compile(r"\b(?:already|taken|overlaps?|not available|fully booked)\b|بالفعل|مسبقا|محجوز|متداخل")
CODE = re.compile(r"post ?code|postal|\bzip\b|الرمز البريدي")
DULL = {"enter", "please", "valid", "field", "this", "that", "with", "your", "optional", "required", "number", "included"}
OWN = re.compile(r"@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|[\w-]+\.(?:test|example))$", re.I)


def label(f: dict) -> str:
    return fold(f"{f['name']} {f.get('field_name') or ''} {f.get('placeholder') or ''}".replace("_", " "))


def is_money(f: dict) -> bool:
    return f["role"] == "field" and f["type"] in ("text", "", "number") and bool(MONEY.search(label(f)))


def written(day: date, form: re.Match) -> str:
    parts = {"dd": f"{day.day:02d}", "mm": f"{day.month:02d}", "yyyy": str(day.year)}
    return form[2].join(parts[form[i].lower()] for i in (1, 3, 4))


def soon(days: int = 14) -> date:
    """A working day in most countries, some days from today."""
    day = date.today() + timedelta(days)
    return day + timedelta((2 - day.weekday()) % 7)


def first_value(f: dict) -> str | None:
    """What the field says about itself before anything is sent, or None when it says nothing special."""
    if f["role"] != "field" or f["type"] in ("password", "email", "tel", "url"):
        return None
    if f["type"] == "date":
        day = soon()
        return next((x for x in (f.get("max"), f.get("min")) if x and ((x == f.get("max") and str(day) > x) or (x == f.get("min") and str(day) < x))), str(day))
    text = f"{f['name']} {f.get('placeholder') or ''}"
    if m := DAY_FORMAT.search(text):
        return written(soon(), m)
    if m := EXAMPLE.search(text):
        return (m[1] or m[2]).strip().rstrip(".")
    if is_money(f) and f["type"] != "number":
        return "12.50"
    if f["type"] in ("text", ""):
        said, most = fold(f"{text} {f.get('hint') or ''}"), f.get("most") or 0
        if m := EXAMPLE.search(f.get("hint") or ""):
            return (m[1] or m[2]).strip().rstrip(".")
        if IN_UNITS.search(said) or (f.get("mode") in ("numeric", "decimal") and MEASURES.search(said)):
            return "20"
        if f.get("mode") == "numeric" and not is_phone(f):  # the page itself opens the number keys for it
            n = DIGITS.search(said)
            return "1234567890123456"[:int(n[1]) if n else most if CODE.search(said) and most else min(most, 2) if most else 2]
    return None


PHONE = re.compile(r"phone|mobile|telephone|هاتف|جوال|محمول|موبايل")
STARTS = re.compile(r"(?:starts?|starting|begins?|beginning) with (?:a |the )?\+?(\d{1,4})|(?:يبدا|تبدا) (?:ب|بال|بـ)?\s*(\d{1,4}|صفر)")


def is_phone(f: dict) -> bool:
    return f["role"] == "field" and (f["type"] == "tel" or (f["type"] in ("text", "") and bool(PHONE.search(label(f)))))


def nobodys_number(line: str) -> str | None:
    """A telephone number as the page describes it, "10 digits that start with 0", that belongs to nobody: 0555000000."""
    if not (m := DIGITS.search(line)) or not 6 <= (n := int(m[1])) <= 15:
        return None
    s = STARTS.search(line)
    first = (s[1] or s[2] or "").replace("صفر", "0") if s else ""
    if not s and (x := EXAMPLE.search(line)) and (like := re.search(r"\d[\d -]*\d", line[x.start():])) and len(like := re.sub(r"\D", "", like[0])) == n:  # "for example 0555 016 000"
        first = like[0]
    return (first + "555" + "0" * n)[:n] if n - len(first) >= 5 else None


def too_few_digits(f: dict) -> str | None:
    """The field asks for ten digits: the beginning of such a number, four digits long."""
    whole = nobodys_number(fold(f"{f.get('hint') or ''} {f.get('placeholder') or ''} {f['name']}"))
    return whole[:4] if whole and len(whole) >= 7 else None


def same_kind(number: str) -> str | None:
    """A number that is nobody's, as long as the one that is there and with the same beginning."""
    digits = re.sub(r"\D", "", number)
    new = (digits[0] + "555" + "0" * len(digits))[:len(digits)] if len(digits) >= 8 else ""
    return new if new and not number.strip().startswith("+") and new != digits else None


def messages(before: dict, after: dict) -> list[str]:
    """What the page says now and did not say before, line by line, and what the browser itself objects to."""
    said = [x for x in added_lines(before, after, 24) if len(x) > 5]
    return [*[f"{i['name']}: {i['message']}" for i in after.get("invalid") or [] if i.get("message")], *said]


def _about(f: dict, line: str) -> bool:
    known = {w[:5] for w in re.findall(r"[^\W\d_]{4,}", label(f)) if w not in DULL}
    if n := re.search(r"\b(?:line|row|item|سطر|بند) (\d+)\b", line):  # "Line 2 needs a price"
        if (m := re.search(r"\b(?:line|row|item|سطر|بند) (\d+)\b", fold(f["name"]))) and m[1] != n[1]:
            return False
    return any(w[:5] in known for w in re.findall(r"[^\W\d_]{4,}", line))


def _wanted(f: dict, now: str, raw: str) -> str | None:
    """The value for this field that satisfies one line of the page, or None when the line does not say."""
    line = fold(raw)
    day = f["type"] == "date" or bool(DAY_FORMAT.search(raw)) or bool(re.fullmatch(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}", now))
    form = DAY_FORMAT.search(raw) or DAY_FORMAT.search(f"{f['name']} {f.get('placeholder') or ''}")
    if day and (NOT_FUTURE.search(line) or NOT_PAST.search(line) or form):
        when = date.today() - timedelta(7) if NOT_FUTURE.search(line) else soon(30)
        return written(when, form) if form and f["type"] != "date" else str(when)
    if f["type"] == "date":
        return str(date.fromisoformat(now) + timedelta(7)) if ALREADY.search(line) and re.fullmatch(r"\d{4}-\d\d-\d\d", now) else None
    if m := EXAMPLE.search(raw) or EXAMPLE.search(line):
        return (m[1] or m[2]).strip().rstrip(".")
    if m := MORE_LETTERS.search(line):
        n = int(next(x for x in m.groups() if x))
        return (now + " " + "synthetic test text " * 20)[:max(n + 5, len(now))].strip().ljust(n, "x") if len(now) < n else None
    if m := FEWER_LETTERS.search(line):
        n = int(m[1] or m[2])
        return now[:n].strip() if len(now) > n else None
    if m := DIGITS.search(line):
        return ("1234567890" * 3)[:int(m[1])]
    if m := RANGE.search(line):
        lo, hi = parse_money(m[1]), parse_money(m[2])
        if lo is not None and hi is not None and lo <= hi:
            return f"{min(hi, max(lo, type(lo)(1))):f}"
    v = parse_money(now) if re.fullmatch(r"[\d.,]+", now) else None
    if m := AT_LEAST.search(line):
        return m[1].replace(",", "") if v is None or v < parse_money(m[1]) else None
    if m := AT_MOST.search(line):
        return m[1].replace(",", "") if v is None or v > parse_money(m[1]) else None
    if WHOLE.search(line) and not is_money(f):
        return "1"
    if NUMBER.search(line) and v is None and not re.search(r"phone|mobile|هاتف|جوال", label(f)):
        return "12.50" if is_money(f) else "2"
    return None


def repair(values: list[tuple[dict, str]], lines: list[str]) -> dict[str, str]:
    """{selector: another value} for the fields that the page complains about, as far as its words say what it wants."""
    out: dict[str, str] = {}
    free = [(f, v) for f, v in values if f["role"] == "field" and f["type"] not in ("password", "email", "tel", "url")]
    if tel := next(((f, v) for f, v in values if is_phone(f)), None):
        want = next((n for raw in lines if (PHONE.search(fold(raw)) or len(values) == 1) and (n := nobodys_number(fold(raw)))), None)
        if want and want != tel[1]:
            out[tel[0]["selector"]] = want
    for raw in lines:
        if ALREADY.search(fold(raw)) and (days := [(f, v) for f, v in free if f["type"] == "date" and v]):  # these days are taken: all of them a week later
            out.update({f["selector"]: w for f, v in days if f["selector"] not in out and (w := _wanted(f, v, raw))})
            continue
        named = [(f, v) for f, v in free if _about(f, fold(raw))]
        # A line under its field does not repeat the label: then it is for the only field whose kind it fits.
        fits = named or [(f, v) for f, v in free if (f["type"] == "date") == bool(NOT_FUTURE.search(fold(raw)) or NOT_PAST.search(fold(raw)))]
        if not named and len(fits) != 1:
            continue
        for f, v in fits:
            want = _wanted(f, v, raw)
            if want is not None and want != v and f["selector"] not in out:
                out[f["selector"]] = want
    return out


# ---------- what the model proposes ----------
def allowed(f: dict, value: str) -> str | None:
    """A proposed value as it may be typed, or None. Never an address that could belong to somebody, never a secret."""
    value = value.strip()
    if not value or len(value) > 600 or f["type"] in ("password", "file") or re.search(r"card|cvv|cvc|iban|بطاقه", label(f)):
        return None
    if f["role"] == "select":
        return next((o["value"] for o in f["options"] or [] if o["value"] and fold(value) in (fold(o["text"]), fold(o["value"]))), None)
    if f["role"] != "field":
        return None
    if any(not OWN.search(a) for a in re.findall(r"[\w.+-]+@[\w.-]+", value)) or re.search(r"https?://(?![\w.-]*example\b|[\w.-]+\.test\b)", value, re.I) or re.search(r"<[a-z!/]", value, re.I):
        return None
    if f["type"] == "email" and not OWN.search(value):
        return None
    if f["type"] == "date" and not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return None
    if f["type"] == "number" and parse_money(value) is None:
        return None
    if f["type"] == "tel" and not re.search(r"555|0{4}|1234567", re.sub(r"\D", "", value)):  # only numbers that are nobody's
        return None
    return value


# ---------- keeping ----------
def name_of(f: dict) -> str:
    return f.get("field_name") or fold(f["name"])


def store(f: dict, value: str) -> dict:
    """Dates are kept as their distance from today: next month they are still right."""
    if f["type"] == "date":
        try:
            return {"days": (date.fromisoformat(value) - date.today()).days}
        except ValueError:
            pass
    return {"text": value}


def restore(kept: dict) -> str:
    return str(date.today() + timedelta(kept["days"])) if "days" in kept else kept["text"]
