"""What can be tested on a page, what is off limits, and which data goes into forms. The model only picks from here."""

from __future__ import annotations

import re
from collections.abc import Collection
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlsplit

from ..checks import parse_money
from ..planner import SENSITIVE_FIELD, synthetic_value
from ..scope import Target, looks_destructive, same_origin
from . import flows, inputs, outcomes, rules
from .oracles import NEXT, day_column, fold, main_list, next_control, price_of, tile_number

SEARCH = re.compile(r"search|find|بحث|ابحث|^q$", re.I)
SORT = re.compile(r"sort|order by|arrange|ترتيب|رتب", re.I)
DIRECTION = re.compile(r"low|high|newest|oldest|latest|a ?[-–] ?z|z ?[-–] ?a|asc|desc|الاقل|الأقل|الاعلى|الأعلى|الاحدث|الأحدث|الاقدم|الأقدم", re.I)
SAVES = re.compile(r"^(save|update|create|apply changes)\b|^(حفظ|تحديث|إنشاء)", re.I)
SIFTS = re.compile(r"^(apply|filter|show|go|refresh|view|update list)\b|^(تطبيق|تصفية|عرض|فلتر)", re.I)
SIGN_OUT = re.compile(r"^(sign|log) ?(out|off)$|^(تسجيل الخروج|خروج)$", re.I)
LOGIN_LINK = re.compile(r"^(sign ?in|log ?in|my account|account|دخول|تسجيل الدخول|حسابي)$", re.I)
SKIP_FILE = re.compile(r"\.(pdf|csv|xlsx?|zip|docx?|png|jpe?g|svg|xml|json|txt)$", re.I)
COUPON = re.compile(r"coupon|promo|discount|voucher|gift code|كوبون|كود الخصم|قسيمة", re.I)
CARD = re.compile(r"card|cc-|cvv|cvc|expir|\bexp\b|بطاقة", re.I)
LOW, HIGH = re.compile(r"min|from|low|من|الأدنى", re.I), re.compile(r"max|to\b|high|up to|إلى|الأقصى", re.I)
AGREE = re.compile(r"agree|terms|accept|newsletter|remember|أوافق|الشروط|تذكرني", re.I)
PASSWORD = "Test-Pass-4821"  # for accounts invented during a test on a local copy, never a real one


LIST_PARAMS = {"lang", "page", "p", "sort", "dir", "order", "direction", "per_page"}  # the same page, shown in another way
FILE_LINK = re.compile(r"\b(export|download)\b|\bcsv\b|تصدير|تنزيل", re.I)


def is_file(e: dict) -> bool:
    """A link that gives a file and not a page."""
    href = e.get("href") or ""
    return e["role"] == "link" and href.startswith("http") and bool(SKIP_FILE.search(urlsplit(href).path) or FILE_LINK.search(re.sub(r"[/_-]", " ", urlsplit(href).path)))


def words(e: dict) -> str:
    return " ".join([e["name"], e.get("placeholder") or "", e.get("field_name") or ""])


def is_coupon(f: dict, button: str) -> bool:
    """The field for a discount code. Many shops call it "Code" and say the rest on the button beside it."""
    return bool(COUPON.search(words(f)) or (f["role"] == "field" and re.fullmatch(r"(?:the |your |enter )?code|(?:ال)?(?:كود|رمز)", f["name"].strip(), re.I)
                                            and re.match(r"(?:apply|redeem|use)\b|تطبيق|طبق|استخدم", button.strip(), re.I)))


def parent(url: str) -> str:
    return urlsplit(url).path.rstrip("/").rpartition("/")[0]


def template(url: str, kinds: Collection[str] = ()) -> str:
    """Addresses of the same kind of page: /orders/12 and /orders/57 are one template.
    `kinds`: folders whose pages turned out to be alike, such as /product/red-mug and /product/lamp."""
    p = urlsplit(url)
    path = "/".join("#" if re.search(r"\d", x) and not re.fullmatch(r"v\d", x) else x for x in p.path.rstrip("/").split("/")) or "/"
    if parent(url) and parent(url) in kinds:
        path = path.rpartition("/")[0] + "/#"
    names = ",".join(sorted({k for k, _ in parse_qsl(p.query) if k not in LIST_PARAMS}))
    route = p.fragment if p.fragment.startswith(("/", "!")) else ""
    route = "/".join("#" if re.search(r"\d", x) else x for x in route.split("/"))
    return path + ("?" + names if names else "") + ("#" + route if route else "")


