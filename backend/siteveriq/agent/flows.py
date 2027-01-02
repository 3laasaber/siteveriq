"""What must stay true from one page to the next, and between a page and what it lets people do. Pure functions over
observations, like `oracles`: nothing here knows a particular site, and nothing asks the model."""

from __future__ import annotations

import re
from decimal import Decimal
from urllib.parse import urlsplit

from ..checks import ARABIC_DIGITS, parse_money
from .oracles import AMOUNT, BAD, SUB, TOTAL, amounts, days_of, fold, main_list, prices, suspect

# ---------- how many are left ----------
_LEFT = re.compile(r"(?<![\d.,])(\d{1,3}) (?:[^\W\d_]+ ){0,2}?(?:left|remaining|available|in stock)\b(?! (?:of|to) )|\b(?:left|remaining|available|in stock|المتبقي|المتاح|متبقي)\s*[:(]?\s*(\d{1,3})\b(?![.,]\d)|(\d{1,3}) (?:[^\W\d_]+ )?(?:متبقي|متبقيه|متاح|متاحه)\b")
_COUNT = re.compile(r"\b(?:quantity|qty|how many|number of|tickets?|places|seats|pieces|units|amount)\b|الكميه|عدد")


def left(field: dict, obs: dict) -> int | None:
    """How many the page says there are, for the field that asks how many are wanted."""
    if field["role"] not in ("field", "select"):
        return None
    counts = field["role"] == "select" and len(field["options"] or []) > 2 and all(o["text"].strip().isdigit() for o in field["options"])  # 0, 1, 2, 3 beside "3 left"
    if not (counts and field.get("row")) and not _COUNT.search(fold(f"{field['name']} {field.get('field_name') or ''}".replace("_", " "))):
        return None
    if field["role"] == "field" and field["type"] not in ("number", "text", ""):
        return None
    near = {int(next(x for x in m if x)) for m in _LEFT.findall(fold(field.get("row") or ""))}
    if not near and not field.get("row"):  # not a table: the one number that the page names
        near = {int(next(x for x in m if x)) for line in obs.get("lines", []) if len(line) < 80 for m in _LEFT.findall(fold(line))}
    return near.pop() if len(near) == 1 and max(near) > 0 else None


# ---------- from and to ----------
_LOW = re.compile(r"\b(?:min(?:imum)?|lowest|from|at least|start(?:s|ing)?|begin(?:s|ning)?|opens?)\b|الادني|اقل|من|البدايه|بدايه")
_HIGH = re.compile(r"\b(?:max(?:imum)?|highest|to|up to|at most|end(?:s|ing)?|finish(?:es)?|until|clos(?:es?|ing))\b|الاقصي|اعلي|الي|حتي|النهايه|نهايه")


def ends(fields: list[dict]) -> tuple[dict, dict] | None:
    """Two neighbouring fields that hold the beginning and the end of one thing: "Lowest salary", "Highest salary"."""
    text = lambda f: fold(f"{f.get('legend') or ''} {f['name']}".replace("_", " "))  # noqa: E731
    for a, b in zip(fields, fields[1:]):
        same = a["role"] == b["role"] == "field" and a["type"] == b["type"] and a["type"] in ("number", "text", "", "date", "time")
        if same and _LOW.search(text(a)) and _HIGH.search(text(b)) and not a.get("disabled") and not b.get("disabled"):
            rest = {w for w in re.findall(r"\w+", _LOW.sub("", text(a))) if len(w) > 2}, {w for w in re.findall(r"\w+", _HIGH.sub("", text(b))) if len(w) > 2}
            numeric = a["type"] in ("number", "date", "time") or re.search(r"salary|price|amount|age|pay|سعر|راتب|مبلغ|عمر", text(a))
            if numeric and (rest[0] & rest[1] or not (rest[0] or rest[1]) or a["type"] in ("date", "time")):
                return a, b
    return None


def reversed_ends(a: dict, b: dict) -> tuple[str, str] | None:
    """Values that are good on their own and wrong together."""
    if a["type"] in ("date", "time"):
        return None if a["type"] == "date" else ("17:00", "09:00")
    lows = [parse_money(x) for x in (a.get("min"), b.get("min")) if x]
    highs = [parse_money(x) for x in (a.get("max"), b.get("max")) if x]
    lo, hi = max([Decimal(20), *[x for x in lows if x is not None]]), min([Decimal(90000), *[x for x in highs if x is not None]])
    if re.search(r"\bage\b|عمر", fold(a["name"])):
        hi = min(hi, Decimal(80))
    return (f"{int(hi)}", f"{int(lo)}") if hi > lo else None


