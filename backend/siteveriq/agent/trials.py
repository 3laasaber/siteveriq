"""Tests in the browser that need several steps of their own: the rules a site writes about itself, its own examples, a calculator, a double
click, a text that a button writes over. Part of `AgentRun`; every method returns what the page showed before and after, and what is wrong."""

from __future__ import annotations

import re
import time
from datetime import date
from urllib.parse import urlsplit

from .. import checks
from ..checks import parse_money
from ..scope import normalize_url, same_origin
from . import brain, flows, house, inputs, oracles
from .actions import CARD, fields_of, find, off_limits, submit_of, words
from .oracles import fold, main_list, suspect

NEXT_PART = re.compile(r"^(?:next|following|later|older)\b.{0,24}$|^(?:ال)?(?:التالي|القادم|القادمه|الاسبوع القادم|الشهر القادم).{0,16}$")
STAFF = re.compile(r"admin|agent|coach|librarian|manager|staff|teacher|doctor|seller|support|editor|owner|organi[sz]er|host|مدير|موظف|وكيل|مشرف")
COLLECTS = re.compile(r"^(?:add|save|keep|follow|favou?rite|bookmark|remember|اضف|اضافه|احفظ|تابع)\b")
ACTS = re.compile(r"^(?:book|reserve|order|pay|buy|place|send|submit|join|enrol|register|request|confirm|احجز|اطلب|ادفع|اشتر|ارسل|سجل|انضم|تاكيد)\b")
MODEL_READS = 3  # pages with rules that the model reads in one scan