def shape(obs: dict) -> set[str]:
    """The controls of a page without its menus and choices, and where its links with data lead: what makes two pages the same kind."""
    links = {f"link|{p.path.count('/')}|{p.path.split('/')[1]}|{','.join(sorted(k for k, _ in parse_qsl(p.query)))}" for e in obs["elements"]
             if e["role"] == "link" and not e["nav"] and (e.get("href") or "").startswith("http") for p in [urlsplit(e["href"])] if p.query and p.path.count("/")}
    return links | {f"{e['role']}|{fold(re.sub(r'[0-9]+', '#', e['name']))}" for e in obs["elements"] if e["name"] and not e["nav"] and e["role"] != "link" and e["type"] != "radio"}


def page_key(obs: dict, kinds: Collection[str] = ()) -> str:
    head = next(iter(obs.get("headings", [])), "")
    # One address can hold several screens (single-page apps, dialogs); a heading with an entry's name is the same screen.
    return template(obs["url"], kinds) + (f"|{fold(obs['modal'])[:40]}" if obs.get("modal") else "") + \
        (f"|{fold(re.sub(r'[0-9٠-٩#]+', '', head))[:40]}" if "#" not in template(obs["url"], kinds) else "")


def off_limits(e: dict, target: Target) -> str | None:
    """Why this control may not be used, or None. Applied to every action, whoever asked for it."""
    href = e.get("href") or ""
    if href and not href.startswith(("http:", "https:", "javascript:")):
        return "opens another program"
    if href.startswith("http") and not same_origin(href, target):
        return "leaves the site"
    if looks_destructive(e["name"], href):
        return "looks destructive"
    if e.get("disabled"):
        return "disabled"
    if e.get("type") == "file" or is_file(e):
        return "file"
    return None


def fields_of(obs: dict, group: int | None) -> list[dict]:
    return [e for e in obs["elements"] if group is not None and e["group"] == group and e["role"] in ("field", "select", "checkbox", "radio", "switch")]


def submit_of(obs: dict, group: int | None) -> dict | None:
    btn = [e for e in obs["elements"] if group is not None and e["group"] == group and e["role"] in ("button", "clickable")]
    return next((b for b in btn if b.get("submit")), btn[-1] if btn else None)