# ---------- a purchase in steps ----------
_STEP_DATA = {"text", "email", "tel", "textarea", ""}


def one_total(obs: dict) -> tuple[Decimal, str] | None:
    rows = [r for r in amounts(obs) if TOTAL.search(r[0]) and not SUB.search(r[0]) and not re.search(r"before|excl|without|tax|vat|قبل|ضريبه", fold(r[0]))]
    return (rows[0][1], rows[0][2]) if rows and len({r[1] for r in rows}) == 1 else None


def total_moved(before: dict, after: dict, sent: list[dict]) -> list[dict]:
    """Someone wrote a name and an address, and the next page asks for another amount."""
    if any(f["role"] not in ("field", "checkbox") or f["type"] not in _STEP_DATA | {"checkbox"} or re.search(r"coupon|promo|discount|voucher|code|qty|quantity|tip|gift|كود|كوبون|الكميه", fold(f["name"])) for f in sent):
        return []
    was, now = one_total(before), one_total(after)
    if not was or not now or was[0] == now[0]:
        return []
    old = {fold(r[0]) for r in amounts(before)}
    new = [r for r in amounts(after) if fold(r[0]) not in old and r[1] == abs(now[0] - was[0])]  # "Delivery 5.00": the reason is on the page
    return [] if new else [suspect("agent_total_moved", "high", {"before": str(was[0]), "after": str(now[0])}, f"The total is still {was[0]}.", f"The next page says {now[0]}.", now[1])]


PAY = re.compile(r"^(?:pay|confirm and pay|place order|buy now|ادفع|دفع)\b", re.I)


def check_pay_button(obs: dict) -> list[dict]:
    """The amount on the button "Pay £47.00" is the total of the page."""
    total = one_total(obs)
    for e in obs.get("elements", []) if total else []:
        found = prices(e["name"]) if e["role"] == "button" and PAY.search(fold(e["name"])) else []
        if len(found) == 1 and AMOUNT.search(e["name"].translate(ARABIC_DIGITS)) and next(iter(found)) != total[0] and not re.search(r"deposit|now|part|عربون", fold(e["name"])):
            return [suspect("agent_total_moved", "high", {"before": str(total[0]), "after": str(next(iter(found)))}, f"The button asks for {total[0]}.", f"It says '{e['name']}'.", e["name"])]
    return []


BACK = re.compile(r"^[←‹<« ]*(?:back|previous(?: step)?|go back|رجوع|السابق|الخطوه السابقه|العوده)(?: to .{2,30})?$")


def step_lost(typed: list[tuple[str, str]], there: dict) -> list[dict]:
    """`typed`: (name in the form, label, value). Going one step back must show what was written there."""
    now = {e.get("field_name") or e["name"]: e for e in there.get("elements", []) if e["role"] == "field"}
    met = [(label, now[n]) for n, label, _ in typed if n in now]
    gone = [label for label, e in met if not e["value"]]
    if not met or not gone:
        return []
    return [suspect("agent_step_lost", "medium", {"field": gone[0], "count": len(gone)}, "Going back shows what was typed.", f"'{gone[0]}' is empty again.")]


# ---------- take out ----------
TAKE_OUT = re.compile(r"^(?:remove|take out|ازاله|ازل|حذف|احذف)\b(?!.{0,12}\b(?:all|everything|الكل|كل)\b)")


def entries(control: str, obs: dict) -> int:
    """How many entries have a button like this one."""
    verb = TAKE_OUT.match(fold(control))
    return sum(1 for e in obs.get("elements", []) if verb and e["role"] in ("button", "link", "clickable") and (m := TAKE_OUT.match(fold(e["name"]))) and m.group() == verb.group())


def removed_more(control: str, before: dict, after: dict) -> list[dict]:
    was, now = entries(control, before), entries(control, after)
    if was - now < 2:
        return []
    return [suspect("agent_removed_more", "high", {"control": control[:80], "before": was, "after": now}, "Only this entry is taken out.", f"There were {was} entries, now there are {now}.")]


