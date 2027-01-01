"""When is a goal reached? Words on a page are not enough: "Your bag" also stands above an empty bag, and a page can say
"Added!" when nothing was added. So the goal names a state (a bag with this thing in this number, a list with results, an
account that is open, a form that the site accepted), and code reads that state from the page and from the steps on the way.

A check answers True, False, or None when the page gives nothing to judge by. A goal counts as reached when no check is
False and at least one is True.
"""

from __future__ import annotations

import math
import re
from urllib.parse import urlsplit

from . import flows, oracles
from .actions import SEARCH, SIGN_OUT, fields_of, words
from .oracles import ARABIC_DIGITS, fold, parse_money

# The titles are written by a model or by a person: "Search for a lamp", "Users can add a lamp to the bag". A word counts as what is to be
# done where such a sentence has its verb: "View a book" books nothing.
_DO = r"(?:^|\b(?:to|and|then|can|or)\s+|[,:]\s*)"
BAG = re.compile(r"\b(?:cart|basket|bag)\b|سله|العربه|حقيبه التسوق")
BUY = re.compile(_DO + r"(?:buy|purchase|order)\b|\b(?:add|put)\b.*\b(?:cart|basket|bag)\b|اشتر|شراء|اطلب\b")
PAY = re.compile(r"\bcheckout\b|\bcheck out\b(?! (?:the|our|a)\b)|\bplace (?:an? |the )?.{0,20}order\b|" + _DO + r"pay\b|\bcomplete (?:a |the |an )?.{0,20}(?:purchase|order|payment)\b|اتمام (?:ال)?(?:شراء|طلب)|ادفع")
CODE = re.compile(r"\bcodes?\b|coupon|promo|discount|voucher|كود|كوبون|خصم|قسيمه")
USES = re.compile(r"\b(?:apply|use|enter|redeem|try|with|test)\b|طبق|تطبيق|استخد|ادخل|ادخال")
SIGN_IN = re.compile(r"\b(?:log|sign) ?in(?:to)?\b|تسجيل الدخول|سجل الدخول")
TAKE = re.compile(_DO + r"(?:remove|delete|cancel|empty|clear|withdraw|take .{1,30} out)\b|حذف|احذف|ازال|الغاء|افرغ")
SEEK = re.compile(_DO + r"(?:search|find|look for|filter|narrow|sort)\b|\b(?:filter|search|sort)\b|ابحث|بحث|تصفيه|فلتر|رتب|ترتيب|العثور")
SEND = re.compile(_DO + r"(?:send|submit|contact|book|reserve|create|add|update|change|edit|save|enrol+|register|sign up|apply|upload|rate|write|leave|post|reply|assign|move|subscribe|request|make)\b"
                  r"|ارسل|ارسال|احجز|حجز|انشاء|انشئ|اضف|اضافه|تعديل|تحديث|تسجيل|سجل|اكتب|تقديم")
VIEWS = re.compile(r"\b(?:language|theme|dark mode|currency)\b|اللغه|المظهر")
QTY = re.compile(r"\b(?:quantity|qty|pieces|how many)\b|الكميه|عدد")
NOTHING = re.compile(flows.EMPTY.pattern + r"|\bno (?:\w+ ){0,2}(?:found|yet|available|to show|match\w*)\b|\bno (?:results?|match(?:es)?|orders|entries|records|products|items)\b|\bnothing (?:\w+ ){0,2}(?:found|here|yet|to show|matche[sd])\b"
                     r"|(?<![\d.,])0 (?:results?|items?|products?|matches|entries)\b|\b(?:have|has)(?: not|n't) \w+ any\b|\b(?:could not|couldn't|did not|didn't) find\b|لا توجد|لا يوجد|لم يتم العثور|لم نجد|ليس لديك")
