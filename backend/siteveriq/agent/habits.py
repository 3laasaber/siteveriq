"""What people take for granted on any site: a list sorts in both directions, a field that was emptied stays empty, a comma in a number
is no thousands sign, a page that moves can be stopped. Nothing here knows a particular site, and nothing asks a model.

The first part only reads an observation. The second part, `Habits`, does something in the browser first; each test is run again in
a new session before it counts, like all the others.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from datetime import date
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

from ..checks import ARABIC_DIGITS
from . import flows, inputs, oracles
from .oracles import EMAIL, MONTHS, added_lines, amounts, dates, fold, main_list, suspect

_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
LATE = re.compile(r"\b(?:overdue|past due|too late)\b|متاخره?\b|فات موعده?ا?")
MANY_TO = re.compile(r"^(?:to|cc|an|à|para|recipients?|sent to|الي|المستلمون|المرسل اليهم)\b")
WORKS_HERE = re.compile(r"teach|staff|admin|manag|clerk|agent|lead|represent|dispatch|librar|editor|owner|support|assist|seller|host|employ|موظف|مدير|معلم|وكيل|مشرف")
STOPS = re.compile(r"\b(?:pause|stop|halt|hold)\b|[⏸⏹]|ايقاف|اوقف|وقف|توقف")
MORE = re.compile(r"^(?:show|view|see|load|display|open)\b.*\b(?:all|more|rest|\d+)\b|^(?:all|more)\b|^(?:عرض|اظهر|اظهار|شاهد).*(?:الكل|كل|المزيد|جميع)|^المزيد")
SWAPS = re.compile(r"\b(?:swap|exchange|reverse|flip|switch (?:sender|from|places|direction|address\w*))\b|تبديل|عكس|بدل بين")
TAKES_IN = re.compile(r"\bimport|\bupload|\bread in|استيراد|رفع")
TAKEN_IN = re.compile(r"(\d{1,4}) (?:new )?[^\W\d_]{3,20} (?:(?:was|were|has been|have been) )?(?:successfully )?(?:imported|added|created|read|taken over)\b|(?:imported|added|created):? (\d{1,4})\b|(?:استيراد|اضافه) (\d{1,4})")
WORKS_OUT = re.compile(r"\b(?:price|quote|calculat\w*|work (?:it )?out|estimate|cost|convert|check)\b|السعر|احسب|حساب|التكلفه|تحويل")
UNITS = (("kg|kilograms?|kilos?|كيلوغرام|كجم|كغ", "lbs?|pounds?|رطل"), ("cm|centimet(?:er|re)s?|سم", "in|inch(?:es)?|بوصه"), ("km|kilomet(?:er|re)s?|كم", "mi|miles?|ميل"),
         ("m|met(?:er|re)s?|متر", "ft|feet|foot|قدم"), ("m2|m²|square met(?:er|re)s?|متر مربع", "sq ?ft|ft²|square feet"), ("°?c|celsius", "°?f|fahrenheit"), ("l|lit(?:er|re)s?|لتر", "gal|gallons?"))
FAILED = re.compile(r"\b(?:could ?n[o']t|cannot|can't|was ?n[o']t|not) (?:be )?(?:sent|saved|stored|added|created|booked|processed|submitted|completed)\b|\bfailed\b|something went wrong|try (?:it )?again|an error (?:occurred|happened)|تعذر|فشل|لم (?:يتم|نتمكن|يصل|يحفظ|يرسل)|حدث خطا|حاولوا? مره اخري")
UNNAMED = re.compile(r"\b(?:hide|don'?t show|do not show|not show|without)\b.{0,20}\bname\b|\bstay anonymous\b|\banonymous(?:ly)?\b|(?:لا تظهروا?|اخفاء|اخف|بدون) .{0,12}اسمي?|مجهول")
RECORD = re.compile(r"^(.*?/)([^/]*\d[^/]*)(/(?:edit|change|update))?/?$")
OPTIONAL = re.compile(r"\boptional\b|اختياري")
WRITES = ("POST", "PUT", "PATCH", "DELETE")


# ---------- reading ----------
def month_of(text: str) -> tuple[int, int] | None:
    """"November 2026" or "2026-11", and nothing else."""
    t = fold(text)
    if m := re.fullmatch(rf"({_MONTH}),? (20\d\d)", t):
        return int(m[2]), MONTHS[m[1]]
    if m := re.fullmatch(r"(20\d\d)[-/](\d\d?)|(\d\d?)/(20\d\d)", t):
        y, n = int(m[1] or m[4]), int(m[2] or m[3])
        return (y, n) if 1 <= n <= 12 else None
    return None


def check_month(chosen: str, after: dict) -> list[dict]:
    """A list that is filtered by a month, and an entry whose only date is in another one."""
    want, lst = month_of(chosen), main_list(after)
    if not want or not lst:
        return []
    when = [{(y, m) for y, m, _ in dates(i)} for i in lst["items"]]
    if not when or any(len(w) != 1 for w in when):
        return []
    wrong = [i for i, w in zip(lst["items"], when) if want not in w]
    return [suspect("agent_filter_wrong", "high", {"filter": chosen, "wrong": wrong[0][:90], "count": len(wrong)}, f"Only entries of '{chosen}' should be listed.",
                    f"{len(wrong)} listed entries are from another month.", wrong[0][:120])] if wrong else []


def check_kept(first: dict, chosen: str, second: dict, then: str, after: dict) -> list[dict]:
    """Two lists to choose from, one after the other: the second choice must not undo the first."""
    now = {e["selector"]: fold(str(e.get("value") or "")) for e in after["elements"] if e["role"] == "select"}
    a, b = now.get(first["selector"]), now.get(second["selector"])
    if a is None or b != fold(then) or a == fold(chosen) or fold(chosen) not in {fold(o["text"]) for o in next(e for e in after["elements"] if e["selector"] == first["selector"])["options"]}:
        return []
    was = next(e["value"] for e in after["elements"] if e["selector"] == first["selector"])
    return [suspect("agent_choice_reset", "high", {"field": first["name"][:60], "chosen": chosen[:60], "other": second["name"][:60], "now": str(was)[:60]},
                    f"'{first['name'][:60]}' stays at '{chosen[:60]}'.", f"After a choice under '{second['name'][:60]}' it stands at '{str(was)[:60]}' again.", "")]


def check_late(obs: dict, today: date) -> list[dict]:
    """Something that is due today is not late yet."""
    now = (today.year, today.month, today.day)
    for item in [i for c in obs.get("collections", []) for i in c["items"]]:
        if LATE.search(fold(item)) and dates(item) == {now} and not re.search(r"\d{1,2}:\d\d", item):
            return [suspect("agent_late_early", "medium", {"entry": item[:90]}, "What is due today has time until the end of the day.", f"It is marked as late on the day itself: {item[:90]}", item[:60])]
    return []


def check_addresses(obs: dict, role: str) -> list[dict]:
    """A message that names everybody who got it, with their addresses. For those who work there that can be right."""
    if WORKS_HERE.search(fold(role)):
        return []
    own = {fold(str(e.get("value") or "")) for e in obs.get("elements", [])}
    for line in obs.get("lines", []):
        found = {m.lower() for m in EMAIL.findall(line)} - own
        if len(found) >= 3 and MANY_TO.search(fold(line)):
            return [suspect("agent_addresses_shown", "high", {"count": len(found)}, "Only the group is named, not the address of each person in it.", f"One line shows {len(found)} email addresses of other people.", "")]
    return []


def check_mirrored(obs: dict) -> list[dict]:
    """Steps in a row that run against the direction of reading."""
    for m in obs.get("mirrored") or []:
        return [suspect("agent_steps_mirrored", "medium", {"first": m["first"], "last": m["last"]}, f"The row begins with '{m['first']}' where reading begins.", f"'{m['last']}' stands there, and '{m['first']}' at the other end.", m["first"])]
    return []


def check_jumps(obs: dict) -> list[dict]:
    """The Tab key goes back and forth between two parts of a form."""
    for j in obs.get("jumps") or []:
        return [suspect("agent_tab_jumps", "medium", {"first": j["first"], "second": j["second"]}, "The Tab key goes through one part of the form and then through the next.",
                        f"After '{j['first']}' it jumps to '{j['second']}' in another part, and back again.", "")]
    return []


def clock(text: str) -> list[int]:
    """The times of day in a sentence, in minutes: 8:15, 8:15 pm, 20:15."""
    out = []
    for h, m, half in re.findall(r"(?<![\d:.])(\d{1,2}):(\d\d)(?![\d:])(?:\s*(am|pm|صباحا|مساء|ص|م)\b)?", fold(text)):
        h = int(h) % 12 + (12 if half in ("pm", "مساء", "م") else 0) if half else int(h)
        if h < 24 and int(m) < 60:
            out.append(h * 60 + int(m))
    return out


def times_of(obs: dict) -> list[tuple[int, str]]:
    """Times in running text. Lists of appointments and what changes by the minute are left out."""
    inside = {fold(i) for c in obs.get("collections", []) if c["kind"] == "table" for i in c["items"]}
    return [(n, line) for line in obs.get("lines", []) if len(line.split()) >= 5 and not dates(line) and fold(line) not in inside for n in clock(line)]


def tongue(obs: dict) -> str:
    """The language most of the page is written in, whatever the page declares."""
    said = (obs.get("lang") or "")[:2]
    text = " ".join(x for x in obs.get("lines", []) if len(x.split()) >= 5)
    if len(re.findall(r"[\u0600-\u06ff]", text)) > len(re.findall(r"[a-zA-Z]", text)) / 2:
        return said if said in ("fa", "ur") else "ar"
    return "" if said in ("ar", "fa", "ur") else said


def check_times(obs: dict, seen: dict[str, tuple[str, list]]) -> list[dict]:
    """`seen`: page without its language -> (language, its times). Both versions of a page name the same times, but for one."""
    was, now = seen.get(flows.language_twin(obs["url"])), times_of(obs)
    if not was or was[0] == tongue(obs):
        return []
    here, there = sorted({n for n, _ in now}), sorted({n for n, _ in was[1]})
    mine, other = [n for n in here if n not in there], [n for n in there if n not in here]
    if len(now) != len(was[1]) and len(here) >= 3 and len(mine) == 1 and len(here) < len(there) and other:
        # A shorter version names fewer times, but each of them is in the longer one. The first that is missing here stands for the other.
        other = [next(n for n, _ in was[1] if n in other)]
    if len(mine) != 1 or len(other) != 1 or len(here) < 2 or abs(mine[0] - other[0]) % 720 == 0:  # twelve hours apart is another way of writing
        return []
    line, old = next(x for n, x in now if n == mine[0]), next(x for n, x in was[1] if n == other[0])
    return [suspect("agent_time_differs", "high", {"here": f"{mine[0] // 60}:{mine[0] % 60:02}", "there": f"{other[0] // 60}:{other[0] % 60:02}", "text": line[:120]},
                    "Both languages name the same time.", f"One language says '{old[:120]}', the other '{line[:120]}'.", line[:120])]


def check_partial_total(control: str, before: dict, after: dict) -> list[dict]:
    """"Show all 8" adds up again: the total was only that of the entries on the screen."""
    if not MORE.search(fold(control)) or after["url"] != before["url"]:
        return []
    size = lambda o: sum(c["count"] for c in o.get("collections", []))  # noqa: E731
    sums = lambda o: [(fold(n), v) for n, v, _ in amounts(o) if oracles.TOTAL.search(n)]  # noqa: E731
    a, b = sums(before), sums(after)
    if size(after) <= size(before) or len(a) != len(b) or [n for n, _ in a] != [n for n, _ in b]:
        return []
    moved = [(x, y) for (_, x), (_, y) in zip(a, b) if x != y]
    if len(moved) != 1 or moved[0][1] <= moved[0][0] or re.search(r"page|shown|visible|الصفحه|المعروض", " ".join(n for n, _ in a)):
        return []
    was, now = moved[0]
    return [suspect("agent_total_partial", "medium", {"control": control[:60], "was": f"{was:,}", "now": f"{now:,}"}, "A total counts all entries, whether they are shown or not.", f"It was {was:,} before '{control[:60]}' and {now:,} after it.", "")]


def column_of(label: str, lst: dict) -> int | None:
    bare = lambda h: fold(re.sub(r"[▲▼↑↓⇅↕]", "", h))  # noqa: E731
    heads = [bare(h) for h in lst.get("headers", [])]
    return heads.index(bare(label)) if lst["kind"] == "table" and bare(label) in heads else None


def order_in(obs: dict, label: str) -> str:
    """How the column stands now: "up", "down", or nothing when that cannot be told."""
    lst = main_list(obs)
    if not lst or (i := column_of(label, lst)) is None:
        return ""
    keys = [oracles._key(r[i]) for r in lst["cells"] if i < len(r) and r[i].strip() not in ("", "-", "–", "—")]
    values = [k[1] for k in keys]
    if len(values) < 3 or len({k[0] for k in keys}) != 1 or len(set(values)) < 3:
        return ""
    return "up" if oracles.ordered(values, False) else "down" if oracles.ordered(values, True) else ""


def unit_pair(field: dict) -> tuple[dict, dict] | None:
    """Two units of the same thing among the choices of a field: kilograms and pounds."""
    for a, b in UNITS:
        one, two = (next((o for o in field.get("options") or [] if re.search(rf"(?<!\w)(?:{x})(?!\w)", fold(o["text"]))), None) for x in (a, b))
        if one and two and one is not two:
            return one, two
    return None


def results(before: dict, after: dict) -> list[str]:
    """What a page says after a form was sent and did not say before, as far as it has a number in it."""
    old = {fold(x) for x in before.get("lines", [])}
    return [fold(x) for x in after.get("lines", []) if fold(x) not in old and re.search(r"\d", x)]


def bare_units(lines: list[str]) -> list[str]:
    return [re.sub(r"(?<!\w)(?:%s)(?!\w)" % "|".join(f"{a}|{b}" for a, b in UNITS), "", x) for x in lines]


def swap_pairs(fields: list[dict]) -> list[tuple[dict, dict]]:
    """Fields that stand in the form twice under the same name: the name of the sender and that of the recipient."""
    texts = [f for f in fields if f["role"] == "field" and f["type"] in ("text", "", "tel", "email", "search") and not f.get("disabled")]
    names = [fold(f["name"]) for f in texts]
    return [(texts[names.index(n)], texts[len(names) - 1 - names[::-1].index(n)]) for n in dict.fromkeys(names) if names.count(n) == 2]


def header_line(obs: dict) -> list[str] | None:
    """"name,company,email": the columns that a page with an import asks for."""
    for line in obs.get("lines", []):
        if m := re.search(r"(?<![\w,])([a-z][a-z_]{1,20}(?:[,;][a-z][a-z_]{1,20}){1,7})(?![\w,])", line):
            return re.split("[,;]", m[1])
    return None


def import_rows(columns: list[str], mark: str = "") -> list[str]:
    """Three rows. With another `mark` they are other people: a second try must not meet the first one's entries."""
    number = sum(map(ord, mark)) % 90 + 10
    def cell(c: str, n: int) -> str:
        return f"qa.row-{mark}{n}@example.test" if "mail" in c else f"0555 010 {number}{n}" if re.search("phone|tel|mobile", c) else str(n) if re.search("qty|quantity|amount|price|stock|number", c) \
            else f"{date.today().year}-06-1{n}" if "date" in c else f"IronEye {('One', 'Two', 'Three')[n - 1]} {mark}".strip()
    return [",".join(cell(c, n) for c in columns) for n in (1, 2, 3)]