# ---------- a state that was asked for ----------
_CHANGES = re.compile(r"^(?:cancel|withdraw|approve|reject|accept|decline|close|reopen|publish|unpublish|archive|activate|suspend|الغاء|الغ|سحب|اعتماد|موافقه|رفض|اغلاق|نشر|ارشفه)\b")
_DID = re.compile(r"\b(?:cancell?ed|withdrawn|approved|rejected|accepted|declined|closed|reopened|published|unpublished|archived|activated|suspended|done|saved|updated)\b|^تم | تم |بنجاح")


def said_done(control: str, before: dict, after: dict) -> str:
    """The message with which the page says that the wanted change was made."""
    old = {fold(x) for x in before.get("lines", [])}
    new = [x for x in after.get("messages", []) if fold(x) not in old]
    return next((x for x in new if _DID.search(fold(x)) and len(x) < 160 and not BAD.search(x)), "") if _CHANGES.match(fold(control)) else ""


def no_effect(control: str, message: str, before: dict, later: dict) -> list[dict]:
    lines = lambda o: [fold(x) for x in o.get("lines", []) if fold(x) != fold(message)]  # noqa: E731
    if not message or lines(later) != lines(before) or not any(fold(e["name"]) == fold(control) for e in later.get("elements", [])):
        return []
    return [suspect("agent_no_effect", "high", {"control": control[:80], "message": message[:120]}, "The page shows the new state, and the button is gone or has changed.",
                    f"The page said '{message[:120]}', and everything on it is as it was before, the button too.", message[:120])]


# ---------- called off, and still for sale ----------
_OFF = re.compile(r"^(?:this |the )?(?:event|show|concert|performance|class|course|trip|tour|flight|session|workshop|match|game|product|item|offer)?\s*(?:has been|have been|is|was)?\s*(?:now )?(?:cancell?ed|called off|discontinued|no longer (?:available|sold))\b"
                  r"|^(?:تم الغاء|الغي|الغيت) (?:هذه |هذا )?(?:الفعاليه|الحفل|العرض|الرحله|الدوره|الدرس|المنتج)")
_SELLS = re.compile(r"\b(?:buy|book|order|reserve|add to (?:cart|bag|basket)|get tickets|tickets|register|enrol|sign up|checkout|continue|pay)\b|اشتر|احجز|اطلب|اضف الي|سجل|متابعه")


def called_off(obs: dict) -> str:
    names = {fold(e["name"]) for e in obs.get("elements", [])}
    return next((x for x in obs.get("lines", []) if len(x) < 160 and _OFF.search(fold(x)) and fold(x) not in names and not re.search(r"\b(?:if|when|once|unless)\b|اذا", fold(x))), "")


def check_called_off(obs: dict) -> list[dict]:
    """Only the page of one thing: in a list the words belong to one of many."""
    said = called_off(obs)
    if not said or any(c["count"] > 1 and any(fold(said) in fold(i) for i in c["items"]) for c in obs.get("collections", [])):
        return []
    groups = {e["group"] for e in obs["elements"] if e.get("group") is not None and e["role"] in ("field", "select", "radio") and not e["nav"]}
    btn = next((e for e in obs["elements"] if e["role"] == "button" and not e.get("disabled") and not e["nav"] and e.get("group") in groups and _SELLS.search(fold(e["name"]))), None)
    return [suspect("agent_closed_form", "medium", {"notice": said[:120], "control": btn["name"]}, "It is no longer offered.", f"The page still offers '{btn['name']}'.", btn["name"])] if btn else []


# ---------- another language ----------
def leads_to(name: str) -> str:
    """The language that a link called "English" chooses."""
    return {"english": "en", "en": "en", "العربيه": "ar", "عربي": "ar", "ar": "ar", "arabic": "ar", "francais": "fr", "deutsch": "de", "espanol": "es"}.get(fold(name), "")


LANG_LINK = re.compile(r"^(?:english|en|العربيه|عربي|ar|arabic|francais|deutsch|espanol)$")
EMPTY = re.compile(r"\b(?:is|are) (?:currently |still )?empty\b|\bempty (?:cart|basket|bag)\b|\bnothing in your\b|\bno items\b|فارغه?|لا توجد منتجات|لا يوجد شيء")