WANTS_NOTHING = re.compile(r"\b(?:empty|clear|remove|delete|cancel|wrong|invalid|error|no results?|without|unknown)\b|فارغ|حذف|الغاء|خاطئ|غير صحيح|بدون")
BROKEN = re.compile(r"\b(?:404|500|not found|access denied|forbidden|something went wrong|internal server error)\b|غير موجود|حدث خطا")
PUTS = re.compile(r"\b(?:add|put|buy|order now|to (?:cart|basket|bag))\b|اضف|اضافه|اشتر")
TIMES = re.compile(r"(?:[×x]\s?(\d{1,3})\b|\b(\d{1,3})\s?[×x](?![\w])|\b(?:qty|quantity|الكميه)\s*:?\s*(\d{1,3})\b)")
NUMBERS = {w: i for i, names in enumerate(("one واحد واحده", "two اثنان اثنين", "three ثلاث ثلاثه", "four اربع اربعه", "five خمس خمسه", "six ست سته", "seven سبع سبعه",
                                           "eight ثمان ثمانيه", "nine تسع تسعه", "ten عشر عشره"), 1) for w in names.split()}


def said(name: str, ok: bool | None, say: str, **params) -> dict:
    return {"name": name, "ok": ok, "say": say, "params": {k: str(v)[:120] for k, v in params.items()}}


def kind(title: str) -> str:
    t = fold(title)
    if SIGN_IN.search(t):
        return "sign_in"
    if PAY.search(t) and not re.search(r"\bpay\b.{0,20}\b(?:options|methods)\b", t):
        return "pay"
    if TAKE.search(t):
        return "take"
    if CODE.search(t) and USES.search(t):
        return "code"
    if BAG.search(t) or BUY.search(t):
        return "bag"
    if SEEK.search(t):
        return "seek"
    return "send" if SEND.search(t) and not VIEWS.search(t) else "read"


NEEDS = {"sign_in": "you are signed in", "pay": "the site confirms the order", "take": "the entry is gone", "code": "the total has gone down because of the code",
         "bag": "the bag holds the wanted thing in the wanted number", "seek": "the list shows results that fit", "send": "the site has accepted what was sent",
         "read": "the page itself is open and shows the thing"}


def needs(title: str) -> str:
    return NEEDS[kind(title)]


def wanted_number(title: str) -> int | None:
    """"Buy three lamps", "add 2 mugs"; not "under 50 euros", "10% off" or "SAVE10"."""
    t = fold(title)
    m = re.search(r"(?<![\w.,$€£-])(?<!under )(?<!over )(?<!below )(?<!above )(?<!than )(?<!least )(?<!most )(\d{1,2})(?![\w.,%٪-]|\s*(?:%|٪|[$€£]|percent|egp|usd|eur|euros?|dollars?|pounds?|stars?|days?|جنيه|ريال|دولار))", t)
    if m and int(m.group(1)):
        return int(m.group(1))
    return next((NUMBERS[w] for w in re.findall(r"\w+", t) if w in NUMBERS and w != "one"), None)


def accepted(step: dict) -> bool:
    """The step changed something on the server, and neither the server nor the page turned it down."""
    names = [f["name"] for f in fields_of(step["before"], step["move"].el["group"])] if step["move"].el else None
    writes = [r for r in step["act"].get("requests", []) if r["method"] not in ("GET", "HEAD", "OPTIONS")]
    return any(200 <= (r["status"] or 0) < 400 for r in writes) and not oracles.refused(step["before"], step["after"], step["act"], names)


# ---------- the bag ----------
def basket(obs: dict) -> dict:
    """What lies in it, as the page shows it: lines with a quantity or with a button that takes them out."""
    empty = next((x for x in obs.get("lines", []) if flows.EMPTY.search(fold(x)) and len(x) < 120), "")
    rows, numbers = [], []
    for c in obs.get("collections", []):
        if c.get("footer"):
            continue
        heads = [fold(h) for h in c.get("headers") or []]
        qty = [i for i, h in enumerate(heads) if QTY.search(h)]
        if c["kind"] == "table" and qty:
            for row in c.get("cells", []):
                if len(row) == len(heads) and (n := parse_money(row[qty[0]].translate(ARABIC_DIGITS))) and n > 0:
                    rows.append(" ".join(row))
                    numbers.append(int(n))
        elif mine := [i for i in c["items"] if TIMES.search(fold(i)) or re.search(r"\b(?:remove|take out|quantity|qty)\b|ازاله|حذف|الكميه", fold(i))]:
            rows += mine
    fields = [e for e in obs.get("elements", []) if e["role"] in ("field", "select") and not e["nav"] and QTY.search(fold(e["name"])) and re.fullmatch(r"\d{1,3}", e["value"] or "")]
    outs = [e for e in obs.get("elements", []) if e["role"] in ("button", "link", "clickable") and not e["nav"] and flows.TAKE_OUT.match(fold(e["name"]))]
    if not numbers:
        numbers = [int(e["value"]) for e in fields] if outs or rows else []
    if not numbers:
        numbers = [int(next(g for g in m.groups() if g)) for r in rows if (m := TIMES.search(fold(r)))]
    return {"empty": empty, "rows": rows, "numbers": [n for n in numbers if n > 0], "filled": not empty and bool(rows or outs)}