def own_name(obs: dict, public: list[str]) -> str:
    """The name under which somebody is signed in: two or three words at the top that a visitor does not see."""
    known = {fold(x) for x in public}
    controls = {fold(e["name"]) for e in obs.get("elements", [])}
    lines = []
    for x in obs.get("lines", [])[:30]:  # the name can stand in one line with the links of the menu
        for c in sorted((e["name"].strip() for e in obs.get("elements", []) if e.get("nav") and e["name"].strip()), key=len, reverse=True):
            x = re.sub(rf"(?<!\w){re.escape(c)}(?!\w)", "\n", x)
        lines += x.split("\n")
    return next((x.strip() for x in lines if fold(x) not in known and fold(x) not in controls
                 and re.fullmatch(r"(?:[A-ZÀ-Ý][\w'’-]+|[\u0621-\u064a]{2,})(?: (?:[A-ZÀ-Ý][\w'’-]+|[\u0621-\u064a]{2,})){1,2}", x.strip())), "")


def read(obs: dict, role: str) -> list[dict]:
    """Everything that one look at a page shows."""
    return [*check_late(obs, date.today()), *check_addresses(obs, role), *check_mirrored(obs), *check_jumps(obs)]


def sent(act: dict) -> bool:
    return any(r["method"] in WRITES or r.get("type") == "document" for r in act.get("requests", []))