def bag_lost(before: dict, after: dict) -> list[dict]:
    if EMPTY.search(fold(before["text"])) or not prices(before["text"]) or not EMPTY.search(fold(after["text"])):
        return []
    line = next((x for x in after.get("lines", []) if EMPTY.search(fold(x))), "")
    return [suspect("agent_bag_lost", "high", {"text": line[:100]}, "The basket holds the same things in every language.", f"After changing the language the page says '{line[:100]}'.", line[:100])]


# ---------- an answer that says nothing ----------
_NOTHING = re.compile(r"\b(?:no|none|nothing|not found|empty|zero|sorry|0)\b|\bn[o']t\b|لا |لم |ليس|صفر|٠|فارغ")


def silent_empty(before: dict, after: dict) -> list[dict]:
    """A search or filter that fits nothing: the list goes, and nothing on the page says why."""
    was, now = main_list(before), main_list(after)
    if not was or was["count"] < 2 or after.get("invalid") or (after["signals"].get("main_status") or 200) >= 400:
        return []
    if any(fold(t) in fold(after.get("text", "")) for t in was["titles"] if len(fold(t)) > 3) or (now and now["count"]):
        return []
    fields = {fold(e["value"]) for e in after.get("elements", []) if e.get("value")}
    old = {fold(x) for x in before.get("lines", [])}
    if any(_NOTHING.search(fold(x)) for x in [*after.get("lines", []), *after.get("messages", [])] if fold(x) not in fields) or [x for x in after.get("lines", []) if fold(x) not in old and fold(x) not in fields]:
        return []
    return [suspect("agent_empty_silent", "medium", {"count": was["count"]}, "The page says that nothing fits, and offers a way back to the whole list.",
                    f"The list of {was['count']} entries is gone, and no words say why.")]


def silent_error(control: str, before: dict, after: dict, act: dict) -> list[dict]:
    """The server refuses, and the page does not say a word about it."""
    no = next((r for r in act.get("requests", []) if r["method"] not in ("GET", "HEAD", "OPTIONS") and 400 <= (r["status"] or 0) < 600), None)
    if not no or no["status"] == 401 or act.get("dialogs") or after.get("invalid") or after["url"] != before["url"] or after.get("overlay") and not before.get("overlay"):
        return []
    if after.get("messages") or any(BAD.search(x) for x in after.get("lines", [])):  # still there from the last try
        return []
    if [fold(x) for x in after.get("lines", [])] != [fold(x) for x in before.get("lines", [])] or [fold(x) for x in after.get("messages", [])] != [fold(x) for x in before.get("messages", [])]:
        return []
    return [suspect("agent_silent_error", "medium", {"control": control[:80], "status": no["status"]}, "The page says that it did not work, and why.",
                    f"The server answered HTTP {no['status']}. Nothing on the page changed.", control[:80])]


def answered(act: dict) -> bool:
    """The server answered the form with a page. A site that has saved something sends the browser on instead (303)."""
    return any(r["method"] == "POST" and r.get("type") == "document" and not 300 <= (r["status"] or 0) < 400 for r in act.get("requests", []))


def came_back(typed: list[tuple[str, str]], control: str, before: dict, after: dict, act: dict) -> bool:
    """The same form again, with what was typed still in it and without a new word: it was not taken, and no text says so.
    `typed`: (selector, value) of the texts that were sent."""
    if urlsplit(after["url"]).path != urlsplit(before["url"]).path or not answered(act):
        return False
    now = {e["selector"]: e for e in after.get("elements", [])}
    old = {fold(x) for x in before.get("lines", [])}
    return bool(typed) and all(s in now and fold(now[s].get("value") or "") == fold(v) for s, v in typed) and not after.get("messages") \
        and not [x for x in after.get("lines", []) if fold(x) not in old] and any(fold(e["name"]) == fold(control) for e in after.get("elements", []) if e["role"] == "button")