def is_bag(obs: dict) -> bool:
    about = " ".join([*obs["headings"][:2], obs["title"], obs.get("modal") or "", urlsplit(obs["url"]).path.replace("/", " ").replace("-", " ")])
    return bool(BAG.search(fold(about)))


def put_in(trail: list[dict]) -> list[str]:
    """The names of what was put into the bag on the way: of the entry whose button was pressed, else the page's heading."""
    names = []
    for s in trail:
        el = s["move"].el
        if s["move"].op not in ("click", "send_form") or not el or not PUTS.search(fold(el["name"])) or el["role"] == "link" and not s["act"].get("requests"):
            continue
        name = el.get("entry") or (s["before"]["headings"] or [""])[0]
        if name and not BAG.search(fold(name)):
            names.append(name)
    return list(dict.fromkeys(names))


def same_thing(name: str, text: str) -> bool:
    a, b = {w for w in re.findall(r"\w{3,}", fold(name))}, fold(text)
    return bool(a) and sum(w in b for w in a) >= math.ceil(0.6 * len(a))


def typed_number(trail: list[dict]) -> int | None:
    n = None
    for s in trail:
        m = s["move"]
        if m.op in ("type", "choose") and m.el and flows._COUNT.search(fold(m.el["name"])) and re.fullmatch(r"\d{1,3}", fold(m.value)):
            n = int(fold(m.value))
        for selector, v in m.filled:
            f = next((e for e in s["before"]["elements"] if e["selector"] == selector), None)
            if f and flows._COUNT.search(fold(f["name"])) and re.fullmatch(r"\d{1,3}", fold(v)):
                n = int(fold(v))
    return n


def check_total(obs: dict) -> dict | None:
    wrong = oracles.check_lines(obs) or oracles.check_money(obs)
    if wrong:
        p = wrong[0]["params"]
        return said("total", False, f"the amount for \"{p['label']}\" is {p['shown']} and should be {p['expected']}", shown=p["shown"], expected=p["expected"])
    good = oracles.right_sums(obs)
    return said("total", True, f"the amounts add up: {good}", sum=good) if good else None


def check_bag(title: str, trail: list[dict], now: dict) -> list[dict]:
    b = basket(now)
    if not b["filled"]:
        why = f"the bag is empty (\"{b['empty'][:60]}\")" if b["empty"] else "this page shows nothing that lies in the bag"
        return [said("bag", False, why, line=b["empty"])]
    out = [said("bag", True, "something is in the bag", count=max(len(b["rows"]), len(b["numbers"]), 1))]
    text = " ".join(b["rows"]) or now["text"]
    if names := put_in(trail):
        missing = [n for n in names if not same_thing(n, text)]
        out.append(said("item", not missing, f"\"{missing[0][:60]}\" is not in the bag" if missing else f"\"{names[0][:60]}\" is in the bag", item=(missing or names)[0]))
    want = wanted_number(title) or typed_number(trail)
    if want and b["numbers"]:
        there = sum(b["numbers"])
        ok = want in {*b["numbers"], there, len(b["numbers"])}
        out.append(said("quantity", ok, f"{want} are in the bag" if ok else f"{want} are wanted and {there} are in the bag", wanted=want, shown=there))
    if total := check_total(now):
        out.append(total)
    return out


