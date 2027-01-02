"""What a page must show after something was done on it. Pure functions over observations, like `oracles`: nothing here
knows a particular site, and nothing asks the model."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from ..checks import ARABIC_DIGITS, parse_money
from . import inputs
from .oracles import amounts, dates, fold, main_list, suspect

RAW = re.compile(r"&(?:amp|lt|gt|quot|apos|nbsp|#\d{2,5}|#x[0-9a-f]{2,5});", re.I)
WAITING = re.compile(r"(?:loading|please wait|one moment|جاري التحميل|جار التحميل|يتم التحميل|انتظر)\b[^.…]{0,30}(?:…|\.{2,3})?", re.I)


def check_raw_code(obs: dict) -> list[dict]:
    """`Tom &amp; Jerry`: text that was escaped twice."""
    line = next((x for x in obs.get("lines", []) if RAW.search(x)), None)
    if not line:
        return []
    m = RAW.search(line)
    part = line[max(0, m.start() - 30):m.end() + 30].strip()
    return [suspect("agent_raw_code", "low", {"text": part}, "Signs such as & and ' are shown as such.", f"The page shows '{part}'.", part)]


def still_waiting(obs: dict) -> str:
    """The words with which a page says that it is not ready yet, or nothing."""
    controls = {fold(e["name"]) for e in obs.get("elements", [])}
    return next((x for x in obs.get("lines", []) if WAITING.fullmatch(fold(x)) and fold(x) not in controls), "")


# ---------- lists with a promise in their name ----------
_ANSWERED = r"\b[1-9]\d* (?:repl(?:y|ies)|answers?|responses?|comments?|رد|ردود|اجابه|اجابات)\b"
ONLY = [(re.compile(r"(?:unanswered|no (?:replies|answers)|without (?:an? )?(?:reply|replies|answers?)|بدون (?:رد|ردود|اجابه))"), re.compile(_ANSWERED)),
        (re.compile(r"(?:unpaid|overdue|غير مدفوعه?|متاخره?)"), re.compile(r"(?<!un)(?<!not )(?<!be )\bpaid\b(?! by)|(?<!غير )مدفوعه?\b")),
        (re.compile(r"(?:in stock|available|متوفره?|متاحه?)"), re.compile(r"\b(?:out of stock|sold out|unavailable|not available)\b|غير متوفر|نفد"))]


def check_tab(obs: dict) -> list[dict]:
    """The tab "Unanswered" is open, and its list has an entry with an answer."""
    lst = main_list(obs)
    for e in obs.get("elements", []) if lst else []:
        name = re.sub(r"[\d()]+", "", fold(e["name"])).strip()
        if not e.get("current") or e["role"] not in ("link", "tab", "button"):
            continue
        for tab, never in ONLY:
            if tab.fullmatch(name) and (bad := next((i for i in lst["items"] if never.search(fold(i))), None)):
                said = never.search(fold(bad)).group()
                return [suspect("agent_tab_wrong", "medium", {"tab": e["name"], "entry": bad[:80], "says": said}, f"'{e['name']}' lists nothing else.",
                                f"An entry in it says '{said}': {bad[:80]}")]
    return []


CLOSED = re.compile(r"\b(repl|comment|regist|applic|submi|vot|review|enrol|order|booking)\w* (?:are|is|has been|have been)(?: now)? (?:closed|locked|disabled|no longer (?:accepted|possible|taken))"
                    r"|(الردود|التعليقات|التسجيل|الحجز|التقديم|التصويت) (?:مغلقه?|متوقفه?)")
_SAME = {"regist": "regist|sign up", "applic": "appl", "الردود": "رد", "التعليقات": "تعليق", "التسجيل": "تسجيل|سجل", "الحجز": "احجز|حجز", "التقديم": "تقديم|قدم", "التصويت": "صوت"}


def check_closed_form(obs: dict) -> list[dict]:
    """"New replies are closed", above a form for a new reply."""
    for line in obs.get("lines", []):
        m = CLOSED.search(fold(line))
        if not m or len(line) > 160 or re.search(r"\b(if|when|once|after|until|اذا|عند|بعد)\b", fold(line)):
            continue
        stem = m[1] or m[2]
        els = [e for e in obs.get("elements", []) if e.get("group") is not None and not e.get("disabled") and not e["nav"]]
        writes = {e["group"] for e in els if e["role"] == "field"}
        btn = next((e for e in els if e["role"] == "button" and e["group"] in writes and re.search(_SAME.get(stem, stem), fold(e["name"]))), None)
        if btn:
            return [suspect("agent_closed_form", "medium", {"notice": line[:120], "control": btn["name"]}, "There is no form for it any more, and sending one is refused.",
                            f"The page still offers '{btn['name']}'.", btn["name"])]
    return []


# ---------- money ----------
_CUR = {"$": "$", "usd": "$", "€": "€", "eur": "€", "£": "£", "gbp": "£", "egp": "EGP", "جنيه": "EGP", "ج.م": "EGP", "sar": "SAR", "ريال": "SAR", "ر.س": "SAR", "aed": "AED"}
_SIGN = "|".join(re.escape(x) for x in _CUR)
_NUM = r"\d[\d,٬]*(?:[.٫]\d+)?"


def priced(text: str) -> set[tuple[str, str]]:
    """Amounts with their currency: {("€", "715")}."""
    found = re.findall(rf"({_SIGN})\s*({_NUM})|({_NUM})\s*({_SIGN})(?!\s*\d)", fold(text))
    return {(_CUR[a or d], f"{parse_money(b or c):f}") for a, b, c, d in found}


def check_currency(obs: dict, where: str, seen: dict[tuple[str, str], set[str]]) -> list[dict]:
    """`seen`: amount with currency -> the kinds of pages that showed it. One page alone names another currency for an amount
    that the rest of the site has in the usual one."""
    here = priced(obs.get("text", ""))
    signs = {s for s, _ in here}
    if len(signs) != 1 or any(re.search(r"\b(usd|eur|gbp|egp|currency)\b|العمله", fold(e["name"])) or any(re.search(r"usd|eur|gbp", fold(o["text"])) for o in e.get("options") or [])
                              for e in obs.get("elements", [])):
        return []
    sign = signs.pop()
    kinds: dict[str, set[str]] = {}
    for (s, _), pages in seen.items():
        kinds.setdefault(s, set()).update(pages)
    usual = max((s for s in kinds if s != sign), key=lambda s: len(kinds[s]), default=None)
    if usual is None or len(kinds[usual] - {where}) < 3 or kinds.get(sign, set()) - {where}:
        return []
    same = next((v for _, v in sorted(here, key=lambda x: -float(x[1])) if float(v) >= 10 and seen.get((usual, v), set()) - {where}), None)
    return [suspect("agent_currency", "medium", {"amount": same, "shown": sign, "usual": usual}, f"{same} is in {usual}, as on the other pages.", f"This page shows it in {sign}.",
                    "")] if same else []


# ---------- what a control opens ----------
def check_opens_other(control: str, titles: list[str], before: dict, after: dict) -> list[dict]:
    """The pin of one entry opens the panel of another."""
    name = fold(control)
    known = {fold(t): t for t in titles if len(fold(t)) >= 5}
    mine = max((k for k in known if name == k or name.startswith((k + " ", k + ","))), key=len, default=None)
    if mine is None:
        return []
    old = [fold(h) for h in before.get("headings", [])]
    new = [fold(h) for h in after.get("headings", [])]
    for h in old:
        if h in new:
            new.remove(h)
    other = next((h for h in new if h in known and h != mine and mine not in h), None)
    if other is None or mine in new:
        return []
    return [suspect("agent_opens_other", "high", {"control": control[:80], "opened": known[other]}, f"'{control[:80]}' opens '{known[mine]}'.", f"It opens '{known[other]}'.", known[other])]


# ---------- forms ----------
def check_input_lost(typed: list[tuple[str, str, str, str]], after: dict) -> list[dict]:
    """`typed`: (selector, label, tag, text) of the free texts. After a refusal they must still be in the form."""
    now = {e["selector"]: e for e in after.get("elements", []) if e["role"] == "field"}
    there = [t for t in typed if t[0] in now]
    if not there or len(there) < len(typed) or any(now[t[0]].get("value") for t in there) or (len(there) < 2 and there[0][2] != "textarea"):
        return []
    label = next((x[1] for x in there if x[2] == "textarea"), there[0][1])
    return [suspect("agent_input_lost", "medium", {"field": label, "count": len(there)}, "The form shows the message and keeps what was typed.", f"'{label}' is empty again.")]


LIMIT = re.compile(r"\b(sleeps|seats|holds|fits|up to|at most|no more than|max(?:imum)?(?: of)?|لا يزيد عن|بحد اقصي|يتسع ل)\s*:?\s*(\d{1,3})\b(?:\s+([^\W\d_]+))?")
PEOPLE = re.compile(r"guest|people|person|adult|traveller|participant|seat|ضيوف|ضيف|اشخاص|شخص|افراد")


def limit_of(field: dict, obs: dict) -> int | None:
    """The highest number the page itself allows in this field ("Sleeps 4" for the field Guests)."""
    label = fold(f"{field['name']} {field.get('field_name') or ''}")
    for line in obs.get("lines", []):
        for verb, n, unit in LIMIT.findall(fold(line)):
            of_people = verb in ("sleeps", "seats", "holds", "fits", "يتسع ل") and (not unit or PEOPLE.search(unit) or not unit.endswith("s"))
            if (of_people and PEOPLE.search(label)) or (unit and len(unit) > 3 and unit.rstrip("s") in label):
                return int(n)
    return None


OWED = re.compile(r"\b(?:balance|remaining|left to pay|still (?:to pay|open|due)|amount due|outstanding|available)\b|الرصيد|المتبقي|المتاح")
SPENDS = re.compile(r"\b(?:pay|payment|received|refund|withdraw|transfer|redeem|payout)\b|دفع|سداد|استرداد|سحب|تحويل")


def owed(field: dict, button: str, obs: dict) -> Decimal | None:
    """The most that can be paid, refunded or taken out here: the one amount that the page calls the balance."""
    if not inputs.is_money(field) or not SPENDS.search(f"{inputs.label(field)} {fold(button)}"):
        return None
    found = {v for name, v, _ in amounts(obs) if OWED.search(fold(name))}
    return due if len(found) == 1 and (due := found.pop()) > 0 else None


def overdrawn(obs: dict) -> bool:
    return any(v < 0 for name, v, _ in amounts(obs) if OWED.search(fold(name)))


# ---------- stays: from one day to another ----------
START = re.compile(r"check.?in|from|start|arriv|pick.?up|begin|الوصول|من|البدايه|بدايه", re.I)
END = re.compile(r"check.?out|until|\bto\b|end|depart|return|drop.?off|leav|المغادره|الي|النهايه|نهايه", re.I)
_UNIT = r"(nights?|days?|ليال|ليله|ايام|يوم)"
STEP = re.compile(rf"\b(\d{{1,3}}) {_UNIT} or (?:more|longer)\b.{{0,60}}?\b(\d{{1,2}})\s?%|\b(\d{{1,2}})\s?%.{{0,40}}?\b(\d{{1,3}}) {_UNIT} or (?:more|longer)\b"
                  rf"|(\d{{1,3}}) {_UNIT} (?:او|ف)\s?اكثر.{{0,60}}?(\d{{1,2}})\s?[%٪]")
BUSY = re.compile(r"\b(?:already )?(?:booked|taken|unavailable|not available|occupied|reserved)\b|محجوز|غير متاح")


def span(fields: list[dict]) -> tuple[dict, dict] | None:
    """The two date fields of a form that asks for a stay."""
    days = [f for f in fields if f["role"] == "field" and f["type"] == "date"]
    if len(days) != 2:
        return None
    a, b = days
    text = lambda f: fold(f"{f['name']} {f.get('field_name') or ''}")  # noqa: E731
    return (a, b) if END.search(text(b)) and START.search(text(a)) else None


def discount_from(obs: dict) -> tuple[int, str] | None:
    """"Stay 7 nights or more and save 10%": (7, the words)."""
    for line in obs.get("lines", []):
        if m := STEP.search(fold(line)):
            n = int(m[1] or m[5] or m[7])
            if 2 <= n <= 60:
                return n, line
    return None


def busy_spans(obs: dict, today: date) -> list[tuple[date, date]]:
    """The periods that the page lists as taken, below words that say so."""
    out, on = [], 0
    for line in obs.get("lines", []):
        found = sorted(dates(line.translate(ARABIC_DIGITS)))
        if BUSY.search(fold(line)) and len(line) < 60:
            on = 12
        elif len(found) != 2:
            on = max(0, on - 1) if found else 0
        if on and len(found) == 2:
            try:
                a, b = date(*found[0]), date(*found[1])
            except ValueError:
                continue
            if a > today and (b - a).days >= 2:
                out.append((a, b))
    return out


# ---------- controls that keep something ----------
KEEPS = re.compile(r"^(?:mark|save|favou?rite|add to favou?rites|follow|pin|archive|star|subscribe|mute)\b(?! changes)|^[♡☆🤍]$|^(?:حفظ|متابعه|تثبيت|ارشفه|اضف الي المفضله|تحديد .*مقروء)")
VOTES = re.compile(r"\b(?:up ?vote|down ?vote|vote (?:up|down)|like|helpful|applaud|thumbs? up|recommend)\b|^[▲△👍]$|تصويت|اعجاب|اعجبني|مفيد")


def check_forgotten(control: str, before: dict, after: dict, later: dict) -> list[dict]:
    """"Mark all as read": the page changes, and after a reload it is exactly as it was."""
    said = {fold(x) for x in after.get("messages", [])}
    lines = lambda o: [fold(x) for x in o.get("lines", [])]  # noqa: E731
    if not [x for x in {*lines(after)} ^ {*lines(before)} if x not in said] or lines(later) != lines(before):
        return []
    return [suspect("agent_forgotten", "medium", {"control": control[:80]}, "It is still so after reloading the page.", "After reloading, the page is as it was before.")]


def numbers_of(obs: dict) -> list[int | None]:
    return [int(x) if re.fullmatch(r"[-−]?\d{1,7}", x := raw.strip().translate(ARABIC_DIGITS).replace("−", "-")) else None for raw in obs.get("lines", [])]


def check_votes(control: str, seen: list[dict]) -> list[dict]:
    """`seen`: the page before, and after each press by the same person."""
    rows = [numbers_of(o) for o in seen]
    if len(rows) < 4 or len({len(r) for r in rows}) != 1:
        return []
    for col in zip(*rows):
        if None not in col and (all(b == a + 1 for a, b in zip(col, col[1:])) or all(b == a - 1 for a, b in zip(col, col[1:]))):
            return [suspect("agent_vote_repeat", "medium", {"control": control[:80], "times": len(col) - 1, "first": col[0], "last": col[-1]},
                            "One person counts once; pressing again takes it back or changes nothing.", f"{len(col) - 1} presses moved the number from {col[0]} to {col[-1]}.")]
    return []


# ---------- payment ----------
DECLINED = re.compile(r"\bdeclin|\bnot (?:been )?(?:approved|authori[sz]ed)|payment (?:was )?(?:refused|failed|rejected)|(?:تم )?رفض|مرفوضه?")
SETTLED = re.compile(r"(?<!un)(?<!not )(?<!awaiting )\b(?:paid|confirmed|completed)\b|(?<!غير )(?:مدفوعه?|مؤكده?)")


def settled(obs: dict, ref: str) -> str:
    """How a list of orders describes the one with this number, when that says it is paid or confirmed."""
    for c in obs.get("collections", []):
        for item, url in zip(c["items"], c.get("links") or [None] * len(c["items"])):
            if ref in item or (url and re.search(rf"/{re.escape(ref)}(?:[/?#]|$)", url)):
                m = SETTLED.search(fold(item))
                return m.group() if m else ""
    for e in obs.get("elements", []):  # somebody's first order stands alone, and one entry is not recognised as a list
        if e["role"] == "link" and not e.get("nav") and re.search(rf"/{re.escape(ref)}(?:[/?#]|$)", e.get("href") or "") and (m := SETTLED.search(fold(f"{e['name']} {e.get('entry') or ''}"))):
            return m.group()
    return ""


# ---------- data nobody should get ----------
SECRET = re.compile(r'"((?:[a-z]+_)*(?:password|passwd|password_hash|secret|api_?key|access_?token|(?:door|entry|gate|alarm|lock)_?code|pin_?code|iban|ssn|national_id|card_?number))"\s*:\s*(?:"([^"]{3,})"|(\d{3,}))', re.I)
PERSONAL = re.compile(r'"((?:[a-z]+_)*(?:phone|mobile|e?mail|home_address|birth_?date|date_of_birth)(?:_number|_address)?)"\s*:\s*"([^"]{5,})"', re.I)


def open_data(body: str, shown: str) -> tuple[list[str], str] | None:
    """Names of fields in a public answer that hold secrets, or personal data of several people that the page does not show."""
    secret = sorted({m[1] for m in SECRET.finditer(body)})
    values: dict[str, set[str]] = {}
    for m in PERSONAL.finditer(body):
        if fold(m[2]) not in fold(shown):
            values.setdefault(m[1], set()).add(m[2])
    personal = sorted(k for k, v in values.items() if len(v) >= 3)
    return ([*secret, *personal], "critical" if secret else "high") if secret or personal else None