# ---------- the wrong one ----------
def removed_other(entry: str, control: str, before: dict, after: dict) -> list[dict]:
    """"Remove" beside one entry took away another one."""
    lists = [(a, b) for a in before.get("collections", []) for b in after.get("collections", []) if a["selector"] == b["selector"] and a["count"] == b["count"] + 1]
    for was, now in lists:
        old, new = [fold(t) for t in was["titles"]], [fold(t) for t in now["titles"]]
        gone = [t for t in old if t not in new]
        mine = [t for t in old if fold(entry) and (fold(entry) in t or t in fold(entry))]
        if len(set(old)) == len(old) and len(gone) == 1 and len(mine) == 1 and mine[0] != gone[0] and mine[0] in new:
            name = lambda f: next(t for t in was["titles"] if fold(t) == f)[:80]  # noqa: E731
            return [suspect("agent_removed_other", "high", {"control": control[:60], "entry": name(mine[0]), "gone": name(gone[0])}, f"'{name(mine[0])}' is taken out.",
                            f"'{name(gone[0])}' is gone, and '{name(mine[0])}' is still there.", name(mine[0]))]
    return []


def _marks(text: str) -> set[tuple]:
    """What tells one entry from another: its number, its day and its sum."""
    f = fold(text)
    out = {("sum", str(p)) for p in prices(text)} | {("ref", m) for m in re.findall(r"\b(?:[a-z]{1,4}[-#]?)?\d{4,}\b", f) if not re.fullmatch(r"(?:19|20)\d\d", m)}
    # The year is often left out in a list, and the day of the week never helps.
    return out | {("day", f"{d:02d}/{m:02d}") for d, m in days_of(f)}


def other_file(rows: list[tuple[str, str]]) -> tuple[str, str, str] | None:
    """`rows`: (what the list says, the text of its file). (row, what is missing, what stands there instead) when a file belongs to another row."""
    marks = [_marks(row) for row, _ in rows]
    for i, (row, text) in enumerate(rows):
        others = set().union(*[m for j, m in enumerate(marks) if j != i])
        own, there = marks[i] - others, _marks(text)
        wrong = there & (others - marks[i])
        if len(own) >= 2 and not own & there and len(wrong) >= 2:
            return row, ", ".join(x for _, x in sorted(own)), ", ".join(x for _, x in sorted(wrong))
    return None


# ---------- one time in two ways of writing ----------
_CLOCK = re.compile(r"(?<![\d:])(\d{1,2}):(\d\d)(?::\d\d)?(?![\d:])\s*(am\b|pm\b|a\.m\.|p\.m\.|ص(?!\w)|م(?!\w))?")


def _times(obs: dict) -> list[tuple[int, str]]:
    out = []
    for m in _CLOCK.finditer(fold(" \n ".join(obs.get("lines", [])))):
        h, half = int(m[1]), (m[3] or "")[:1]
        if h > 23 or int(m[2]) > 59 or (half and not 1 <= h <= 12):
            continue
        out.append(((h % 12 + 12 * (half in ("p", "م")) if half else h) * 60 + int(m[2]), m.group().strip()))
    return out


def check_clock(options: list[str], before: dict, after: dict) -> list[dict]:
    """"24-hour" and "12-hour" write the same times. `options`: what the control offers."""
    said = fold(" ".join(options))
    a, b = _times(before), _times(after)
    if not (re.search(r"\b12\b", said) and re.search(r"\b24\b", said)) or len(a) != len(b) or not 2 <= len(a) or {t for _, t in a} == {t for _, t in b}:
        return []
    other = [(x, y) for (m, x), (n, y) in zip(a, b) if m != n]
    if not other or len(other) > 0.6 * len(a):  # another order or another list says nothing about the clock
        return []
    x, y = other[0]
    return [suspect("agent_time_wrong", "high", {"one": x, "other": y, "count": len(other)}, f"'{x}' is the same time in the other way of writing.", f"It becomes '{y}'.", y)]


# ---------- a change that not every page knows ----------
def same_record(a: str | None, b: str | None) -> bool:
    """/agent/homes/103 and /en/homes/103 are about one home."""
    ends = [urlsplit(x or "").path.rstrip("/").split("/")[-2:] for x in (a, b)]
    return ends[0] == ends[1] and len(ends[0]) == 2 and bool(re.search(r"\d", ends[0][1]))


def old_value_listed(old, new, item: str) -> bool:
    """The entry in the list still has the amount from before the change."""
    shown = set(prices(item)) | {n for x in re.findall(r"(?<![\d.,])\d[\d,٬]*(?:[.٫]\d+)?(?![\d,.]*\d)", fold(item)) if (n := parse_money(x)) is not None}
    return old != new and old in shown and new not in shown


