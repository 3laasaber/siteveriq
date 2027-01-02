"""Laws that hold on any site, whatever it is about. Each compares the site with itself, so nobody has to say what the right answer is:

- the same choices give the same result, whichever way one came to them;
- a second condition can only make a list shorter;
- a condition works on every page of a list;
- the switch of the language stays on the page.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .. import checks
from . import flows, oracles
from .actions import CARD, fields_of, find, words
from .oracles import fold, main_list, suspect

TONGUES = "ar en fr de es it pt nl tr ru he fa ur hi bn zh ja ko pl sv da fi nb cs sk el ro hu uk bg sr hr id ms th vi sw".split()
MOST = 10  # forms in one scan whose values are changed and changed back
NOT_A_CHOICE = re.compile(r"search|sort|lang|currency|page|بحث|ترتيب|لغه|عمله")


def turnable(obs: dict, group: int) -> list[dict]:
    """Numbers and choices of a form that can be changed and changed back; of round buttons the first one that is not chosen."""
    out, seen = [], set()
    fields = [f for f in fields_of(obs, group) if not f.get("disabled")]
    if any(f["type"] == "password" or CARD.search(words(f)) for f in fields):
        return []
    for f in fields:
        if NOT_A_CHOICE.search(fold(words(f))):
            continue
        if f["role"] == "radio":
            if f["field_name"] not in seen and sum(x["role"] == "radio" and x["field_name"] == f["field_name"] for x in fields) >= 2:
                seen.add(f["field_name"])
                out.append(f)
        elif len(ways(f, fields)) >= 2:
            out.append(f)
    return out[:3]


def ways(f: dict, fields: list[dict]) -> list[tuple[dict, str]]:
    """(control, value) for the value that stands there, a larger one and one in between."""
    if f["role"] == "radio":
        group = [x for x in fields if x["role"] == "radio" and x["field_name"] == f["field_name"]]
        now = next((x for x in group if x["checked"]), None)
        return [(x, "true") for x in ([now] if now else []) + [x for x in group if x is not now]][:3]
    if f["role"] == "select":
        opts = [o for o in f["options"] or [] if o["value"]]
        now = [o for o in opts if o["text"] == f["value"]]
        rest = [o for o in opts if o not in now]
        return [(f, o["value"]) for o in [*now, *(rest[-1:] + rest[:1] if len(rest) > 1 else rest)]]
    if f["role"] != "field" or f["type"] not in ("number", "range"):
        return []
    v, lo, hi = (checks.parse_money(f.get(k) or "") for k in ("value", "min", "max"))
    if v is None or v < 0 or v != int(v):
        return []
    out = [x for x in (v + 2, v + 1, v * 2) if (lo is None or x >= lo) and (hi is None or x <= hi) and x != v]
    return [(f, str(int(x))) for x in dict.fromkeys([v, *out])][:3]


def results(obs: dict, group: int) -> list[str]:
    """Lines with a number that are neither a control nor only repeat what stands in the fields."""
    named = {fold(e["name"]) for e in obs["elements"]} | {fold(o["text"]) for e in obs["elements"] for o in e.get("options") or []}
    entered = {checks.parse_money(e["value"]) for e in obs["elements"] if e.get("value") and e["group"] == group}
    return [x for x in obs.get("lines", []) if re.search(r"\d", x) and fold(x) not in named and not {checks.parse_money(n) for n in re.findall(r"\d[\d,.]*", fold(x))} <= entered]


def standing(obs: dict, group: int) -> list[tuple]:
    return [(f["selector"], f.get("value") or "", bool(f.get("checked"))) for f in fields_of(obs, group)]


def more_with_both(one: dict, both: dict, filters: tuple[str, str]) -> list[dict]:
    """"Kiln Hill" shows one entry; "Kiln Hill" and "Water" together must not show others."""
    a, b = main_list(one), main_list(both)
    if not a or not b or oracles.has_more_pages(one) or a["headers"] != b["headers"]:
        return []
    had = {fold(x) for x in a["items"]}
    new = [x for x in b["items"] if fold(x) not in had]
    if not new or len(b["items"]) <= len(a["items"]) and not oracles.has_more_pages(both):
        return []
    return [suspect("agent_filter_widens", "high", {"first": filters[0][:60], "second": filters[1][:60], "one": len(a["items"]), "both": len(b["items"]), "extra": new[0][:80]},
                    f"With a second condition the list has at most {len(a['items'])} entries.", f"'{filters[0]}' alone shows {len(a['items'])} entries, together with '{filters[1]}' {len(b['items'])}.", "")]


def is_home(path: str) -> bool:
    return path.strip("/").lower()[:2] in {"", *TONGUES} and bool(re.fullmatch(r"/?(?:[a-z]{2}(?:-[a-z]{2})?/?)?", path.lower()))  # "/me" is a page


class Laws:
    """Mixed into AgentRun."""

    def plan_laws(self, obs: dict, place) -> None:
        if self.lab:
            for g in dict.fromkeys(e["group"] for e in obs["elements"] if e["group"] is not None):
                fields = turnable(obs, g)
                # The same page in the other language, for another visitor or with another query is the same code.
                key = flows.language_twin(self.template(obs["url"].split("?")[0])), tuple(f["field_name"] or f["name"] for f in fields)
                if fields and key not in self.swung and len(self.swung) < MOST:
                    self.swung.add(key)
                    self.add_test({"id": "", "type": "path", "el": fields[0], "group": g, "label": f"change {', '.join(f['name'][:30] for f in fields)} and change it back"}, place, 46, by="coverage")
        path = urlsplit(obs["url"]).path
        e = next((e for e in obs["elements"] if e["role"] == "link" and flows.LANG_LINK.match(fold(e["name"])) and not e.get("current") and (e.get("href") or "").startswith(self.target.origin)), None)
        if e and not self.tongue_tried and not place.clicks and not is_home(path) and "?" not in obs["url"] and is_home(urlsplit(e["href"]).path):
            self.tongue_tried = True
            self.add_test({"id": "", "type": "tongue", "el": e, "label": f"change the language with \"{e['name'][:30]}\" on {path[:60]}"}, place, 47, by="coverage")

    def _path(self, t: dict, el: dict, before: dict):
        """Change a value, change it again and go back: what the page works out has to be the same as before."""
        group, act = el["group"], {"requests": [], "dialogs": [], "ok": True}
        for f in turnable(before, group):
            tries = ways(f, fields_of(before, group))
            start = f["role"] == "radio" and not any(x["checked"] for x, _ in tries)  # nothing was chosen: that state cannot be reached again
            a, b = (tries[0], tries[1]) if start or len(tries) < 3 else (tries[1], tries[2])
            steps = [a, b, a] if start else [tries[1], tries[0]] if len(tries) < 3 else [a, b, a, tries[0]]
            seen = [] if start else [(tries[0], before)]
            for control, value in steps:
                here = find(control, seen[-1][1] if seen else before) or control
                act = self.put(here, value)
                obs = self.look()
                if not act.get("ok") or any(r["method"] not in ("GET", "HEAD", "OPTIONS") for r in act.get("requests", [])) or urlsplit(obs["url"]).path != urlsplit(before["url"]).path:
                    return self.outcome(before, obs, act, [], ["Not decided: a change is sent at once here."], unclear=True)
                seen.append(((control, value), obs))
            for i, (way, first) in enumerate(seen):
                then = next((o for w, o in seen[i + 1:] if w[0]["selector"] == way[0]["selector"] and w[1] == way[1]), None)
                if then is None or standing(first, group) != standing(then, group) or results(first, group) == results(then, group):
                    continue
                self.pause(1.0)
                if then is seen[-1][1] and results(self.look(), group) == results(first, group):
                    continue  # it only took a moment
                old, new = [x for x in results(first, group) if x not in results(then, group)], [x for x in results(then, group) if x not in results(first, group)]
                if not old or not new:
                    continue
                chosen = way[0]["name"] if way[0]["role"] == "radio" else next((o["text"] for o in way[0].get("options") or [] if o["value"] == way[1]), way[1])
                s = suspect("agent_way_matters", "high", {"field": (way[0].get("legend") or way[0]["name"])[:60], "value": chosen[:40], "first": old[0][:80], "then": new[0][:80]},
                            f"With \"{chosen}\" the page shows '{old[0][:80]}' again.", f"First it showed '{old[0][:80]}', and after another choice and back '{new[0][:80]}'.", "")
                return self.outcome(first, then, act, [s])
        return self.outcome(before, self.look(), act, [], ["Changed and changed back, the result is the same."])

    def _tongue(self, t: dict, el: dict, before: dict):
        act = self.do("click", el)
        after = self.look()
        was, now = urlsplit(before["url"]).path, urlsplit(after["url"]).path
        found = [suspect("agent_language_home", "low", {"path": was, "link": el["name"][:30], "to": now}, "The same page in the other language.", f"'{el['name']}' on {was} opens {now}.", el["name"][:30])] \
            if is_home(now) and not is_home(was) and (after["signals"].get("main_status") or 200) < 400 and self.in_both(was, before, after) else []
        out = self.outcome(before, after, act, found, ["The switch of the language stays on the page."])
        back = next((e for e in after["elements"] if e["role"] == "link" and flows.LANG_LINK.match(fold(e["name"])) and (e.get("href") or "").startswith(self.target.origin)), None)
        if back and after.get("lang") != before.get("lang"):
            self.do("goto", value=back["href"], label=back["href"])  # many sites remember the language: the tests after this one were planned in the first
        return out

    def in_both(self, path: str, before: dict, after: dict) -> bool:
        """This page exists in the other language too. Many sites translate their start page only, and then there is nowhere else to go."""
        link = next((e["href"] for e in after["elements"] if e["role"] == "link" and (e.get("href") or "").startswith(self.target.origin)
                     and flows.language_twin(urlsplit(e["href"]).path) == flows.language_twin(path)), None)
        if link is None:
            return False
        self.do("goto", value=link, label=link)
        there = self.look()
        return bool(there.get("lang")) and there["lang"] != before.get("lang") and urlsplit(there["url"]).path == urlsplit(link).path

    def filter_on_a_later_page(self, t: dict, opt: dict, one: dict | None) -> tuple | None:
        """Choose it on page 2. (before, after, act, suspects) when the list is empty there, although there are such entries."""
        had = main_list(one) if one else None
        start, _ = self.go(t["place"])
        nxt = oracles.next_control(start)
        if not had or not had["items"] or not nxt:
            return None
        self.do("click", nxt)
        second = self.look()
        el = find(t["el"], second)
        if el is None or second["url"] == start["url"] or not main_list(second):
            return None
        act = self.put(el, opt["value"])
        after = self.look()
        if after["url"] == second["url"]:
            act = self._enter(el, second)
            after = self.look()
        chosen = find(t["el"], after)
        now = main_list(after)
        if after["url"] == second["url"] or not chosen or fold(chosen["value"] or "") != fold(opt["text"]) or now and {fold(x) for x in now["items"]} & {fold(x) for x in had["items"]}:
            return None
        if now and now["headers"] == had["headers"] and now["items"]:
            return None
        return second, after, act, [suspect("agent_filter_page", "high", {"filter": opt["text"][:60], "count": len(had["items"])}, f"The entries for '{opt['text']}', from the first one on.",
                                            f"Chosen on a later page, '{opt['text']}' shows no entry. Chosen on the first page, it shows {len(had['items'])}.", "")]
