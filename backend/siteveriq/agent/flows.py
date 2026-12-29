"""What must stay true from one page to the next, and between a page and what it lets people do. Pure functions over
observations, like `oracles`: nothing here knows a particular site, and nothing asks the model."""

from __future__ import annotations

import re
from decimal import Decimal

from ..checks import ARABIC_DIGITS, parse_money
from .oracles import AMOUNT, BAD, SUB, TOTAL, amounts, fold, prices, suspect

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
LANG_LINK = re.compile(r"^(?:english|en|العربيه|عربي|ar|arabic|francais|deutsch|espanol)$")
EMPTY = re.compile(r"\b(?:is|are) (?:currently |still )?empty\b|\bempty (?:cart|basket|bag)\b|\bnothing in your\b|\bno items\b|فارغه?|لا توجد منتجات|لا يوجد شيء")


def bag_lost(before: dict, after: dict) -> list[dict]:
    if EMPTY.search(fold(before["text"])) or not prices(before["text"]) or not EMPTY.search(fold(after["text"])):
        return []
    line = next((x for x in after.get("lines", []) if EMPTY.search(fold(x))), "")
    return [suspect("agent_bag_lost", "high", {"text": line[:100]}, "The basket holds the same things in every language.", f"After changing the language the page says '{line[:100]}'.", line[:100])]