def options(obs: dict, target: Target, lab: bool) -> list[dict]:
    """Every test the browser can run on this page, with a short id. Nothing on this list leaves the site or deletes."""
    out: list[dict] = []
    used: set[str] = set()

    def add(type_: str, el: dict, label: str, **more) -> None:
        out.append({"id": f"T{len(out) + 1}", "type": type_, "el": el, "label": label, **more})
        used.add(el["selector"])

    els = [e for e in obs["elements"] if not off_limits(e, target)]
    lst = main_list(obs)
    for e in els:
        if e["role"] == "field" and (e["type"] == "search" or SEARCH.search(words(e))) and len(fields_of(obs, e["group"])) <= 4:
            add("search", e, f"search with the field \"{e['name']}\"")
    big = {e["group"] for e in els if e["type"] in ("password", "email", "tel", "date") or e["tag"] == "textarea"
           or (e["role"] in ("button", "clickable") and SAVES.search(e["name"]))}  # a form to fill in, not the filters of a list
    big -= {e["group"] for e in els if e["type"] == "search"}
    if lst:  # days above a list, sent with a button such as "Apply": these choose what is listed
        heavy = {e["group"] for e in els if e["type"] in ("password", "email", "tel") or e["tag"] == "textarea"}
        big -= {g for g in big - heavy if (b := submit_of(obs, g)) and not SAVES.search(b["name"]) and (b.get("asks") or SIFTS.search(b["name"]))}
    for e in els:
        opts = [o["text"] for o in e.get("options") or []]
        if e["role"] == "select" and e["group"] not in big and (SORT.search(words(e)) or sum(bool(DIRECTION.search(o)) for o in opts) >= 2):
            add("sort", e, f"sort with \"{e['name']}\" ({', '.join(opts[:6])})", options=e["options"])
    for e in els:
        if e["role"] == "select" and e["selector"] not in used and e["group"] not in big and lst and len(e["options"]) > 1 and not e.get("posts"):
            add("filter", e, f"filter the list with \"{e['name']}\" ({', '.join(o['text'] for o in e['options'][:8])})", options=e["options"])
    money = [e for e in els if e["role"] == "field" and e["selector"] not in used and e["group"] not in big and re.search(r"price|سعر|min|max", words(e), re.I)]
    if lst and any(price_of(i) is not None for i in lst["items"]):
        lo, hi = next((e for e in money if LOW.search(words(e))), None), next((e for e in money if HIGH.search(words(e))), None)
        if lo or hi:
            add("range", lo or hi, "filter the list by a price range", lo=lo, hi=hi)
            add("range", lo or hi, "filter the list by prices with cents", lo=lo, hi=hi, cents=True)
            add("range", lo or hi, "filter the list by a price that nothing has", lo=lo, hi=hi, none=True)
            used |= {e["selector"] for e in (lo, hi) if e}
    for g in dict.fromkeys(e["group"] for e in els if e["type"] == "date" and e["group"] is not None and e["group"] not in big) if lst else []:
        days = [e for e in els if e["group"] == g and e["type"] == "date"]
        lo = next((e for e in days if outcomes.START.search(e["name"]) or re.search(r"after|since|بعد|منذ", e["name"], re.I)), None)
        hi = next((e for e in reversed(days) if e is not lo and (outcomes.END.search(e["name"]) or re.search(r"up to|before|حتى|قبل", e["name"], re.I))), None)
        if (lo or hi) and any(day_column(lst, e["name"]) is not None for e in (lo, hi) if e):
            add("days", lo or hi, "filter the list by days, the first and the last day included", lo=lo, hi=hi)
            add("days", lo or hi, "filter the list by a longer time, and compare what is below it", lo=lo, hi=hi, wide=True)
            used |= {e["selector"] for e in days} | {e["selector"] for e in els if e["group"] == g and e.get("submit")}
    if lst and lst["kind"] == "table":
        clean = lambda h: fold(re.sub(r"[▲▼↑↓⇅↕]", "", h))  # noqa: E731
        heads = [clean(h) for h in lst["headers"] if h]
        for e in els:
            if e["role"] in ("clickable", "button", "link") and clean(e["name"]) in heads and e["selector"] not in used:
                add("column", e, f"sort the table by its column \"{e['name']}\"")
    for e in els:
        if e["role"] == "link" and "?" in (e.get("href") or "") and tile_number(e["name"], obs.get("lines", [])) is not None and sum(o["type"] == "tile" for o in out) < 4:
            add("tile", e, f"compare the number on \"{e['name'][:60]}\" with the list it opens")
    if nxt := next_control(obs):
        if not off_limits(nxt, target):
            add("pages", nxt, "go through the pages of the list")
    for g in dict.fromkeys(e["group"] for e in els if e["group"] is not None):
        fields = [f for f in fields_of(obs, g) if f["selector"] not in used]
        btn = submit_of(obs, g)
        if lab and btn and btn["role"] == "button" and not off_limits(btn, target) and any(f["type"] == "checkbox" and not AGREE.search(words(f)) for f in fields) and not any(f["role"] == "field" for f in fields):
            add("untick", btn, f"tick a choice, send \"{btn['name']}\", then go back and take it out", group=g)
            used.discard(btn["selector"])
            if sum(f["type"] == "checkbox" and not AGREE.search(words(f)) for f in fields) >= 3:
                add("marks", btn, f"tick one more, send \"{btn['name']}\", and see whether the earlier ticks are still there", group=g)
                used.discard(btn["selector"])
        if not fields or not btn or btn["selector"] in used or off_limits(btn, target) or not any(f["role"] in ("field", "select", "radio") for f in fields):
            continue
        if any(o["type"] in ("search", "filter", "range", "sort", "days") and o["el"]["group"] == g for o in out):
            continue
        used.add(btn["selector"])
        if not lab:  # a live site is read, its forms are not sent
            used |= {e["selector"] for e in els if e["group"] == g and e.get("submit")}
            continue
        names = ", ".join(f["name"] for f in fields[:7])
        add("form", btn, f"fill in and send the form \"{btn['name']}\" ({names}) with good data", group=g)
        for f in fields:
            most = outcomes.limit_of(f, obs) if f["role"] == "field" else None
            if most and not (parse_money(f["max"] or "") or 10**9) <= most:
                add("bad", btn, f"send the form \"{btn['name']}\" with more than the {most} the page allows in \"{f['name']}\"", group=g, field=f, bad=str(most + 1), why=f"more than {most}", limit=most)
            elif (n := flows.left(f, obs)) is not None and not (parse_money(f["max"] or "") or 10**9) <= n:
                more = str(n + 1) if f["role"] == "field" else next((o["value"] for o in f["options"] if o["text"].strip() == str(n + 1)), None)
                if more is not None and not any(o["type"] == "bad" and o.get("stock") and o["group"] == g for o in out):
                    add("bad", btn, f"send the form \"{btn['name']}\" with {n + 1} in \"{f['name']}\", of which {n} are left", group=g, field=f, bad=more, why=f"{n + 1} when {n} are left", limit=n, stock=True)
            if (due := outcomes.owed(f, btn["name"], obs)) is not None:
                add("bad", btn, f"send the form \"{btn['name']}\" with more than the {due} that is open in \"{f['name']}\"", group=g, field=f, bad=f"{due + 1:f}", why=f"more than {due}", limit=str(due), owed=True)
            if inputs.is_money(f) and f["type"] != "number" and not any(o["type"] == "bad" and o["group"] == g and o.get("may") for o in out):
                add("bad", btn, f"send the form \"{btn['name']}\" with an amount written as 1,200.50 in \"{f['name']}\"", group=g, field=f, bad="1,200.50", why="1,200.50", may=True)
        if (pair := flows.ends(fields)) and (values := flows.reversed_ends(*pair)):
            add("bad", btn, f"send the form \"{btn['name']}\" with \"{pair[0]['name']}\" above \"{pair[1]['name']}\"", group=g, field=pair[1], bad=values[1], why=f"{values[1]} below {values[0]}", other=pair[0], other_value=values[0])
        if phone := next((f for f in fields if f["type"] == "tel" or (f["type"] in ("text", "") and re.search(r"phone|mobile|الهاتف|الجوال|المحمول", words(f), re.I))), None):  # as an Arabic keyboard types it: taken or refused, but no failure
            digits = str(synthetic(phone, True)).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
            add("bad", btn, f"send the form \"{btn['name']}\" with Arabic digits in \"{phone['name']}\"", group=g, field=phone, bad=digits, why="a number in Arabic digits", may=True)
            if short := inputs.too_few_digits(phone):
                add("bad", btn, f"send the form \"{btn['name']}\" with a number of {len(short)} digits in \"{phone['name']}\"", group=g, field=phone, bad=short, why=f"a number of {len(short)} digits")
        for r in [*rules.tests(fields), *rules.needed_choices(fields)][:4]:  # what the form itself asks for, in words
            add("bad", btn, f"send the form \"{btn['name']}\" with {r['why']} in \"{r['field']['name']}\"", group=g, **r)
        for f in fields:
            for bad in wrong_inputs(f):
                if sum(o["type"] == "bad" and o["group"] == g for o in out) < 5:
                    add("bad", btn, f"send the form \"{btn['name']}\" with {bad[0]} in \"{f['name']}\"", group=g, field=f, bad=bad[1], why=bad[0])
        for f in fields:  # "for example 978-0-306-40615-7": the site's own words
            if f["role"] == "field" and f["type"] in ("text", "") and not f["value"] and (m := inputs.EXAMPLE.search(f"{f.get('hint') or ''} {f.get('placeholder') or ''}")) and not CARD.search(words(f)) \
                    and sum(o["type"] == "example" and o["group"] == g for o in out) < 2 and len(text := (m[1] or m[2]).strip().rstrip(".")) >= 3:
                add("example", btn, f"send the form \"{btn['name']}\" with the example that stands beside \"{f['name']}\"", group=g, field=f, example=text)
        for box in [f for f in fields if f["tag"] == "textarea" and not f["value"]][:1]:
            for b in [e for e in els if e["group"] == g and e["role"] == "button" and not e.get("submit") and re.search(r"insert|template|snippet|text module|add (?:text|reply)|ادراج|ادرج|قالب", fold(e["name"]))][:2]:
                add("insert", b, f"type into \"{box['name']}\", then use \"{b['name']}\"", group=g, field=box)
        free = [f for f in fields if f["role"] == "field" and f["type"] in ("text", "textarea", "") and not f["value"] and not CARD.search(words(f) + " " + f["autocomplete"])]
        if len(free) >= 2 and not any(o["type"] == "bad" and o["group"] == g and o["bad"] == "" for o in out):  # a refusal, to see what the form does with the rest
            add("bad", btn, f"send the form \"{btn['name']}\" without \"{free[0]['name']}\"", group=g, field=free[0], bad="", why="nothing", trial=True)
        if len(fields) > 2 and any(f["type"] == "password" for f in fields):  # who has an account is not shown this form again
            for o in out:
                if o["type"] == "bad" and o["group"] == g:
                    o["signup"] = True
    seen: set[str] = set()
    for e in els:
        if len(out) >= 26:
            break
        if e["role"] in ("button", "clickable", "tab", "switch", "menuitem", "checkbox") and e["selector"] not in used and e["name"] \
                and not e.get("current") and not NEXT.match(e["name"]):
            shape = fold(re.sub(r"\d+", "#", e["name"]))
            if re.match(r"(actions|options|menu|more|edit|open|خيارات|إجراءات)\b.{8,}", shape):
                shape = " ".join(shape.split()[:2])  # the same menu beside every entry
            if shape in seen or (e["role"] == "checkbox" and e["group"] is not None and e["group"] in big):
                continue
            seen.add(shape)
            add("click", e, f"use \"{e['name'][:70]}\"")
    return out