# ---------- who did it ----------
_WHOSE = re.compile(r"\b(?:on loan|lent|rented|leased|sold|given|handed) (?:out )?to|\b(?:borrowed|reserved|booked|ordered|bought|rented|taken|requested|held) by|(?:معار|مؤجر|مباع) (?:الي|ل)|(?:استعاره?ا?|حجزه?ا?|اشتراه?ا?|طلبه?ا?)")


def own_name(username: str, obs: dict) -> str:
    """The full name of a test account, as its own pages write it: wren@… is "Wren Halloran"."""
    parts = [p for p in re.split(r"[^a-z]+", fold(username.split("@")[0])) if len(p) >= 3]
    names = re.findall(r"(?=\b([A-Z][\w'’-]+) ([A-Z][\w'’-]+)\b)", " \n ".join(obs.get("lines", [])))
    return next((f"{a} {b}" for i in (0, 1) for a, b in names if fold((a, b)[i]) in parts), "")


def person_shown(name: str, lines: list[str]) -> str | None:
    """The line of a public page that says what this customer borrowed, booked or bought."""
    return next((x for x in lines if name and fold(name) in fold(x) and (m := _WHOSE.search(fold(x))) and 0 <= fold(x).find(fold(name)) - m.end() <= 12), None)


# ---------- words for programmers ----------
TECH = re.compile(r"\b(?:ERR|E)_[A-Z0-9_]{3,}\b|\bSQLSTATE\b|duplicate key|\bconstraint (?:failed|violat)\w*|Traceback \(most recent|\bNullPointer\w*|\bORA-\d{5}\b|\[object Object\]|(?<![\w.-])NaN(?![\w-])|\bundefined is not\b|\bis not a function\b|\b[a-z]+_[a-z_]+_(?:uq|fk|pk|idx|key)\b")


def check_tech(obs: dict) -> list[dict]:
    typed = " ".join(fold(e["value"] or "") for e in obs.get("elements", []) if e.get("value"))
    line = next((x for x in obs.get("lines", []) if (m := TECH.search(x)) and fold(m.group()) not in typed), None)
    return [suspect("agent_tech_text", "low", {"text": line[:120]}, "The page explains in ordinary words what happened and what to do.", f"The page shows '{line[:120]}'.", line[:120])] if line else []


# ---------- the same amount in two languages ----------
_PER = [("month", re.compile(r"^\W{0,3}(?:(?:a|per|each|every)\s*|/\s*)(?:month|mo)\b|^\W{0,3}(?:monthly|شهريا|في الشهر|/\s*شهر|كل شهر)")), ("year", re.compile(r"^\W{0,3}(?:(?:a|per|each|every)\s*|/\s*)(?:year|yr|annum)\b|^\W{0,3}(?:yearly|annually|سنويا|في السنه|/\s*سنه|كل سنه)")),
        ("week", re.compile(r"^\W{0,3}(?:(?:a|per|each|every)\s*|/\s*)week\b|^\W{0,3}(?:weekly|اسبوعيا|في الاسبوع)")), ("day", re.compile(r"^\W{0,3}(?:(?:a|per|each|every)\s*|/\s*)(?:day|night)\b|^\W{0,3}(?:daily|يوميا|في اليوم|في الليله)"))]
_NUM = re.compile(r"\d[\d,٬]*(?:[.٫]\d+)?\s*(?:[$€£]|egp|usd|eur|gbp|sar|aed|riyals?|pounds?|euros?|dollars?|dirhams?|جنيها?|ريالا?|درهما?)?")


def periods(obs: dict) -> dict[str, tuple[str, str]]:
    """{amount: (period, the words)} for "46,000 riyals a year"."""
    out: dict[str, tuple[str, str]] = {}
    for line in obs.get("lines", []):
        f = fold(line)
        for m in _NUM.finditer(f):
            n = parse_money(re.match(r"[\d,٬.٫]+", m.group()).group().rstrip(".,"))
            if n and n >= 10 and (p := next((k for k, rx in _PER if rx.search(f[m.end():m.end() + 24])), None)):
                out.setdefault(f"{n.normalize():f}", (p, line[:100]))
    return out


