"""What was taken comes back when it is cancelled. The law holds on any site that counts something: places, pieces, times to choose from.

The test reads the pages that name what is left, takes something, reads them again, cancels it, and reads them a third time. Nothing here knows a
site: what is compared is only what the site itself changed when something was taken. Local copies only, like every test that sends a form.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .. import checks
from ..checks import ARABIC_DIGITS
from ..scope import normalize_url, same_origin
from . import flows, oracles
from .actions import fields_of, find, off_limits, submit_of
from .oracles import fold, suspect

STOCK = re.compile(r"\b(?:left|available|free|remaining|in stock|open) (?:places|seats|spots|tickets|pieces|units|rooms|copies)\b|\b(?:places|seats|spots|tickets|pieces|units|rooms|copies) (?:left|available|free|remaining|open|in stock)\b"
                   r"|^(?:left|available|availability|free|remaining|in stock|stock|free places|places)$|\b# (?:left|available|free|remaining|in stock)\b"
                   r"|(?:اماكن|مقاعد|تذاكر|نسخ|قطع)\S* (?:متبقي|متاح|باقي|خالي|شاغر)|^(?:ال)?(?:متبقي|متاح|باقي|المخزون)\S*$|(?:متبقي|متاح|باقي|بقي)\S* (?:#|\S*(?:اماكن|مقاعد|تذاكر))")
TAKES = re.compile(r"\b(?:book|reserve|order|request|register|sign up|join|enrol|apply|borrow|rent|hire|hold|take)\b|حجز|احجز|اطلب|سجل|انضم|استعر|استاجر")
UNDO = re.compile(r"^(?:yes,? )?(?:cancel|call off|withdraw|give (?:it |them )?back|release|leave|unregister|sign off)\b|^(?:نعم[،,]? )?(?:الغاء|الغ|سحب|اسحب|انسحب)(?: |$)")
SURE = re.compile(r"^(?:yes|confirm|ok|i am sure|continue)\b|^(?:نعم|تاكيد|موافق|اكد)")
MINE = re.compile(r"\b(?:my|your)\b|\b(?:orders|bookings|reservations|appointments|trips|tickets|meetings|loans|requests|account|dashboard)\b|حجوزات|طلبات|مواعيد|حسابي|رحلات|لقاءات|اجتماعات")
NUMBER = re.compile(r"\d+")


def counts(obs: dict) -> dict[str, list[int]]:
    """What the page says is left: {label: [numbers in the order of the page]}."""
    out: dict[str, list[int]] = {}
    for label, value in obs.get("pairs", []):
        v = value.translate(ARABIC_DIGITS).strip()
        if STOCK.search(fold(label)) and (m := re.match(r"(\d+)\b(?![.:/-]\d)", v)):
            out.setdefault(fold(label), []).append(int(m[1]))
    for c in obs.get("collections", []):
        for i, h in enumerate(c.get("headers") or []):
            if STOCK.search(fold(h)):
                out[f"column {fold(h)}"] = [int(m[1]) for cells in c.get("cells") or [] if i < len(cells) and (m := re.match(r"\s*(\d+)\b", cells[i].translate(ARABIC_DIGITS)))]
    texts = [x for x in obs.get("lines", []) if len(x) <= 90] + [o["text"] for e in obs.get("elements", []) if e["role"] == "select" for o in e.get("options") or []]
    for x in texts:
        f = fold(x.translate(ARABIC_DIGITS))
        key = NUMBER.sub("#", f)
        if key.count("#") >= 1 and (m := re.search(r"(\d+) (?:\w+ )?(?:left|available|free|remaining|in stock)\b|(?:متبقي|متاح|باقي|بقي)\S* (\d+)", f)) and STOCK.search(key):
            out.setdefault(re.sub(r"\d+", "#", f[m.start():]), []).append(int(m[1] or m[2]))
    return out


def choices(obs: dict) -> set[str]:
    """What can be chosen or opened here, as far as it is offered: the entries of lists, round buttons, links and buttons beside the menu."""
    out = set()
    for e in obs.get("elements", []):
        if e.get("nav") or e.get("disabled"):
            continue
        if e["role"] == "select":
            out |= {fold(NUMBER.sub("#", o["text"]) if STOCK.search(fold(NUMBER.sub("#", o["text"]))) else o["text"]) for o in e.get("options") or [] if o["value"] and not o.get("disabled")}
        elif e["role"] == "radio" or e["role"] in ("button", "link") and re.search(r"\d", e["name"]) and len(e["name"]) <= 60:
            out.add(fold(e["name"]))
    return out


def not_back(was: dict, taken: dict, now: dict) -> tuple[str, int, int, int] | None:
    """(label, before, while it was taken, after cancelling) of a number that did not return to where it was."""
    for label, a in was.items():
        b, c = taken.get(label, []), now.get(label, [])
        if len(a) == len(b) == len(c):
            for x, y, z in zip(a, b, c, strict=True):
                if x > y and y <= z < x:
                    return label, x, y, z
    return None


class Returns:
    """Mixed into AgentRun."""

    def plan_return(self, t: dict, out) -> None:
        """A form that took something, on a site that counts: once for each kind of page."""
        kind = self.template(t["place"].url)
        if not self.lab or self.quiet or kind in self.returned or len(self.returned) >= 4 or not TAKES.search(fold(f"{t['el']['name']} {' '.join(out.before.get('headings', [])[:1])}")):
            return
        if counts(out.before) or choices(out.before):
            self.returned.add(kind)
            self.add_test({**{k: t[k] for k in ("id", "el", "group", "value") if k in t}, "type": "return", "label": f"use \"{t['el']['name'][:60]}\", cancel it, and look whether everything is free again"},
                          self.another(t["place"]), 49, by="coverage")
            self.tests.sort(key=lambda x: x["rank"])

    def pages_about(self, place) -> list[str]:
        """The page with the form and the pages that lead to it."""
        here = normalize_url(place.url)
        up = [p for (role, p), links in self.listed.items() if role == self.role and here in links and p != here]
        return [place.url, *sorted(up, key=len)[:2]]

    def own_pages(self, obs: dict) -> list[str]:
        """Where people find what they booked."""
        out = [e["href"] for e in obs["elements"] if e["role"] == "link" and e.get("href") and same_origin(e["href"], self.target) and MINE.search(fold(e["name"])) and not off_limits(e, self.target)]
        return list(dict.fromkeys(normalize_url(u) for u in out))[:4]

    def undo_controls(self, obs: dict) -> list[dict]:
        return [e for e in obs["elements"] if e["role"] in ("button", "link", "clickable") and not e.get("nav") and UNDO.match(fold(e["name"])) and not off_limits(e, self.target)]

    def _return(self, t: dict, el: dict, before: dict):
        pages = self.pages_about(t["place"])
        mine = self.own_pages(before)
        known = {u: {(fold(e.get("entry") or ""), e.get("href") or "") for e in self.go(self.place_of(u))[0]["elements"] if not e.get("nav")} for u in mine}
        read = lambda: {u: self.go(self.place_of(u))[0] for u in pages}  # noqa: E731
        was = read()
        before, _ = self.go(t["place"])
        if (el := find(t["el"], before)) is None:
            return None
        values = [(f, self.several(f) or v) for f, v in self.good(before, el)]
        self._fill(values)
        act, after, steps = self.do("click", el), self.look(), 0
        asked = [f["name"] for f in fields_of(before, el["group"])]
        while not oracles.refused(before, after, act, asked) and oracles.next_step(before, after, asked) and steps < 3:
            group = next((e["group"] for e in after["elements"] if e["role"] in ("field", "select", "radio") and not e["nav"] and e["group"] is not None), None)
            btn = submit_of(after, group)
            if btn is None or off_limits(btn, self.target):
                break
            self._fill(self.good(after, btn))
            first, asked, steps = after, [f["name"] for f in fields_of(after, group)], steps + 1
            act, after = self.do("click", btn), self.look()
            before = first
        if oracles.refused(before, after, act, asked) or not any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in act.get("requests", [])):
            return self.outcome(before, after, act, [], ["Not decided: nothing could be taken."], unclear=True)
        taken = read()
        moved = [u for u in pages if any(x > y for k, a in counts(was[u]).items() for x, y in zip(a, counts(taken[u]).get(k, []), strict=False)) or choices(was[u]) - choices(taken[u])]  # the page of the form first
        if not moved:
            return self.outcome(before, after, act, [], ["No page counts what was taken."])
        last = self.take_back(after, mine, known)
        if last is None:
            return self.outcome(before, after, act, [], ["Not decided: no way to cancel it was found."], unclear=True)
        now = read()
        for u in moved:
            path, a, b, c = checks.path_of(u), was[u], taken[u], now[u]
            if got := not_back(counts(a), counts(b), counts(c)):
                label, x, y, z = got
                label = re.sub(r"^column |#", "", label).strip()
                s = suspect("agent_not_returned", "high", {"what": label, "path": path, "before": str(x), "taken": str(y), "after": str(z)}, f"After cancelling, {path} shows {x} again ({label}).",
                            f"{path} showed {x}, then {y} when it was taken, and {z} after it was cancelled ({label}).", "")
                s["again"] = self.place_of(u), lambda o, k=got[0], z=z: z in counts(o).get(k, [])
                return self.outcome(before, c, act, [s])
            if gone := sorted((choices(a) - choices(b)) - choices(c)):
                s = suspect("agent_not_returned", "high", {"what": gone[0][:60], "path": path, "before": "✓", "taken": "–", "after": "–"}, f"After cancelling, {path} offers '{gone[0][:60]}' again.",
                            f"{path} offered '{gone[0][:60]}' before it was taken, and does not offer it after it was cancelled.", "")
                s["again"] = self.place_of(u), lambda o, g=gone[0]: g not in choices(o)
                return self.outcome(before, c, act, [s])
        return self.outcome(before, last, act, [], ["Taken and cancelled: everything is free again."])

    def several(self, f: dict) -> str | None:
        """More than one where the form asks how many: one alone does not show whether all of them come back."""
        text = fold(f"{f['name']} {f.get('field_name') or ''}".replace("_", " "))
        if not flows._COUNT.search(text) or f["role"] not in ("field", "select"):
            return None
        if f["role"] == "select":
            return next((o["value"] for o in f.get("options") or [] if o["text"].strip().translate(ARABIC_DIGITS) in ("3", "2")), None)
        top = f.get("max") or "3"
        return str(min(3, int(top))) if f["type"] in ("number", "text", "") and top.isdigit() and int(top) > 1 else None

    def take_back(self, after: dict, mine: list[str], known: dict) -> dict | None:
        """Cancel what was just made: on the page that confirms it, on the page of its entry, or in the list of one's own entries."""
        if urlsplit(after["url"]).path and (got := self.press_undo(after, self.undo_controls(after))):
            return got
        old = {h for seen in known.values() for _, h in seen}
        for u in dict.fromkeys([*mine, *self.own_pages(after)]):
            obs, _ = self.go(self.place_of(u))
            new = [e for e in self.undo_controls(obs) if (fold(e.get("entry") or ""), e.get("href") or "") not in known.get(u, set())]
            if got := self.press_undo(obs, new):
                return got
            links = [e for e in obs["elements"] if e["role"] == "link" and not e.get("nav") and e.get("href") and e["href"] not in old and same_origin(e["href"], self.target) and not off_limits(e, self.target)]
            for e in links[:2] if u in known else []:
                there, _ = self.go(self.place_of(e["href"]))
                if got := self.press_undo(there, self.undo_controls(there)):
                    return got
        return None

    def press_undo(self, obs: dict, controls: list[dict]) -> dict | None:
        """Press it and say yes where the site asks again. None when nothing was cancelled."""
        if not controls or len({fold(e["name"]) for e in controls}) > 2:
            return None
        e = controls[0]
        for _ in range(3):
            if e["group"] is not None and (ask := [(f, v) for f, v in self.good(obs, e) if not f["value"]]):
                self._fill(ask)
            act, then = self.do("click", e), self.look()
            if any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in act.get("requests", [])) and any(oracles.CANCELLED.search(fold(x)) for x in [*then.get("messages", []), *oracles.added_lines(obs, then)]):
                return then
            more = [x for x in then["elements"] if x["role"] in ("button", "link") and not x.get("nav") and (UNDO.match(fold(x["name"])) or SURE.match(fold(x["name"]))) and not off_limits(x, self.target)]
            more = [x for x in more if then["url"] != obs["url"] or not any(y["selector"] == x["selector"] for y in obs["elements"])]
            if not more:
                return None
            obs, e = then, next((x for x in more if x["role"] == "button"), more[0])
        return None