def lettered(f: dict) -> bool:
    """A field for a person's own words, where Arabic or accented letters are normal. Not a user name or a code."""
    return f["role"] == "field" and f["type"] in ("text", "textarea", "") and not f["value"] and not re.search(r"user.?name|login|code|zip|post|كود|رمز|مستخدم", words(f), re.I) \
        and bool(f["tag"] == "textarea" or re.search(r"name|title|city|address|street|message|note|comment|subject|اسم|المدينه|المدينة|عنوان|رسال|ملاحظ", words(f), re.I))


def wrong_inputs(f: dict) -> list[tuple[str, str]]:
    bad = wrong_input(f)
    # A star tells people that the field is needed. Some forms show it and never check it.
    more = [("nothing", "")] if "*" in f["name"] and f["role"] == "field" and f["type"] != "password" and (not bad or bad[1]) else []
    return [*([bad] if bad else []), *more]


def wrong_input(f: dict) -> tuple[str, str] | None:
    w = words(f)
    if f["role"] != "field" or f["type"] in ("password",):
        return None
    if f["type"] == "email" or re.search(r"e-?mail|البريد", w, re.I):
        return "an address that is not an email", "qa.buyer-at-example"
    if f["type"] == "number" or (re.search(r"qty|quantity|amount|price|الكمية", w, re.I) or inputs.is_money(f)):
        return "a negative number", "-3"
    if re.search(r"birth|\bdob\b|الميلاد", w, re.I) and f["type"] in ("date", "text", ""):
        return "a date that is still to come", f"{date.today().year + 2}-01-15"
    if f["type"] == "tel" or re.search(r"phone|mobile|الهاتف|الجوال", w, re.I):
        return "letters instead of a phone number", "abcde"
    if f.get("required") or "*" in f["name"]:
        return "nothing", ""
    return None