def language_twin(url: str) -> str:
    """/en/homes/103 and /homes/103 are one page in two languages."""
    p = urlsplit(url)
    return re.sub(r"^/(?:en|ar|fr|de|es)(?=/|$)|/(?:en|ar)/?$", "", p.path) or "/"


def check_periods(obs: dict, seen: dict[tuple[str, str], tuple[str, str, str]]) -> list[dict]:
    """`seen`: (page without its language, amount) -> (period, words, language)."""
    for n, (p, line) in periods(obs).items():
        was = seen.get((language_twin(obs["url"]), n))
        if was and was[0] != p and was[2] != (obs.get("lang") or ""):
            return [suspect("agent_period_differs", "high", {"here": line, "there": was[1]}, "The amount is for the same time in every language.", f"One language says '{was[1]}', the other '{line}'.", line)]
    return []


# What a state says, in the two languages. Only words that leave no doubt.
STATES = {k: re.compile(v) for k, v in {
    "waits for you": r"(?:waiting|waits) for (?:your|you)\b|awaiting your|your (?:answer|reply) is needed|بانتظار ردك|بانتظارك|ننتظر ردك|في انتظار ردك",
    "in work": r"working on|in progress|being (?:worked|processed|prepared)|نعمل علي|قيد التنفيذ|قيد المعالجه|قيد التجهيز|جاري العمل",
    "solved": r"^(?:re)?solved|^resolved|^(?:completed|done|finished)$|تم الحل|محلوله|مكتمل|منجز", "closed": r"^closed|^مغلق", "open": r"^open$|^مفتوح",
    "cancelled": r"^cancell?ed|^ملغ|تم الالغاء", "unpaid": r"^(?:unpaid|not paid)|غير مدفوع", "paid": r"^paid|^مدفوع|تم الدفع",
    "shipped": r"^(?:shipped|on its way|sent)$|تم الشحن|في الطريق", "delivered": r"^delivered|تم التسليم|تم التوصيل", "confirmed": r"^confirmed|^مؤكد|تم التاكيد",
    "rejected": r"^(?:rejected|declined|refused)|^مرفوض|تم الرفض", "approved": r"^(?:approved|accepted)|^مقبول|^معتمد|تمت الموافقه", "draft": r"^draft|^مسوده",
    "reserved": r"^reserved|^محجوز", "available": r"^available|^متاح", "sold": r"^sold|^مباع|تم البيع"}.items()}


def states_of(obs: dict) -> dict[str, tuple[str, str]]:
    """Page of every record in a list -> (what its state means, the words)."""
    out = {}
    for c in obs.get("collections", []):
        for cells, link in zip(c.get("cells") or [], c.get("links") or []):
            hits = [(k, x) for x in cells if len(x) < 50 for k, rx in STATES.items() if rx.search(fold(x))]
            if link and len(hits) == 1 and re.search(r"\d", urlsplit(link).path):
                out[language_twin(link)] = hits[0]
    return out


def check_states(obs: dict, seen: dict[str, dict[str, tuple[str, str]]]) -> list[dict]:
    """`seen`: language -> record -> (state, words). Two records whose states have changed places in the other language: the translations are mixed up."""
    here, lang = states_of(obs), (obs.get("lang") or "")[:2]
    for other, there in seen.items() if lang else []:
        both = [r for r in here if r in there and here[r][0] != there[r][0]]
        for a in both if other != lang else []:
            for b in both:
                if here[a][0] == there[b][0] and here[b][0] == there[a][0]:
                    return [suspect("agent_state_differs", "high", {"record": a.rstrip("/").split("/")[-1], "here": here[a][1], "there": there[a][1], "other": b.rstrip("/").split("/")[-1]},
                                    "A record has the same state in every language.", f"For {b.rstrip('/').split('/')[-1]} it is the other way round.", here[a][1])]
    return []


def check_reversed(obs: dict) -> list[dict]:
    """Groups of digits that the browser laid out from right to left: 0555 018 200 reads 200 018 0555."""
    text = next(iter(obs.get("reversed") or []), None)
    if not text:
        return []
    seen = " ".join(reversed(text.split()))
    return [suspect("agent_number_reversed", "high", {"number": text, "seen": seen}, f"A person reads {text}.", f"On this page it reads {seen}.", "")]