def took(act: dict) -> bool:
    return any(r["method"] in WRITES and (r["status"] or 500) < 400 for r in act.get("requests", []))


# ---------- what can be tried on a page ----------
def offers(obs: dict, groups: dict[int, list[dict]], submit, lab: bool) -> list[dict]:
    """Tests for this page. `groups`: the fields of each form; `submit`: gives the button of a form."""
    out: list[dict] = []
    add = lambda type_, el, label, **more: out.append({"id": "", "type": type_, "el": el, "label": label, **more})  # noqa: E731
    for e in obs["elements"]:
        if e["role"] == "button" and SWAPS.search(fold(e["name"])) and not e.get("submit") and e["group"] in groups and len(pairs := swap_pairs(groups[e["group"]])) >= 2:
            add("swap", e, f"fill in both sides and use \"{e['name'][:60]}\"", group=e["group"], names=[a["name"] for a, _ in pairs])
    if not lab:
        return out
    if obs.get("hidden_acts"):
        h = obs["hidden_acts"]
        add("hover", {"selector": h["row"], "role": "row", "name": h["names"][0], "nav": False, "group": None, "href": None, "type": ""}, f"reach \"{h['names'][0][:50]}\" without a mouse", names=h["names"])
    for g, fields in groups.items():
        btn = submit(g)
        if not btn or btn.get("disabled") or btn["nav"]:
            continue
        name = btn["name"][:60]
        numeric = [f for f in fields if f["role"] == "field" and f["type"] in ("text", "") and inputs.MEASURES.search(fold(f["name"]))]
        if WORKS_OUT.search(fold(name)):
            if f := next((f for f in numeric if re.search(r"comma|\d,\d(?!\d\d)|فاصله", fold(f.get("hint") or ""))), numeric[0] if numeric else None):
                add("comma", btn, f"send \"{name}\" with 2,5 in \"{f['name']}\"", group=g, field=f)
            for s in fields:
                if s["role"] == "select" and unit_pair(s) and any(inputs.MEASURES.search(fold(f["name"])) for f in fields if f["role"] == "field"):
                    add("unit", btn, f"send \"{name}\" in both units of \"{s['name']}\"", group=g, field=s)
                    break
        text = [f for f in fields if f["role"] == "field" and f["type"] in ("text", "", "textarea", "email", "tel")]
        asked = {k for k, _ in parse_qsl(urlsplit(obs["url"]).query, keep_blank_values=True)}  # opening this address again fills these fields again, whatever was saved
        if len([f for f in text if f["value"]]) >= 2 and (f := next((f for f in text[1:] if f["value"] and f["field_name"] not in asked and not f.get("required") and OPTIONAL.search(fold(f["name"] + " " + (f.get("hint") or "")))), None)):
            add("empty", btn, f"empty \"{f['name']}\" and use \"{name}\"", group=g, field=f)
        if f := next((f for f in fields if f["role"] == "field" and (f["type"] == "number" and f["min"] == "0" or f.get("mode") == "numeric" and f["type"] in ("text", "") and FROM_ZERO.search(fold(obs["text"]))) and f["field_name"] not in asked and f["value"] != "0"), None):
            if any(f2["value"] for f2 in fields if f2["role"] == "field" and f2["type"] == "number") or btn.get("posts"):
                add("zero", btn, f"enter 0 in \"{f['name']}\" and use \"{name}\"", group=g, field=f)
        area = next((f for f in fields if f["tag"] == "textarea"), None)
        if area and TAKES_IN.search(fold(name)) and header_line(obs):
            add("lines", btn, f"use \"{name}\" with three rows, without a line break at the end", group=g, field=area)
        if f := next((f for f in fields if f["type"] == "file" and not f.get("disabled") and re.search(r"jpe?g|image|photo|picture|صوره", fold(f"{f.get('accept') or ''} {f.get('hint') or ''} {f['name']}"))), None):
            add("upload", btn, f"send \"{name}\" with a photo called PHOTO.JPG", group=g, field=f)
        by_name: dict[str, list[dict]] = {}
        for f in fields:
            if f["type"] == "radio" and not f.get("disabled"):
                by_name.setdefault(f["field_name"], []).append(f)
        if same := next((v for v in by_name.values() if 2 <= len(v) <= 4), None):
            add("turn", btn, f"change the mind under \"{(same[0].get('legend') or same[0]['name'])[:60]}\" before \"{name}\"", group=g, radios=same)
        if (btn.get("posts") or any(f["tag"] == "textarea" for f in fields)) and any(f["tag"] == "textarea" or f["role"] == "field" and f["type"] in ("text", "") for f in fields) and not any(f["type"] == "password" for f in fields):
            add("stored", btn, f"send \"{name}\" and look whether the lists agree with the answer", group=g)
        if f := next((f for f in fields if f["type"] == "checkbox" and UNNAMED.search(fold(f["name"]))), None):
            add("unnamed", btn, f"use \"{name}\" with \"{f['name'][:60]}\" and look at it as a visitor", group=g, field=f)
        if RECORD.match(urlsplit(obs["url"]).path) and sum(bool(f["value"]) for f in text) >= 2:
            add("once", btn, f"change an entry with \"{name}\" and count the list again", group=g)
    return out