# ---------- the others ----------
def confirmed(step: dict) -> str:
    old = {fold(x) for x in step["before"].get("lines", [])}
    new = [x for x in [*step["after"].get("messages", []), *step["after"].get("lines", [])] if fold(x) not in old and len(x) < 200]
    return next((x for x in new if (oracles.CONFIRMS.search(fold(x)) or re.search(r"\b(?:order|booking|reference|confirmation) (?:number|no\.?|#)|\b(?:order|booking) (?:placed|confirmed|received|complete)|رقم (?:ال)?(?:طلب|حجز)", fold(x)))
                 and not oracles.BAD.search(x) and not BAG.search(fold(x))), "")  # "Added to your bag!" orders nothing


def check_pay(trail: list[dict]) -> list[dict]:
    done = [s for s in trail if accepted(s) and confirmed(s)]
    return [said("confirmed", True, f"the site accepted it and says \"{confirmed(done[-1])[:80]}\"", line=confirmed(done[-1]))] if done \
        else [said("confirmed", False, "no step was accepted by the site with a confirmation of the order")]


def check_code(trail: list[dict], now: dict) -> list[dict]:
    for s in reversed(trail):
        before, after = flows.one_total(s["before"]), flows.one_total(s["after"])
        fields = [f for f in s["before"]["elements"] if f["role"] == "field" and CODE.search(fold(words(f)))]
        filled = {sel for sel, _ in s["move"].filled}
        used = [f for f in fields if f["value"] or f["selector"] in filled or s["move"].el and f["selector"] == s["move"].el["selector"]]
        if used and before and after and after[0] < before[0]:
            return [said("code", True, f"the total went from {before[0]} to {after[0]}", before=before[0], after=after[0]), *([t] if (t := check_total(now)) else [])]
    return [said("code", False, "no code has lowered the total")]


def check_take(trail: list[dict]) -> list[dict]:
    for s in reversed(trail):
        el = s["move"].el
        if s["move"].op == "click" and el and (TAKE.search(fold(el["name"])) or flows._CHANGES.match(fold(el["name"]))) or accepted(s):
            b, a = oracles.main_list(s["before"]), oracles.main_list(s["after"])
            fewer = flows.entries(el["name"], s["after"]) < flows.entries(el["name"], s["before"]) if el else False
            gone = bool(b) and (a["count"] if a else 0) < b["count"]
            if fewer or gone or el and flows.said_done(el["name"], s["before"], s["after"]):
                return [said("gone", True, "the entry is gone")]
    return [said("gone", False, "nothing has gone from the page")]


def check_sign_in(first: dict, now: dict) -> list[dict]:
    out = lambda o: any(SIGN_OUT.match(e["name"].strip()) for e in o["elements"])  # noqa: E731
    if out(now):
        return [said("signed_in", True, "the page offers to sign out")] if not out(first) else [said("signed_in", None, "you were signed in from the start")]
    if any(e["type"] == "password" for e in now["elements"]):
        return [said("signed_in", False, "the page still asks for a password")]
    return [said("signed_in", False, "nothing on the page shows that somebody is signed in")]


def check_seek(trail: list[dict], now: dict) -> list[dict] | None:
    """Only for somebody who searched or filtered. Who found it by following links is judged like a reader."""
    sought = [(e, v) for s in trail for e, v in [*([(s["move"].el, s["move"].value)] if s["move"].el and s["move"].value and s["move"].op in ("type", "choose", "send_form") else []),
                                                 *((f, v) for sel, v in s["move"].filled for f in s["before"]["elements"] if f["selector"] == sel)]]
    if not sought:
        return None
    none = next((x for x in now.get("lines", []) if len(x) < 160 and NOTHING.search(fold(x))), "")
    lst = oracles.main_list(now)
    if none and not (lst and lst["count"]):
        return [said("results", False, f"the search found nothing (\"{none[:60]}\")", line=none)]
    start = next(s for s in trail if s["move"].value or s["move"].filled)["before"]
    was = oracles.main_list(start)
    if now["url"] == start["url"] and (was["items"] if was else None) == (lst["items"] if lst else None):
        return [said("results", False, "the list is the same as before: the search or filter has not been used yet")]
    if not lst:
        return [said("results", None, "there is no list on the page")]
    word = next((v for e, v in reversed(sought) if e["type"] == "search" or SEARCH.search(words(e))), "")
    if word:
        fit = sum(all(w in fold(i) for w in fold(word).split()) for i in lst["items"])
        # Without the word in any entry the list may still be right: it can stand in a text that is not shown.
        return [said("results", True if fit else None, f"{fit} of {lst['count']} entries name \"{word[:40]}\"", count=lst["count"], fit=fit, word=word)]
    return [said("results", True, f"the list has changed and shows {lst['count']} entries", count=lst["count"])]