def is_number(f: dict) -> bool:
    return bool(re.fullmatch(r"[1-9]\d{0,8}(?:\.\d{1,2})?", f["value"] or "")) and inputs.is_money(f)


def good_values(obs: dict, group: int, target_value: str = "", arabic: bool = False) -> list[tuple[dict, str]]:
    """(field, value) for one honest try. Prefilled forms get a few visible changes, so that saving can be checked."""
    out: list[tuple[dict, str]] = []
    changed = 0
    radios: set[str] = set()
    for f in fields_of(obs, group):
        if f.get("disabled") or f["type"] in ("file", "hidden"):
            continue
        w = words(f)
        if f["role"] == "select":
            opts = [o for o in f["options"] if o["value"] and not re.match(r"(choose|select|--|—|اختر)", fold(o["text"]))]
            other = [o for o in opts if fold(o["text"]) != fold(f["value"] or "")]
            want = next((o for o in opts if target_value and fold(target_value) == fold(o["text"])), None)
            pick = want or (other[0] if other and (not f["value"] or changed < 5) else None)
            if pick:
                changed += bool(f["value"])
                out.append((f, pick["value"]))
        elif f["type"] == "radio":
            if f["field_name"] not in radios:  # the last choice: a form that loses it falls back to the first
                same = [r for r in fields_of(obs, group) if r["field_name"] == f["field_name"] and not r.get("disabled")]
                want = next((r for r in same if target_value and fold(r["name"]) == fold(target_value)), same[-1])
                out += [] if want["checked"] else [(want, "true")]
            radios.add(f["field_name"])
        elif f["role"] in ("checkbox", "switch"):
            if not f["checked"] and (f["required"] or re.search(r"agree|terms|accept|أوافق|الشروط", w, re.I)):
                out.append((f, "true"))
        elif f["type"] == "password":
            out.append((f, PASSWORD))
        elif CARD.search(w + " " + f["autocomplete"]):
            out.append((f, "123" if re.search(r"cvv|cvc|security", w, re.I) else "12/30" if re.search(r"exp|انتهاء", w, re.I)
                        else "Layla Hassan" if re.search(r"name|اسم", w, re.I) else "4242424242424242"))  # the public test card
        elif f["value"]:
            if changed >= 12 or f["type"] == "email" or re.search(r"e-?mail|البريد", w, re.I):
                continue
            changed += 1
            v = parse_money(f["value"]) if f["type"] == "number" or is_number(f) else None  # a price of 865,000 becomes 865,001, not 12.50
            if v is not None:
                hi = parse_money(f["max"]) if f["max"] else None
                out.append((f, str(v + 1 if hi is None or v + 1 <= hi else v - 1)))
            else:
                text = str((inputs.is_phone(f) and inputs.same_kind(f["value"])) or synthetic(f, arabic))[:60]
                out.append((f, text if fold(text) != fold(f["value"]) else _another(f, text)))
        else:
            out.append((f, str(synthetic(f, arabic))))
    alike: dict[tuple[str, str], int] = {}  # "Answer 1", "Answer 2": a list wants different entries
    for i, (f, v) in enumerate(out):
        if f["role"] == "field" and f["type"] in ("text", "") and not inputs.is_phone(f) and re.search(r"[^\W\d_]", v) and re.search(r"\d", f["name"]):
            key = re.sub(r"\d+", "#", fold(f["name"])), fold(v)
            alike[key] = alike.get(key, 0) + 1
            if alike[key] > 1 and "@" not in v:
                out[i] = f, f"{v} {alike[key]}"
    hours = [i for i, (f, _) in enumerate(out) if f["type"] == "time" and not f["value"]]  # coming back is later than leaving
    for n, i in enumerate(hours[1:], 1):
        out[i] = (out[i][0], f"{min(10 + n, 23)}:30")
    if pair := outcomes.span([f for f, _ in out]):  # a stay ends after it begins
        first = next(v for f, v in out if f is pair[0])
        out = [(f, days_after(first, 3) if f is pair[1] else v) for f, v in out]
    text = [i for i, (f, _) in enumerate(out) if f["role"] == "field" and f["type"] in ("text", "", "textarea") and not CARD.search(words(f))]
    if target_value and len(text) == 1:
        out[text[0]] = (out[text[0]][0], target_value)
    return out