FROM_ZERO = re.compile(r"\b(?:from|between) 0 (?:to|and) \d|(?:من|بين) 0 (?:الي|و) ?\d")
RANK = {"swap": 44, "hover": 47, "comma": 44, "unit": 44, "empty": 46, "zero": 46, "lines": 44, "upload": 45, "turn": 43, "stored": 56, "unnamed": 45, "once": 52, "still": 47, "far": 41}


class Habits:
    """Tests that act. Mixed into AgentRun, which has the browser: go, look, do, put, good, call."""

    def said(self, before: dict, after: dict, act: dict, found: list, well: list[str] | tuple = (), unclear: bool = False):
        """`well` is what holds when nothing was found."""
        return self.outcome(before, after, act, found, [] if found else list(well), unclear=unclear)

    def plan_habits(self, obs: dict, place) -> None:
        from .actions import fields_of, off_limits, submit_of
        groups = {g: fields_of(obs, g) for g in dict.fromkeys(e["group"] for e in obs["elements"] if e["group"] is not None)}
        for o in offers(obs, {g: f for g, f in groups.items() if f}, lambda g: submit_of(obs, g), self.lab):
            if not off_limits(o["el"], self.target):
                self.add_test(o, place, RANK[o["type"]], by="coverage")
        path = urlsplit(obs["url"]).path
        if (obs.get("moving") or place.url == self.target.url) and path not in self.stood and len(self.stood) < 4:
            self.stood.add(path)
            self.add_test({"id": "", "type": "still", "el": {"selector": "", "role": "page", "name": "", "nav": False, "group": None, "href": None}, "label": "watch the page without touching it"}, place, RANK["still"], by="coverage")
        if main_list(obs) and not place.clicks and "?" not in place.url:
            self.list_pages.setdefault(self.role, {}).setdefault(path, place.url)

    def _again(self, t: dict) -> tuple[dict, dict | None]:
        from .actions import find
        obs, _ = self.go(t["place"])
        return obs, find(t["el"], obs)

    def _send(self, t: dict, over: dict[str, str], skip: tuple = (), photo: str = "", again: bool = True) -> tuple[dict, dict, dict] | None:
        """One honest try with some values replaced: (before, after, act)."""
        from .actions import find
        before, el = self._again(t)
        if el is None:
            return None
        values = [(f, v) for f, v in self.good(before, el) if f["selector"] not in over and f["selector"] not in skip]
        self._fill(values)
        for selector, v in over.items():
            if (f := next((e for e in before["elements"] if e["selector"] == selector), None)) is None:
                return None
            self.put(f, v)
        if photo and not ((f := find(t["field"], before)) and self.do("file", f, photo, label=f["name"]).get("ok")):
            return None
        el = find(t["el"], self.look()) or el
        act = self.do("click", el)
        after = self.look()
        if again and self._no(before, after, act, t):  # an earlier try may have taken these days: correct what the page names, once
            fix = inputs.repair(values, inputs.messages(before, after))
            if fix:
                self.learn(self.form_key(before, el), [f for f, _ in values], fix)
                return self._send(t, over, skip, photo, again=False)
        return before, after, act

    def _no(self, before: dict, after: dict, act: dict, t: dict) -> bool:
        from .actions import fields_of
        return oracles.refused(before, after, act, [f["name"] for f in fields_of(before, t.get("group"))])

    @property
    def public_all(self) -> list[str]:
        """What every visitor sees: menus, and the name of the site. A line on one kind of page only can be the very name that should be hidden."""
        kinds: dict[str, set[str]] = {}
        for url, lines in self.public_lines.items():
            kinds.setdefault(self.template(url).split("?")[0], set()).update(fold(x) for x in lines)
        seen = Counter(x for lines in kinds.values() for x in lines)
        return [x for x, n in seen.items() if n > 1 or len(kinds) < 3]

    # an entry of the last page
    def look_far(self, first: dict, last: dict, place) -> None:
        """What stands on the last page of a list can be found too, not only what stands on the first."""
        lst = main_list(last)
        field = next((e for e in first["elements"] if e["role"] == "field" and oracles.fold(e["name"]) and (e["type"] == "search" or re.search(r"\bsearch\b|\bfind\b|بحث|ابحث", fold(f"{e['name']} {e['placeholder']}")))), None)
        if not field or not lst or not lst["titles"] or lst["titles"][-1] in (main_list(first) or {}).get("titles", []):
            return
        word = next((w for w in re.findall(r"[^\W\d_]{4,}", lst["titles"][-1]) if fold(w) not in fold(first["text"])), "")
        if word:
            self.add_test({"id": "", "type": "far", "el": field, "label": f"search for an entry of the last page with \"{field['name'][:60]}\"", "word": word, "title": lst["titles"][-1][:80]}, place, RANK["far"], by="coverage")

    def _far(self, t: dict, el: dict, before: dict):
        t["value"] = t["word"]
        after, act = self._query(el, before, t["word"])
        lst = main_list(after)
        same = lst and main_list(before) and lst["items"] == main_list(before)["items"]
        # "0 messages with “Welcome”" repeats the word and finds nothing.
        said = [x for x in added_lines(before, after, 400) if not re.search(rf"[\"'“”«»„‘’]\s*{re.escape(fold(t['word']))}\s*[\"'“”«»„‘’]", fold(x)) and not re.match(r"(?:no|0|لا)\b", fold(x))]
        found = [suspect("agent_search_miss", "high", {"query": t["word"], "missing": t["title"], "count": (lst or {}).get("count", 0)}, f"'{t['title']}' is found by '{t['word']}'.", "It stands on the last page of the list, and the search does not find it.", "")] \
            if fold(t["word"]) not in fold(" ".join([*said, *(i for c in after.get("collections", []) for i in c["items"])])) and not same else []
        return self.said(before, after, act, found, [f"'{t['word']}' finds the entry of the last page."])

    # a page that moves by itself
    def _still(self, t: dict, el: dict, before: dict):
        bare = lambda o: [x for x in (re.sub(r"[\d٠-٩:.,%]+", "#", fold(x)) for x in o["lines"]) if re.search(r"[^\W\d_]{3}", x)]  # noqa: E731
        seen, moved = [before], []
        for _ in range(3):
            time.sleep(0 if self.meter.remaining_seconds < 20 else 3.2)
            seen.append(self.look())
            old = bare(seen[-2])
            if new := [x for x, b in zip(seen[-1]["lines"], [re.sub(r"[\d٠-٩:.,%]+", "#", fold(x)) for x in seen[-1]["lines"]]) if b not in old and re.search(r"[^\W\d_]{3}", b)]:
                moved.append(new[0])
        found = []
        if len(moved) >= 2 and seen[-1]["url"] == before["url"] and not any(STOPS.search(fold(e["name"])) for e in seen[-1]["elements"]):
            found = [suspect("agent_moves_alone", "medium", {"text": moved[-1][:100]}, "What moves by itself for more than five seconds can be stopped.", f"The text changed {len(moved)} times in ten seconds, and there is no button to stop it.", "")]
        return self.said(before, seen[-1], {"requests": [], "dialogs": [], "ok": True}, found, ["Nothing moved by itself, or it can be stopped."])

    # a table sorts in both directions
    def turned(self, t: dict, el: dict, after: dict) -> list[dict]:
        """The column was clicked once and now stands in order. More clicks must turn it round."""
        from .actions import find
        name = re.sub(r"\s*[▲▼↑↓⇅↕]\s*", "", el["name"])
        marked = lambda o: any(re.search(r"[▲▼↑↓]", h) for h in (main_list(o) or {}).get("headers", [])) or bool((main_list(o) or {}).get("sorted"))  # noqa: E731
        if not (way := order_in(after, name)) or not marked(after):
            return []
        now = after
        for _ in range(3):
            btn = find(el, now) or next((e for e in now["elements"] if e["role"] == el["role"] and fold(re.sub(r"[▲▼↑↓⇅↕]", "", e["name"])) == fold(name)), None)
            if btn is None:
                return []
            self.do("click", btn)
            now = self.look()
            if order_in(now, name) != way:  # turned round, or back to the order before
                if order_in(now, name):
                    return []
                continue
        return [suspect("agent_sort_one_way", "medium", {"order": name}, f"A second click on '{name}' turns the order round.", f"After four clicks the list still begins with '{(main_list(now)['titles'] or [''])[0][:60]}'.", "")]

    # the answer to half a word arrives last
    def typed_apart(self, t: dict, query: str, el: dict, after: dict, act: dict, corpus: list[str]) -> list[dict]:
        """Typed letter by letter, the list has entries that do not fit. Put in at once, it has not."""
        from .actions import find
        odd = lambda o, q: [x for x, full in zip((main_list(o) or {}).get("titles", []), (main_list(o) or {}).get("items", [])) if fold(q) not in fold(full)]  # noqa: E731
        asked = sum(r["method"] == "GET" and r.get("type") in ("fetch", "xhr") for r in act.get("requests", []))
        if asked >= 3 and not (main_list(after) or {}).get("count", 0) > 3:  # it asks at every letter: the answer to the first one, which fits many entries, may come last
            entries = [fold(c) for c in corpus]
            words = {fold(w) for c in corpus for w in re.findall(r"[^\W\d_]{3,}", c)} - {fold(query)}
            # Short, in few entries, its first letter in many: then the two answers differ most. A second word whose first letter
            # is in about half of them, because some lists load more when they are long, and that covers the mistake up.
            share = lambda x: sum(x in e for e in entries) / max(1, len(entries))  # noqa: E731
            short = sorted((w for w in words if len(w) in (3, 4) and share(w) < 0.4), key=lambda w: (len(w), w), reverse=True)
            picked = [max(short, key=lambda w: share(w[0]) - share(w)), min(short, key=lambda w: abs(share(w[0]) - 0.5))] if short else []
            for word in dict.fromkeys(picked):
                if f := find(t["el"], self.go(t["place"])[0]):
                    seen, _ = self._query(f, self.look(), word)
                    if odd(seen, word):
                        query, after = word, seen
                        break
        if len(query) < 3 or not (extra := odd(after, query)):
            return []
        before, _ = self.go(t["place"])
        if (f := find(t["el"], before)) is None:
            return []
        self.do("paste", f, query, label=f["name"])
        whole = self.look()
        names = lambda o: {fold(x) for x in (main_list(o) or {}).get("titles", [])}  # noqa: E731
        if odd(whole, query) or not names(whole) < names(after):
            return []
        return [suspect("agent_typing_race", "medium", {"query": query, "extra": extra[0][:80]}, f"The list shows what fits '{query}'.", f"Typed letter by letter it still shows '{extra[0][:80]}'; put in at once it does not.", "")]

    def _swap(self, t: dict, el: dict, before: dict):
        from .actions import fields_of, find
        pairs = swap_pairs(fields_of(before, el["group"]))
        value = lambda f, side, n: f"0555 01{side} 20{n}" if f["type"] == "tel" else f"qa.{side}{n}@example.test" if f["type"] == "email" else f"{side}{side}{n} {side}"  # noqa: E731
        want = {}
        for n, (a, b) in enumerate(pairs[:8]):
            for f, side in ((a, "1"), (b, "2")):
                self.put(f, value(f, side, n))
        filled = self.look()
        now = {e["selector"]: e.get("value") for e in filled["elements"]}
        if (btn := find(el, filled)) is None:
            return None
        act = self.do("click", btn)
        after = self.look()
        then = {e["selector"]: e.get("value") for e in after["elements"]}
        for a, b in pairs[:8]:
            if now.get(a["selector"]) and now.get(b["selector"]) and now[a["selector"]] != now[b["selector"]]:
                want[a["name"]] = (then.get(a["selector"]), then.get(b["selector"])) == (now[b["selector"]], now[a["selector"]])
        left = [k for k, ok in want.items() if not ok]
        found = [suspect("agent_swap_partial", "medium", {"control": el["name"][:60], "field": left[0]}, f"'{el['name'][:60]}' exchanges every field of the two sides.", f"'{left[0]}' stays where it was, while '{next(k for k, ok in want.items() if ok)}' moves.", "")] \
            if left and any(want.values()) else []
        return self.said(before, after, act, found, ["Both sides changed places."])

    def _hover(self, t: dict, el: dict, before: dict):
        hidden = before.get("hidden_acts")
        if not hidden:
            return None
        res = self.call({"cmd": "hidden_acts", "row": hidden["row"]})
        after = self.look()
        found = []
        if res.get("by_mouse") and not res.get("by_keyboard"):
            names = ", ".join(f"'{n[:40]}'" for n in hidden["names"][:3])
            found = [suspect("agent_hover_only", "medium", {"names": names}, "What can be done with an entry is there for the keyboard and on a phone too.", f"{names} appear only while the mouse is over the entry, and the Tab key does not reach them.", "")]
        return self.said(before, after, {"requests": [], "dialogs": [], "ok": True}, found, ["The actions can be reached without a mouse."])

    def _comma(self, t: dict, el: dict, before: dict):
        f, got = t["field"], {}
        for v in ("2.5", "2,5", "25"):
            out = self._send(t, {f["selector"]: v})
            if out is None:
                return None
            got[v] = (results(out[0], out[1]), self._no(out[0], out[1], out[2], t), out)
        plain, comma, ten = got["2.5"], got["2,5"], got["25"]
        found = []
        if plain[0] and not plain[1] and not comma[1] and comma[0] == ten[0] != plain[0]:
            found = [suspect("agent_comma_ignored", "high", {"field": f["name"], "entered": "2,5", "as": "25"}, "2,5 means two and a half, or the page asks for a point.", "The result is the same as for 25.", "")]
        t["value"] = "2,5"
        return self.said(*comma[2], found, ["2,5 gives what 2.5 gives, or it is refused."])

    def _unit(self, t: dict, el: dict, before: dict):
        from .actions import find
        f = find(t["field"], before)
        pair = f and unit_pair(f)
        if not pair:
            return None
        from .actions import fields_of
        much = next((x for x in fields_of(before, t.get("group")) if x["role"] == "field" and x["type"] in ("text", "", "number") and inputs.MEASURES.search(fold(x["name"])) and not inputs.IN_UNITS.search(fold(x["name"]))), None)
        outs = [self._send(t, {**({much["selector"]: "20"} if much else {}), f["selector"]: o["value"]}) for o in pair]
        if None in outs or any(self._no(*o, t) for o in outs):
            return None
        a, b = (bare_units(results(o[0], o[1])) for o in outs)
        t["value"] = pair[1]["text"]
        found = [suspect("agent_unit_ignored", "high", {"field": f["name"], "first": pair[0]["text"], "second": pair[1]["text"]}, "The same number in another unit is another amount.", f"'{pair[0]['text']}' and '{pair[1]['text']}' give the same result.", "")] \
            if a and a == b else []
        return self.said(*outs[1], found, ["Each unit has a result of its own."])

    def _emptied(self, t: dict, value: str, kind: str, params: dict, expected: str):
        """Save one field with this value and open the form again."""
        out = self._send(t, {t["field"]["selector"]: value}, skip=())
        if out is None:
            return None
        before, after, act = out
        if self._no(before, after, act, t) or not took(act):
            return self.said(before, after, act, [], ["The form was not taken, so this says nothing."], unclear=True)
        later, _ = self.go(t["place"])
        was = next((e for e in before["elements"] if e["selector"] == t["field"]["selector"]), {}).get("value")
        now = next((e for e in later["elements"] if e["selector"] == t["field"]["selector"]), {}).get("value")
        filled = any(e["value"] and e["type"] not in ("checkbox", "radio", "hidden", "submit", "button") for e in before["elements"]
                     if e["role"] in ("field", "select") and e["group"] == t["field"]["group"])
        bad = filled and now is not None and (now == was if value == "" else now == "" or (now == was and was != value))
        return self.said(before, later, act, [suspect(kind, "medium", {**params, "value": (was or "")[:60]}, expected, f"After saving, the field holds '{now}'.", "")] if bad and (value != "" or was) else [], ["The field holds what was entered."])

    def _empty(self, t: dict, el: dict, before: dict):
        name = t["field"]["name"]
        return self._emptied(t, "", "agent_empty_kept", {"field": name}, f"'{name}' is empty after it was emptied and saved.")

    def _zero(self, t: dict, el: dict, before: dict):
        name = t["field"]["name"]
        return self._emptied(t, "0", "agent_zero_lost", {"field": name}, f"'{name}' holds 0 after saving.")

    def _lines(self, t: dict, el: dict, before: dict):
        cols = header_line(before)
        if not cols:
            return None
        rows = import_rows(cols, uuid4().hex[:4].translate(str.maketrans("0123456789", "ghijklmnop")))
        out = self._send(t, {t["field"]["selector"]: "\n".join([",".join(cols), *rows])})
        if out is None:
            return None
        before, after, act = out
        new = "\n".join(fold(x) for x in added_lines(before, after, 20))
        m = TAKEN_IN.search(new.translate(ARABIC_DIGITS))
        n = int(next(x for x in m.groups() if x)) if m else None
        t["value"] = " / ".join(rows)
        # A row that the page names was left out for a reason that it gives.
        found = [suspect("agent_import_short", "high", {"sent": 3, "taken": n}, "Every row is taken, or the page names the ones it left out.", f"Three rows were sent, and the page says {n}.", "")] if n is not None and 0 < n < 3 and "ironeye" not in new else []
        return self.said(before, after, act, found, ["All rows were taken." if n == 3 else "The page does not say how many rows it took."])

    def _upload(self, t: dict, el: dict, before: dict):
        from .actions import find
        seen = {}
        for name in ("QA-PHOTO.JPG", "qa-photo.jpg"):
            out = self._send(t, {}, photo=name)
            if out is None:
                return None
            page, after, act = out
            seen[name] = (page, after, act)
            about = [x for x in added_lines(page, after, 20) if re.search(r"\b(?:files?|photo|image|pdf|jpe?g|png|format|type)\b|ملف|صوره|الصيغه", fold(x))]
            no = self._no(page, after, act, t) and bool(about)
            if name.isupper() and not no:
                return self.said(page, after, act, [], ["A photo with capital letters in its name is taken."])
            if not name.isupper() and not self._no(page, after, act, t):
                t["value"] = "QA-PHOTO.JPG"
                return self.said(*seen["QA-PHOTO.JPG"], [suspect("agent_file_ending", "medium", {"field": t["field"]["name"][:60], "name": "QA-PHOTO.JPG"}, "The same photo is taken whatever the letters of its ending are.", "PHOTO.JPG is refused and photo.jpg is taken.", "")])
        return self.said(page, after, act, [], ["This form did not take the photo under any name."], unclear=True)

    def _turn(self, t: dict, el: dict, before: dict):
        """Choose one thing, then the other. What only belongs to the first must not hold the form back."""
        from .actions import fields_of, find
        group = lambda o: {f["selector"]: f for f in fields_of(o, t["group"])}  # noqa: E731
        radios = [r for r in (find(x, before) for x in t["radios"]) if r]
        shown = {}
        for r in radios:
            self.put(r, "true")
            shown[r["selector"]] = {k for k, f in group(self.look()).items() if f["type"] != "radio"}
        for last in radios if len({frozenset(v) for v in shown.values()}) > 1 else []:
            other = next((r for r in radios if shown[r["selector"]] - shown[last["selector"]]), None)
            if other is None:
                continue

            def go(path: list[dict], last=last) -> tuple[dict, dict, dict, bool] | None:
                page, btn = self._again(t)
                if btn is None:
                    return None
                for r in path:
                    self.put(r, "true")
                mid = self.look()
                for f, v in self.good(mid, btn):
                    if f["type"] != "radio" and f["selector"] in shown[last["selector"]]:
                        self.put(f, v)
                full = self.look()  # a counter of the letters that are left is no answer to the button
                act = self.do("click", btn)
                after = self.look()
                return page, after, act, sent(act) or bool(added_lines(full, after, 3))
            round_, straight = go([other, last]), None
            if round_ and not round_[3]:
                straight = go([last])
            if round_ and straight and straight[3] and sent(straight[2]):
                return self.said(*round_[:3], [suspect("agent_form_stuck", "high", {"control": el["name"][:60], "first": other["name"][:60], "then": last["name"][:60]},
                                                          "After a change of mind the form asks only for what is on the screen.", f"After '{other['name'][:60]}' and then '{last['name'][:60]}' the button does nothing and says nothing. Without the detour it works.", "")])
        return self.said(before, self.look(), {"requests": [], "dialogs": [], "ok": True}, [], ["The order of the choices makes no difference."])

    def lists_near(self, url: str) -> list[str]:
        """Pages with a list in the same part of the site."""
        first = lambda p: p.strip("/").split("/")[0]  # noqa: E731
        here = urlsplit(url).path
        return [u for p, u in {**self.list_pages.get("", {}), **self.list_pages.get(self.role, {})}.items() if first(p) == first(here) and p != here][:3]

    def _rows(self, urls: list[str]) -> dict[str, list[str]]:
        out = {}
        for u in urls:
            obs, _ = self.go(self.place_of(u))
            out[u] = list((main_list(obs) or {}).get("items", []))
        return out

    def _records(self, urls: list[str]) -> set[str]:
        """The pages of entries that these lists link to."""
        out: set[str] = set()
        for u in urls:
            obs, _ = self.go(self.place_of(u))
            out |= {e["href"] for e in obs["elements"] if e["role"] == "link" and not e["nav"] and (e.get("href") or "").startswith(self.target.origin) and RECORD.match(urlsplit(e["href"]).path)}
        return out

    def _stored(self, t: dict, el: dict, before: dict):
        """The page says that it failed. Is the entry in the list all the same?"""
        out = self._send(t, {})
        if out is None:
            return None
        said = next((x for x in added_lines(out[0], out[1], 12) if FAILED.search(fold(x))), "")
        near = self.lists_near(t["place"].url)
        if not said or not near or not sent(out[2]):
            return self.said(*out, [], ["No failure was reported."])
        was = self._rows(near)
        out = self._send(t, {})
        now = self._rows(near)
        new = [(u, x) for u in near for x in now[u] if now[u].count(x) > was[u].count(x)]
        found = [suspect("agent_failed_stored", "high", {"text": said[:120], "path": urlsplit(new[0][0]).path}, "What is said to have failed is not stored.", f"The page says '{said[:120]}', and the list has a new entry: {new[0][1][:80]}", "")] if out and new else []
        return self.said(*(out or (before, before, {"requests": []})), found, ["What failed is not in the list."])

    def _once(self, t: dict, el: dict, before: dict):
        """A change must not leave a second entry."""
        path = urlsplit(t["place"].url).path
        record = RECORD.match(path)
        home = record and next((page for (role, page), links in self.listed.items() if role == self.role and any(urlsplit(x).path == path for x in links) and urlsplit(page).path != path and record[1].startswith(urlsplit(page).path.rstrip("/"))), None)
        if home is None:
            return None
        was = self._rows([home])[home]
        out = self._send(t, {})
        if out is None or not was or self._no(*out, t) or not took(out[2]):
            return self.said(*out, [], ["The form was not taken, so this says nothing."], unclear=True) if out else None
        now = self._rows([home])[home]
        new, gone = list((Counter(now) - Counter(was)).elements()), Counter(was) - Counter(now)
        found = [suspect("agent_edit_added", "high", {"control": el["name"][:60], "was": len(was), "now": len(now)}, "A change replaces the entry.", f"The list had {len(was)} entries and has {len(now)}: the old one is still there beside '{new[0][:80]}'.", "")] \
            if len(new) == 1 and not gone else []
        return self.said(*out, found, ["The list has as many entries as before."])

    def _unnamed(self, t: dict, el: dict, before: dict):
        """"Do not show my name": what a visitor sees of it."""
        name = own_name(before, self.public_all)
        near = self.lists_near(t["place"].url) if name else []
        had = self._records(near)
        out = self._send(t, {t["field"]["selector"]: "true"}) if name else None
        if out is None:
            return None
        before, after, act = out
        if self._no(before, after, act, t):
            return self.said(before, after, act, [], ["The form was not taken, so this says nothing."], unclear=True)
        links = [after["url"], *[e["href"] for e in after["elements"] if e["role"] == "link" and not e["nav"] and (e.get("href") or "").startswith(self.target.origin)]]
        path = next((u for u in links if RECORD.match(urlsplit(u).path)), None) or next(iter(self._records(near) - had), None)
        if not path:
            return self.said(before, after, act, [], ["No page for the new entry was found."], unclear=True)
        self.call({"cmd": "use_session", "name": ""})
        try:
            seen, _ = self.go(self.place_of(path))
        finally:
            self.call({"cmd": "use_session", "name": self.role})
        bad = urlsplit(seen["url"]).path == urlsplit(path).path and fold(name) in fold(seen["text"])
        found = [suspect("agent_name_shown", "high", {"field": t["field"]["name"][:80], "path": urlsplit(path).path}, "A visitor does not see who wrote it.", "A visitor who is not signed in reads the name on the page.", "")] if bad else []
        return self.said(before, seen if bad else after, act, found, ["The name is not shown to visitors."])