def check_send(trail: list[dict], now: dict) -> list[dict]:
    if done := [s for s in trail if accepted(s)]:
        return [said("sent", True, f"the site accepted it (\"{done[-1]['move'].told()[:60]}\")", step=done[-1]["move"].told())]
    # A page that keeps everything in the browser sends nothing: then what was entered has to stand on it as text.
    entered = [v for s in trail for v in [s["move"].value if s["move"].op == "type" else "", *(v for _, v in s["move"].filled)] if len(v) >= 3]
    lines = [fold(x) for x in now.get("lines", [])]
    pressed = trail[-1]["move"].op in ("click", "send_form")
    if pressed and (there := next((v for v in entered if any(fold(v) in x for x in lines)), "")):
        return [said("sent", True, f"\"{there[:40]}\" now stands on the page", step=there)]
    return [said("sent", False, "nothing has been sent that the site accepted")]


def check_read(first: dict, now: dict) -> list[dict]:
    opened = now["url"].split("#")[0] != first["url"].split("#")[0] or now["headings"][:1] != first["headings"][:1] or bool(now.get("modal")) and not first.get("modal")
    return [said("opened", opened, f"the page \"{(now['headings'] or [now['title']])[0][:60]}\" is open" if opened else "this is still the page of the beginning", page=(now["headings"] or [now["title"]])[0])]


def says_nothing(title: str, proof: str, now: dict) -> dict | None:
    """The quoted words, or the lines right below them, say that there is nothing."""
    if WANTS_NOTHING.search(fold(title)):
        return None
    lines, p = now.get("lines", []), fold(proof).strip(" .\"'«»“”")
    at = [i for i, x in enumerate(lines) if p and p in fold(x)]
    near = [proof, *(lines[i] for i in at)] + ([x for i in at for x in lines[i + 1:i + 3]] if at and p in {fold(h) for h in now["headings"]} and not oracles.main_list(now) else [])
    empty = next((x for x in near if len(x) < 160 and NOTHING.search(fold(x))), "")
    return said("empty", False, f"the page says \"{empty[:80]}\"", line=empty) if empty else None


def judge(title: str, first: dict, trail: list[dict], now: dict, proof: str) -> list[dict]:
    """Every check that belongs to this goal, with what it saw."""
    if not trail:
        return [said("opened", False, "nothing has been done yet")]
    broken = (now["signals"].get("main_status") or 200) >= 400 if now.get("signals") else False
    if (broken or now["headings"] and BROKEN.search(fold(now["headings"][0]))) and not WANTS_NOTHING.search(fold(title)):
        return [said("broken", False, "this is an error page")]
    k = kind(title)
    if k == "bag" and not is_bag(now) and any(accepted(s) and confirmed(s) for s in trail):
        k = "pay"  # bought to the end: the bag is gone, the confirmation is there
    if k == "sign_in":
        out = check_sign_in(first, now)
    elif k == "pay":
        out = check_pay(trail)
    elif k == "take":
        out = check_take(trail)
    elif k == "code":
        out = check_code(trail, now)
    elif k == "bag":
        out = check_bag(title, trail, now)
    elif k == "seek":
        out = check_seek(trail, now) or check_read(first, now)
    else:
        out = check_send(trail, now) if k == "send" else check_read(first, now)
    if k not in ("pay", "take") and not any(c["ok"] is False for c in out) and (none := says_nothing(title, proof, now)):
        out.append(none)
    return out


def reached(checks: list[dict]) -> bool:
    return any(c["ok"] for c in checks) and all(c["ok"] is not False for c in checks)


def why_not(checks: list[dict]) -> str:
    return next((c["say"] for c in checks if c["ok"] is False), next((c["say"] for c in checks if c["ok"] is None), "nothing on the page shows it"))