def days_after(day: str, n: int) -> str:
    try:
        return str(date.fromisoformat(day) + timedelta(n))
    except ValueError:
        return day


def _another(f: dict, text: str) -> str:
    """A second valid value of the same kind, when the field already holds the first."""
    if f["type"] == "date" and (m := re.fullmatch(r"(\d{4}-\d\d-)(\d\d)", text)):
        return m[1] + ("16" if m[2] != "16" else "17")
    if (f["type"] == "tel" or re.search(r"phone|mobile|الهاتف|الجوال", words(f), re.I)) and text[-1:].isdigit():
        return text[:-1] + str((int(text[-1]) + 1) % 10)
    return text + " 2"


def synthetic(f: dict, arabic: bool) -> str:
    if f["type"] == "date" and re.search(r"birth|\bdob\b|الميلاد", words(f), re.I):
        return "1990-05-14"
    if own := inputs.first_value(f):  # the field itself says what it takes
        return own
    v = synthetic_value({"tag": f["tag"], "type": f["type"], "name": f["field_name"], "id": "", "label": f["name"],
                         "placeholder": f["placeholder"], "autocomplete": f["autocomplete"], "min": f["min"], "max": f["max"]}, arabic=arabic)
    return "" if v is None else str(v)


def find(want: dict, obs: dict) -> dict | None:
    """The same control on a page that was opened again."""
    same = [e for e in obs["elements"] if e["role"] == want["role"] and fold(e["name"]) == fold(want["name"])]
    return next((e for e in same if e["selector"] == want["selector"]), None) or (same[0] if same else None) \
        or next((e for e in obs["elements"] if e["selector"] == want["selector"] and e["role"] == want["role"] and want["role"] in ("field", "select")), None)