class Trials:
    # ---------- the site's own rules ----------
    def role_names(self) -> list[str]:
        return [a.role for a in self.accounts]

    def read_rules(self, obs: dict) -> None:
        """Rules are collected from every page; the forms they are about may be on another one."""
        key = checks.fingerprint(obs["url"].split("?")[0], obs["text"][:3000])
        if key in self.house_read or self.quiet:
            return
        self.house_read.add(key)
        self.keep_rules(house.read(obs, self.role_names()))

    def keep_rules(self, found: list[dict]) -> None:
        for r in found:
            if len(self.house) < 40 and not any(fold(r["quote"]) == fold(k["quote"]) or r["kind"] != "most" and house.same_rule(r, k) for k in self.house):
                self.house.append(r)
                self.house_new = True

    def ask_for_rules(self, obs: dict) -> None:
        """A page about terms or rules is also read by the model. Its answer counts only where the page really says so."""
        head = f"{' '.join(obs.get('headings', [])[:1])} {obs['title']} {re.sub(r'[/_-]', ' ', urlsplit(obs['url']).path)}"
        if not self.lab or self.agent.provider == "none" or self.quiet or self.rules_asked >= MODEL_READS or not house.RULE_PAGE.search(fold(head)) or not re.search(r"\d", obs["text"]):
            return
        self.rules_asked += 1
        key = [urlsplit(obs["url"]).path]

        def use(ans: dict | None) -> None:
            if ans:
                self.memory.keep("rules", ans, *key, text=obs["text"])
                self.keep_rules(house.from_model(ans, obs, self.house))
        if known := self.recall("rules", *key, text=obs["text"]):
            use(known)
        else:
            self.later("rules", house.question(obs), brain.RULES, use, max_tokens=400)

    def by_the_rules(self) -> None:
        """Every rule against every form seen so far by this visitor. What a rule forbids is tried, and the site has to refuse it."""
        self.house_new = False
        for (role, _, _), (o, place, fields, about) in list(self.known_forms.items()):
            if role != self.role:
                continue
            signup = len(fields) > 2 and any(f["type"] == "password" for f in fields)
            if any(f["type"] == "password" for f in fields) and not signup:  # signing in: "viewing" is only where it leads to
                continue
            for r in self.house:
                # The same form in another language, or for another account, is the same code: a second try only where the first one decided nothing.
                once = (r["kind"], str(r.get("n") or r.get("from") or fold(r["quote"])), flows.language_twin(self.template(place.url)), len(fields))
                if not house.applies(r, self.role) or self.rule_tried.get(once, 0) >= 2:
                    continue
                before = len(self.tests)
                button, same_page = o["el"]["name"], urlsplit(r["url"]).path == urlsplit(place.url).path
                for x in house.tests(r, fields, button, about, same_page, date.today()):
                    self.add_test({**o, "type": "bad", "field": x["field"], "bad": x["bad"], "why": x["why"], "rule": r["quote"], "rule_key": (*once, "bad"), "also": x.get("also") or [], **({"share": x["share"]} if x.get("share") else {}), **({"signup": True} if signup else {}),
                                   "label": f"send the form \"{button}\" with {x['why']}, against the rule \"{r['quote'][:80]}\""}, place, 33, expect=f"The site keeps its own rule: {r['quote'][:120]}")
                if house.counted(r, button, place.url, [" ".join(about)]):
                    self.add_test({**o, "type": "many", "times": r["n"] + 1, "rule": r["quote"], "rule_key": (*once, "many"), "label": f"send the form \"{button}\" {r['n'] + 1} times, against the rule \"{r['quote'][:80]}\""}, place, 36, expect=f"The site keeps its own rule: {r['quote'][:120]}")
                self.rule_tried[once] = self.rule_tried.get(once, 0) + (len(self.tests) > before)
        self.tests.sort(key=lambda t: t["rank"])

    def rule_over(self, t: dict) -> None:
        """What the site does with this rule is known now: the same try in another language or account would only repeat it."""
        kind = t["rule_key"]
        self.rule_tried[kind[:-1]] = 9
        self.tests = [x for x in self.tests if not (x.get("rule_key") == kind and (x["type"] == "many" or x["why"] == t["why"]))]

    def _many(self, t: dict, el: dict, before: dict):
        """One more than the site allows, each on a page of its own where there are several."""
        kind, sent, out = self.template(t["place"].url), 0, None
        known = [u for u in dict.fromkeys([*self.visited.get(self.role, {}), *sorted(self.linked.get(self.role, set()))]) if self.template(u) == kind and u != normalize_url(t["place"].url)]
        places = [t["place"], *[type(t["place"])(u, t["place"].clicks) for u in known[:t["times"] + 3]]]
        places += [t["place"]] * max(0, t["times"] - len(places))
        misses, made = 0, []
        for i, place in enumerate(places):
            if i:
                before, _ = self.go(place)
                el = find(t["el"], before)
                if el is None:
                    continue
            got = self._form({**t, "type": "form", "place": place, "value": ""}, el, before)
            mine = [f["name"] for f in fields_of(before, el["group"])]
            took = not got.unclear and not oracles.refused(got.before, got.after, got.act, mine) and not oracles.next_step(got.before, got.after, mine) \
                and any(r["method"] == "POST" and 200 <= (r["status"] or 0) < 400 for r in got.act.get("requests", [])) and bool(oracles.confirmed(got.before, got.after))
            if not took:
                misses += 1
                if misses >= 2 or sent:
                    got.suspects, got.facts, got.unclear = [], [f"Taken {sent} times, then not any more."], not sent
                    return got
                continue
            sent, out = sent + 1, got
            made.append(urlsplit(got.after["url"]).path)
            if sent > 1 and re.search(r"\d", made[-1]) and made[-1] == made[-2] == urlsplit(got.before["url"]).path and place == places[0]:
                got.suspects, got.unclear = [], True  # the same entry was saved again, and there is still one of it
                return got
            if sent >= t["times"]:
                shown = " / ".join(oracles.added_lines(got.before, got.after, 2))[:160]
                got.suspects = [suspect("agent_rule_ignored", "medium", {"rule": t["rule"], "field": t["el"]["name"][:60], "entered": f"{sent} ×"}, f"The site refuses number {sent} and explains why.",
                                        f"It was accepted {sent} times. Now shown: {shown}", "")]
                return got
        if out:
            out.suspects, out.unclear = [], True
        return out

    # ---------- the site's own example ----------
    def _example(self, t: dict, el: dict, before: dict):
        """"For example 978-0-306-40615-7", beside a field that does not take it."""
        f = find(t["field"], before)
        if f is None:
            return None
        self._fill([*[(g, v) for g, v in self.good(before, el) if g["selector"] != f["selector"]], (f, t["example"])])
        act = self.do("click", el)
        after = self.look()
        t["value"] = t["example"]
        said = [x for x in inputs.messages(before, after) if oracles.BAD.search(x) or oracles.ENTER.search(fold(x))]
        about = next((x for x in said if inputs._about(f, fold(x)) and not re.search(r"already|taken|exists|موجود|مسجل", fold(x))), None)
        other = [g for g in fields_of(before, el["group"]) if g["selector"] != f["selector"] and g["type"] not in ("checkbox", "radio")]
        if about and any(inputs._about(g, fold(about)) for g in other):  # "no meter with this number at this postcode": the two do not fit together
            return self.outcome(before, after, act, [], [f"Not decided: the answer is about another field too ({about[:120]})."], unclear=True)
        if about and oracles.refused(before, after, act, [g["name"] for g in fields_of(before, el["group"])]):
            return self.outcome(before, after, act, [suspect("agent_example_refused", "medium", {"field": f["name"], "example": t["example"], "message": about[:120]},
                                                             f"\"{f['name']}\" takes the example that stands beside it: {t['example']}.", f"The site answers: {about[:120]}", about[:120])])
        return self.outcome(before, after, act, [], ["The form takes its own example."])

    # ---------- a button that writes into a text ----------
    def _insert(self, t: dict, el: dict, before: dict):
        f = find(t["field"], before)
        if f is None or f["value"]:
            return None
        mine = "Dear customer, this was typed before."
        self.put(f, mine)
        for choice in [g for g in fields_of(before, el["group"]) if g["role"] == "select" and not g["value"] or g["role"] == "select" and t.get("chooser") == g["selector"]][:1]:
            if pick := next((o for o in choice["options"] if o["value"] and fold(o["text"]) != fold(choice["value"] or "")), None):
                self.put(choice, pick["value"])
        mid = self.look()
        act = self.do("click", el)
        after = self.look()
        now = find(t["field"], after)
        found = []
        if now and after["url"] == before["url"] and now["value"] and fold("typed before") not in fold(now["value"]) and fold("typed before") in fold((find(t["field"], mid) or f)["value"] or ""):
            found = [suspect("agent_text_replaced", "medium", {"control": el["name"][:60], "field": f["name"]}, f"'{el['name'][:60]}' adds its text to what stands in \"{f['name']}\".",
                             "What was typed before is gone, without a question.", el["name"][:60])]
        return self.outcome(mid, after, act, found, ["What was typed before is still there."])

    # ---------- a calculator ----------
    def _calc(self, t: dict, el: dict, before: dict):
        """Each field in turn gets another value. A result that follows all fields but one leaves that one out."""
        fields = [f for f in (find(x, before) for x in t["fields"]) if f]
        btn = submit_of(before, el["group"])
        btn = btn if btn and not off_limits(btn, self.target) else None
        act = {"requests": [], "dialogs": [], "ok": True}

        def result(obs: dict) -> list[str]:
            named = {fold(e["name"]) for e in obs["elements"]} | {fold(o["text"]) for e in obs["elements"] for o in e.get("options") or []}
            entered = {checks.parse_money(e["value"]) for e in obs["elements"] if e.get("value") and e["group"] == el["group"]}  # "2 years" beside a slider repeats what was entered
            return [x for x in obs.get("lines", []) if re.search(r"\d", x) and fold(x) not in named and not {checks.parse_money(n) for n in re.findall(r"\d[\d,.]*", fold(x))} <= entered]

        def turn(f: dict, value: str) -> dict:
            nonlocal act
            act = self.put(f, value)
            if btn:
                act = self.do("click", btn)
            return self.look()
        if btn:  # the result of the values that stand there already
            self.do("click", btn)
        base = self.look()
        follows, still = [], []
        for f in fields[:6]:
            others = _others(f)
            old = next((o["value"] for o in f["options"] if o["text"] == f["value"]), "") if f["role"] == "select" else f["value"]
            if not others:
                continue
            shown = [turn(f, v) for v in others]
            if any(o.get("invalid") or any(oracles.BAD.search(x) for x in oracles.added_lines(base, o)) for o in shown) or urlsplit(shown[-1]["url"]).path != urlsplit(base["url"]).path:
                return self.outcome(before, shown[-1], act, [], ["The calculator refused a value, so nothing is decided."], True)
            if any(result(o) != result(base) for o in shown):
                follows.append(f)
            elif len(shown) >= 2:
                still.append((f, others, shown[-1]))
            back = turn(f, old)
            if result(back) != result(base):  # it does not come back to where it was: not a plain calculation
                return self.outcome(before, back, act, [], ["The result does not depend on the fields alone, so nothing is decided."], True)
        if len(follows) >= 1 and len(still) == 1:
            f, others, seen = still[0]
            names = [next((o["text"] for o in f["options"] if o["value"] == v), v) if f["role"] == "select" else v for v in others]
            return self.outcome(base, seen, act, [suspect("agent_field_ignored", "high", {"field": f["name"], "values": ", ".join(names), "other": follows[0]["name"]}, f"The result changes with \"{f['name']}\".",
                                                          f"With {', '.join(names)} the result stays the same, while it follows \"{follows[0]['name']}\".", "")])
        return self.outcome(before, self.look(), act, [], ["The result follows every field."])

    # ---------- twice quickly ----------
    def counts_of(self, title: str) -> dict[str, int]:
        """How often this visitor's own pages name the entry."""
        out = {}
        for url in [u for u in self.visited.get(self.role, {}) if self.template(u) == urlsplit(u).path][:8]:
            got = self.call({"cmd": "fetch_as_user", "url": url})
            if got.get("ok") and got["status"] == 200 and urlsplit(got["url"]).path == urlsplit(url).path:
                out[url] = fold(got["text"]).count(fold(title))
        if any(out.values()):
            return out
        # A page that is drawn in the browser has no entries in its source: then only looking at it counts.
        lists = sorted((u for u in out if (self.role, u) in self.list_rows), key=lambda u: ("", u) in self.list_rows)
        for url in lists[:4]:
            if self.meter.remaining_seconds > 0:
                out[url] = fold(self.go(self.place_of(url))[0]["text"]).count(fold(title))
        return {u: out[u] for u in lists[:4]}

    def _twice(self, t: dict, el: dict, before: dict):
        title = next((h for h in before.get("headings", []) if 4 <= len(h) <= 80), "")
        if not title or not self.role:
            return None
        was = self.counts_of(title)
        before, _ = self.go(t["place"])  # counting can have opened other pages
        if (el := find(t["el"], before)) is None:
            return None
        act = self.do("double", el)
        after = self.look()
        sent = [r for r in act.get("requests", []) if r["method"] == "POST" and 200 <= (r["status"] or 0) < 400]
        if len(sent) < 2 or len({r["url"] for r in sent[:2]}) != 1:
            return self.outcome(before, after, act, flows.silent_error(el["name"], before, after, act), ["Pressed twice quickly, it is sent once."])
        now = self.counts_of(title)
        more = next(((u, now[u] - was[u]) for u in was if u in now and now[u] - was[u] >= 2), None)
        found = [suspect("agent_sent_twice", "high", {"control": el["name"][:60], "entry": title, "path": checks.path_of(more[0]), "more": more[1]}, f"'{title}' is there once more, not twice.",
                         f"{checks.path_of(more[0])} names it {more[1]} times more than before.", el["name"][:60])] if more else []
        if found:  # it can be booked once only, so the proof is that it is still there twice
            found[0]["again"] = self.place_of(more[0]), lambda o, n=was[more[0]] + 2: fold(o["text"]).count(fold(title)) >= n
        return self.outcome(before, after, act, found, [] if found else ["Sent twice, counted once."])

    # ---------- what a change must reach ----------
    def not_everywhere(self, values: list[tuple[dict, str]], before: dict) -> list[dict]:
        """An amount was changed and saved. Do the lists that name this entry know it?"""
        moved = [(f, a, b) for f, v in values if f["role"] == "field" and f["value"] and inputs.is_money(f)
                 and (a := parse_money(f["value"])) and (b := parse_money(v)) and a != b]
        if not moved:
            return []
        here = before["url"]
        heads = [fold(h) for h in before.get("headings", []) if len(h) >= 4]
        mine = lambda title, link: flows.same_record(link, here) or (not link and fold(title) in heads)  # noqa: E731

        def stale(obs: dict, old, new) -> str | None:
            lst = main_list(obs)
            return next((t for t, i, u in zip(lst["titles"], lst["items"], lst["links"]) if mine(t, u) and flows.old_value_listed(old, new, i)), None) if lst else None
        known = [url for (role, url), links in self.list_links.items() if role in (self.role, "") and any(mine(t, u) for t, u in links)]
        for url in sorted(dict.fromkeys(known), key=lambda u: len(urlsplit(u).query))[:3]:
            obs, _ = self.go(self.place_of(url))
            for f, a, b in moved:
                if title := stale(obs, a, b):
                    return [{**suspect("agent_list_stale", "high", {"field": f["name"], "entry": title[:80], "old": f"{a:,f}", "new": f"{b:,f}", "path": checks.path_of(url)}, f"The list gives {b:,f} as well.",
                                       f"It still gives {a:,f}.", ""), "again": (self.place_of(url), lambda o, a=a, b=b: bool(stale(o, a, b)))}]
        return []

    def kept_to_the_end(self, chosen: list, before: dict, after: dict, more: bool) -> list[dict]:
        """What was chosen in the first step of an order must be what is stored after the last one. `more`: another step follows."""
        old, text, at = self.begun.pop(self.role, ([], "", ""))
        here, there = urlsplit(before["url"]).path, urlsplit(after["url"]).path
        if at != here:  # another form, that does not go on from there
            old, text = [], ""
        more = more or bool(chosen and here != there and not oracles.confirmed(before, after) and any(e.get("submit") and e.get("posts") and not e["nav"] for e in after["elements"]))
        chosen, text = [*old, *chosen], f"{text} {fold(before['text'])}"
        if more:  # the last step often has no field any more, only "Reserve"
            self.begun[self.role] = chosen, text, there
            return []
        if not old:
            return []
        if not main_list(after) and (found := oracles.check_choices(chosen, after)):  # a list also names the choices of other orders
            return found
        for url in dict.fromkeys([after["url"], *[u for role, u in self.list_rows if role == self.role][:4]]):
            known = self.list_rows.get((self.role, url), [])
            wrong = lambda o: next((s for c in o.get("collections", []) for t, i in zip(c["titles"], c["items"])  # noqa: E731
                                    if fold(i) not in known and any(len(x) >= 4 and x in text for x in (fold(t)[:60], fold(i.split(" | ")[0])))
                                    for s in oracles.check_choices(chosen, {"lines": [i]})), None)
            if found := wrong(self.go(self.place_of(url))[0]):
                return [{**found, "again": (self.place_of(url), lambda o: bool(wrong(o)))}]
        return []

    # ---------- a customer's name on a public page ----------
    def learn_names(self, obs: dict) -> None:
        """Test accounts have names. A page for everybody must not say what one of these people borrowed or bought."""
        if not self.role:
            self.public_lines[obs["url"]] = obs.get("lines", [])[:300]
            return
        account = next((a for a in self.accounts if a.role == self.role), None)
        if not account or self.role in self.names or STAFF.search(fold(self.role)) or not (name := flows.own_name(account.username, obs)):
            return
        self.names[self.role] = name
        for url, lines in self.public_lines.items():
            if line := flows.person_shown(name, lines):
                def look(url=url) -> dict | None:
                    self.call({"cmd": "new_session", "name": "visitor"})
                    try:
                        o, _ = self.go(self.place_of(url))
                        return o if flows.person_shown(name, o.get("lines", [])) else None
                    finally:
                        self.call({"cmd": "use_session", "name": self.role})
                self.names_shown.append(({**suspect("agent_person_shown", "high", {"path": checks.path_of(url)}, "The page says that it is taken, and not by whom.",
                                                    f"It says '{line[:len(line) - len(name)].strip()[:60]} …' with a full name.", ""), "proof": look}, url))
                return

    def tell_names(self) -> None:
        while self.names_shown:
            s, url = self.names_shown.pop()
            self.raise_suspect(s, {"type": "visit", "place": self.place_of(url), "label": f"open {checks.path_of(url)} without signing in"}, self.meter.steps)

    # ---------- a list of one's own ----------
    def _collect(self, t: dict, el: dict, before: dict):
        """Put this entry and two others on the list that the control speaks of, take one out again, and see which one is gone."""
        kind, start = self.template(t["place"].url), t["place"]
        others = [u for u in sorted(self.linked.get(self.role, set())) if self.template(u) == kind and u != normalize_url(start.url)][:6]
        after, act, added = before, {}, []
        for place in [start, *map(self.place_of, others)]:
            if len(added) == 3 or self.meter.remaining_seconds <= 0:
                break
            if place is not start:
                before, _ = self.go(place)
                el = find(t["el"], before)
            title = next((h for h in before.get("headings", []) if 3 <= len(h) <= 100), "")
            if el is None or not title:
                continue
            act = self.do("click", el)
            after = self.look()
            if act.get("ok") and after["state"] != before["state"]:
                added.append(title)
        if len(added) < 2:
            return self.outcome(before, after, act, [], ["Only one entry could be put on the list."], True)
        about = house.stems(t["el"]["name"])
        links = {normalize_url(e["href"]): bool(about & house.stems(e["name"])) for e in after["elements"] if e["role"] == "link" and same_origin(e.get("href") or "", self.target)
                 and not off_limits(e, self.target) and self.template(e["href"]) != kind}
        for url in sorted(links, key=lambda u: not links[u])[:4]:
            page, _ = self.go(self.place_of(url))
            outs = [e for e in page["elements"] if e["role"] in ("button", "clickable") and e.get("entry") and flows.TAKE_OUT.match(fold(e["name"]))]
            if len(outs) < 2 or sum(fold(a) in fold(page["text"]) for a in added) < 2:
                continue
            act = self.do("click", outs[0])
            after = self.look()
            found = flows.removed_more(outs[0]["name"], page, after) or flows.removed_other(outs[0]["entry"], outs[0]["name"], page, after)
            return self.outcome(page, after, act, found, [] if found else [f"'{outs[0]['entry'][:60]}' was taken out, and nothing else."])
        return self.outcome(before, after, act, [], ["No page shows this list."], True)

    # ---------- files that belong to a row ----------
    def check_row_files(self) -> None:
        """A receipt beside every payment: does each file speak of its own row? And has the export every row of the page?"""
        for page, rows in list(self.row_files.get(self.role, {}).items()):
            if len(rows) < 2 or self.meter.remaining_seconds <= 0:
                continue
            some, read = [rows[-1], rows[0], *rows[1:-1]][:4], []
            for url, row in some:
                got = self.call({"cmd": "fetch_file", "url": url})
                if got.get("ok") and got.get("status") == 200 and got.get("text"):
                    text = re.sub(r"<[^>]+>", " ", got["text"]) if "html" in got.get("type", "") else got["text"]
                    read.append((row, text[:20000]))
            if odd := flows.other_file(read):
                row, want, found = odd
                self.report_file(suspect("agent_file_other", "high", {"label": row[:80], "want": want, "found": found}, f"The file beside this row holds {want}.", f"It holds {found}, which is another row.", ""), page, checks.path_of(some[0][0]))

    def learn_row_files(self, obs: dict) -> None:
        lst = main_list(obs)
        if not lst:
            return
        for c in obs.get("collections", []) if self.role else []:
            links = [u for u in c.get("links") or [] if u]
            if len(links) >= 2 and all(self.is_a_file(u) for u in links):
                self.row_files.setdefault(self.role, {})[obs["url"]] = [(u, i) for u, i in zip(c["links"], c["items"]) if u]
        self.list_links[(self.role, obs["url"])] = list(zip(lst["titles"], lst.get("links") or [None] * len(lst["titles"])))
        if not oracles.has_more_pages(obs):
            self.list_rows[(self.role, obs["url"])] = [fold(t) for t in lst["items"]]

    def shorter(self, name: str, page: str, text: str) -> tuple[int, int] | None:
        """(rows in the file, rows on the page) when the export leaves rows out that its page lists."""
        shown = self.list_rows.get((self.role, page))
        rows = [x for x in text.splitlines()[1:] if x.strip()]
        if not shown or len(shown) >= 60 or not 1 <= len(rows) < len(shown) or re.search(r"\b(?:last|recent|latest|this month|\d+)\b|اخر|هذا الشهر", fold(name)):
            return None
        cells = [[fold(c.strip(' "')) for c in re.split(r"[,;\t]", r)] for r in rows]
        same = sum(any(sum(len(c) >= 4 and c in s for c in r) >= 1 for s in shown) for r in cells)
        return (len(rows), len(shown)) if same >= 0.8 * len(rows) else None

    @staticmethod
    def is_a_file(url: str) -> bool:
        return bool(re.search(r"\.(?:csv|txt|pdf|html?|xml|json)$|(?:^|/)(?:receipt|invoice|download|export)s?(?:/|$)", urlsplit(url).path, re.I))

    # ---------- a filter and what fits nothing ----------
    def nothing_fits(self, t: dict, page: dict):
        """A price range that no entry is in: the page has to say so."""
        lo, hi = find(t["lo"], page) if t["lo"] else None, find(t["hi"], page) if t["hi"] else None
        if not (hi or lo):
            return None
        if hi:
            self.put(hi, "1")
        else:
            self.put(lo, "99000000")
        act = self._enter(hi or lo, page)
        after = self.look()
        return self.outcome(page, after, act, flows.silent_empty(page, after), ["The page answers a range without entries."])

    def other_digits(self, t: dict, high: str, plain: dict):
        """The same highest price as an Arabic keyboard types it."""
        page, _ = self.go(t["place"])
        hi = find(t["hi"], page)
        if hi is None or hi["type"] == "number":
            return None
        value = high.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        self.put(hi, value)
        act = self._enter(hi, page)
        after = self.look()
        all_, few, now = (main_list(o) or {}).get("items", []) if (o := page) else [], (main_list(plain) or {}).get("items", []), (main_list(after) or {}).get("items", [])
        if now and now == all_ and now != few and oracles.check_range(None, high, after) and not any(oracles.BAD.search(x) for x in oracles.added_lines(page, after)):
            t["value"] = value
            return self.outcome(page, after, act, [suspect("agent_digits_ignored", "medium", {"field": hi["name"], "value": value, "plain": high}, f"{value} works like {high}, or the page explains which digits it takes.",
                                                           f"All {len(now)} entries are listed, as if nothing had been entered.", "")])
        return None

    def pause(self, seconds: float) -> None:
        time.sleep(seconds)


def _others(f: dict) -> list[str]:
    """Two other values that the field allows."""
    if f["role"] == "select":
        opts = [o["value"] for o in f["options"] if o["value"] and o["text"] != f["value"]]
        return [opts[0], opts[-1]] if len(opts) >= 2 else opts
    v = checks.parse_money(f["value"] or "")
    if v is None or v <= 0:
        return []
    lo, hi = checks.parse_money(f.get("min") or ""), checks.parse_money(f.get("max") or "")
    out = [x for x in (v * 2, v * 3, v / 2, v * 3 / 4, v + 1) if (lo is None or x >= lo) and (hi is None or x <= hi) and x == int(x)]
    return [str(int(x)) for x in out[:2]]


def calculator(obs: dict, group: int) -> list[dict]:
    """The fields of a box that works something out: numbers and choices only, in a form that changes nothing."""
    fields = [f for f in fields_of(obs, group) if not f.get("disabled")]
    if len(fields) < 2 or any(f.get("posts") or f["role"] not in ("field", "select") or (f["role"] == "field" and f["type"] not in ("number", "range", "text", "")) for f in fields):
        return []
    if any(CARD.search(words(f)) or re.search(r"search|sort|lang|currency|بحث|ترتيب|لغه|عمله", fold(words(f))) for f in fields) or any(f["role"] == "field" and checks.parse_money(f["value"] or "") is None for f in fields):
        return []
    return fields if any(f["role"] == "field" for f in fields) else []
