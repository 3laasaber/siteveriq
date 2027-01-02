"""Cases worked out from what a site says about itself.

The prepared tests know what people expect of any site. They cannot know that this museum gives a discount from ten *paying* visitors. A model can read
that sentence, think of eight adults with two small children, and say what the page must show. So the model writes the case and judges the last page;
code carries it out, step by step, and decides whether it may count:

- a case needs a sentence that really stands on the site, an account that exists and steps on this site;
- every step goes through the same policy as everything else (`do`, `off_limits`, `inputs.allowed`), on approved local copies only;
- "this is wrong" needs words copied from the page. The case is then done again in a new session, the same words must be there again, and the model
  looks at it a second time without having seen its first answer.

Nothing takes the place of a case that the model did not write, and a step that cannot be done is told and not skipped.
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from . import brain, flows, house, inputs, oracles
from .actions import PASSWORD, off_limits
from .oracles import fold

PER_ROUND, STEPS, MENDS = 8, 16, 3
RULES = 12  # most rules that a local model is asked about, one at a time
DO = ["open", "sign_in", "click", "type", "choose", "tick"]
_STEPS = brain.arr(brain.obj(do=brain.s(0, DO), on=brain.s(90), value=brain.s(300)), STEPS)
CASES = brain.obj(cases=brain.arr(brain.obj(rule=brain.s(240), idea=brain.s(200), title=brain.s(90), account=brain.s(60), steps=_STEPS, right=brain.s(240)), PER_ROUND))
ONE = brain.obj(idea=brain.s(200), account=brain.s(60), steps=brain.arr(brain.obj(do=brain.s(0, DO), on=brain.s(90), value=brain.s(120)), 10), working=brain.s(240), right=brain.s(200),
                title=brain.s(90))
MEND = brain.obj(reason=brain.s(160), steps=_STEPS)
VERDICT = brain.obj(reason=brain.s(300), decision=brain.s(0, ["as_expected", "wrong", "cannot_tell"]), quote=brain.s(160), seen=brain.s(200))
SAYS = re.compile(r"\d|\b(?:must|only|cannot|can|may|never|always|until|within|every|each|free|no|not|if|when|unless|after|before|same|both)\b|يجب|فقط|لا |كل |حتي|خلال|قبل|بعد|اذا|مجان|يمكن")
HAPPENED = re.compile(r"\b\d{1,2} [a-z]{3,9} (?:19|20)\d\d\b|\b(?:19|20)\d\d-\d\d")  # an event of one day is no rule
BORDER = re.compile(r"\b(?:more than|less than|at least|at most|up to|from|until|within|only|every|under|over|or more|or less|per|never|cannot|always|first|last)\b|اكثر من|اقل من|علي الاقل|حتي|خلال|فقط|كل |من عمر|دون")
HOW = """Steps: open (on: an address of this site, such as /tickets), sign_in (on: the name of an account; use it to go on as somebody else), click (on: the
words of a link or button), type (on: the words of a field, value: the text), choose (on: the words of a list, value: its entry), tick (on: the words
of a box or round button). Copy the words of controls exactly. Every value you need has to be typed, chosen or ticked: nothing is filled in for you.
Invented people only: addresses at example.com, telephone numbers with 555. A password field takes the word password."""


class Cases:
    """Mixed into AgentRun."""

    def note_book(self, obs: dict) -> None:
        """What a careful reader would write down about this page: its sentences, and what can be done there."""
        path = urlsplit(obs["url"]).path
        rules = bool(house.RULE_PAGE.search(fold(" ".join([*obs.get("headings", [])[:1], obs["title"], re.sub(r"[/_-]", " ", path)]))))
        for text, head in house.sentences(obs):
            if SAYS.search(fold(text)):
                self.book.setdefault(text, (path, head, rules))
        key = (self.role, flows.language_twin(self.template(obs["url"])))
        if key not in self.shelf or len(self.shelf[key]["controls"]) < len(obs["elements"]):
            self.shelf[key] = {"url": obs["url"], "title": obs["title"], "controls": [brain.control(i, e).split("] ", 1)[1] for i, e in brain.shown_controls(obs, 30) if not e["nav"]],
                               "text": " / ".join(x for x in obs.get("lines", []) if x not in self.book)[:260]}

    def case_question(self, did: list[str]) -> str:
        origin = self.target.origin
        said: dict[str, list[str]] = {}
        for text, (path, _, rules) in sorted(self.book.items(), key=lambda x: not x[1][2]):  # the pages about rules first
            said.setdefault(path, []).append(text)
        lines, room = [], 15_000
        for path, texts in said.items():
            part = f"{path}: " + " | ".join(texts)
            lines.append(part[: min(room, 4000)])
            room -= len(lines[-1])
            if room <= 0:
                break
        pages, room = [], 17_000
        for (role, _), p in self.shelf.items():
            part = f"{p['url'].removeprefix(origin) or '/'} ({role or 'visitor'}) \"{p['title']}\": {p['text']}\n   " + "; ".join(p["controls"])
            if (room := room - len(part)) < 0:
                break
            pages.append(part)
        return "\n".join([
            f"Site: {self.site.get('type')} - {self.site.get('purpose')}",
            f"Accounts: visitor (not signed in){''.join(', ' + a.role for a in self.accounts)}. Today is {date.today():%A, %Y-%m-%d}.",
            "<site>", "What the site says about itself:", *lines, "", "Its pages and controls:", *pages, "</site>",
            f"Write up to {PER_ROUND} cases that show whether the site keeps to its own words. Choose what would hurt people most when it is wrong: money, rights, other "
            "people's data, lost work. Work out an example for each where a careless programmer gives another result than a careful one: the border of a limit, two rules at "
            "once, something changed or cancelled afterwards, the same thing seen by somebody else or in another place (list, file, other language).",
            "rule: a sentence copied exactly from the site. idea: why this example. title: the fault in a few words, as it would stand in a report. account: who does it. "
            "right: what the last page has to show when the site is right, with the exact numbers worked out.",
            HOW, *(["Already done, do not repeat:", *did] if did else [])])

    def may_be_case(self, c: dict) -> str:
        """Why this case is not carried out, or nothing."""
        if not any(oracles.quoted(c["rule"], {"text": text, "elements": []}) for text in self.book) and not oracles.quoted(c["rule"], {"text": " ".join(self.book), "elements": []}):
            return "the sentence does not stand on the site"
        if self.who(c["account"]) is None:
            return "there is no such account"
        return "" if len(c["steps"]) and c["right"] else "it has no steps or no expectation"

    def who(self, name: str) -> str | None:
        """The name of an account as it is kept here; "" for a visitor."""
        n = fold(name)
        if re.search(r"visitor|not signed|nobody|زائر", n) and not any(fold(a.role) == n for a in self.accounts):
            return ""
        return next((a.role for a in self.accounts if fold(a.role) == n), None)

    @property
    def writes_cases(self) -> bool:
        return self.lab and self.agent.cases > 0 and self.agent.provider != "none" and self.mode != "none"

    def read_first(self) -> None:
        """Every visitor reads the site before anybody changes it: a claim that a prepared test has approved can show nothing any more."""
        all_ = [None, *self.accounts]
        for i, a in enumerate(all_):
            self.explore(a, share=0.25 / (len(all_) - i), read=True)
        if self.model.local:
            self.by_rule(self.meter.remaining_seconds * 0.6)
        else:
            self.by_cases(max(1, self.agent.cases - 1))

    def by_cases(self, rounds: int) -> None:
        """Rounds of cases until the model has no more, or the time is over."""
        did = self.cases_done
        for _ in range(rounds if self.book else 0):
            if self.meter.remaining_seconds < 60:
                return
            ans = self.think("cases", self.case_question(did), CASES, max_tokens=6000)
            new = 0
            for c in ans["cases"] if ans else []:
                new += self.try_case(c)
                if self.meter.remaining_seconds < 30:
                    return
            if not new:
                return

    def try_case(self, c: dict) -> bool:
        """One case as a test like all others. False when it is no case."""
        did = self.cases_done
        self.usage["cases_written"] += 1
        if why := self.may_be_case(c):
            self.usage["cases_refused"] += 1
            did.append(f"{c['title'][:80]}: not possible, {why}")
            return False
        role = self.who(c["account"])
        if role not in self.home:
            did.append(f"{c['title'][:80]}: not possible, {c['account']} could not sign in")
            return True
        self.role, self.tests, self.pages = role, [], []
        self.call({"cmd": "use_session", "name": role})
        self.add_test({"id": "", "type": "case", "el": {"selector": "", "role": "page", "name": "", "nav": False, "group": None, "href": None}, "label": c["title"],
                       "case": c, "steps": list(c["steps"]), "mends": 0}, self.place_of(self.home[role]), 1, expect=c["right"], by="ai")
        for t in self.tests:
            self.guarded(self.run_test, t)
            did.append(f"{c['title'][:80]}: {t.get('told') or 'could not be carried out'}")
        self.tests = []
        self.save_usage()
        return True

    # ---------- one rule at a time, for a small model ----------
    def rules_worth_asking(self) -> list[str]:
        """The sentences that most likely hold a rule with a border, the best first and each only once per language twin."""
        worth = lambda text, rules: (2 * rules + 2 * bool(re.search(r"\d", text)) + 3 * bool(BORDER.search(fold(text))) + bool(re.search(r"[€$£%]", text)))  # noqa: E731
        got = sorted(((worth(t, r), -n, t, p) for n, (t, (p, _, r)) in enumerate(self.book.items())), reverse=True)
        out, seen = [], set()
        for w, _, text, path in got:
            key = (flows.language_twin(path), tuple(re.findall(r"\d+", fold(text))))
            if w >= 5 and len(text) < 220 and not HAPPENED.search(fold(text)) and (not key[1] or key not in seen):
                seen.add(key)
                out.append(text)
        return out[:RULES]

    def rule_question(self, rule: str) -> str:
        origin, want = self.target.origin, house.stems(rule)
        near = sorted(self.shelf.items(), key=lambda x: -len(want & house.stems(" ".join([x[1]["title"], x[1]["text"], *x[1]["controls"]]))))[:3]
        pages = [f"Page {p['url'].removeprefix(origin) or '/'} (as {role or 'visitor'}) \"{p['title'][:60]}\"\n  " + "\n  ".join(p["controls"][:14]) for (role, _), p in near]
        return "\n".join([
            f"A website says: \"{rule}\"", "Write one test that shows whether the website really does this. Use an example at the border of the rule and work out the right answer.",
            "idea: which example, and why a careless programmer gets it wrong. working: the sum or the reason, step by step. right: what the last page shows when the website is right.",
            f"account: who does it, one of: visitor{''.join(', ' + a.role for a in self.accounts)}. Today is {date.today().isoformat()}.",
            "title: the fault in a few words.", HOW, "<site>", *pages, "</site>"])

    def by_rule(self, seconds: float) -> None:
        end = self.meter.elapsed + seconds
        for rule in self.rules_worth_asking():
            if self.meter.elapsed > end or self.meter.remaining_seconds < 60:
                return
            ans = self.think("cases", self.rule_question(rule), ONE, max_tokens=700)
            self.usage["rules_asked"] += 1
            if ans:
                self.try_case({"rule": rule, **ans, "idea": f"{ans['idea']} {ans['working']}"})

    # ---------- carry out ----------
    def _case(self, t: dict, el: dict, before: dict):
        first, obs, act, n = before, before, {"ok": True, "requests": [], "dialogs": [], "status": None}, 0
        while n < len(t["steps"]):
            step = t["steps"][n]
            got, why = self.case_step(step, obs)
            if why:
                if self.quiet or t["mends"] >= MENDS or not self.mend(t, n, why, obs):
                    t["told"] = f"stopped at step {n + 1}, {why}"
                    return self.outcome(first, obs, act, [], [f"Not decided: step {n + 1} ({step['do']} \"{step['on'][:60]}\") could not be done: {why}."], unclear=True)
                continue
            first, act, obs, n = obs, got, self.look(), n + 1
            self.remember(obs)
        if self.quiet:  # the repetition: whether the same words stand there is decided by who asked for it
            return self.outcome(first, obs, act, [], [])
        return self.judged(t, first, obs, act)

    def case_step(self, step: dict, obs: dict) -> tuple[dict | None, str]:
        """(what happened, why it was not possible)"""
        do, on = step["do"], step["on"]
        if do == "open":
            url = urljoin(self.target.origin + "/", on.strip())
            act = self.do("goto", value=url, label=on)
            return (act, "") if act.get("ok") else (None, str(act.get("error") or "the page does not open"))
        if do == "sign_in":
            role = self.who(on)
            account = next((a for a in self.accounts if a.role == role), None)
            if role is None:
                return None, "there is no such account"
            self.call({"cmd": "new_session", "name": "case"})
            if account is None:
                return self.do("goto", value=self.target.url, label="visitor"), ""
            return ({"ok": True, "requests": [], "dialogs": [], "status": None}, "") if self.sign_in(account) else (None, f"{role} could not sign in")
        e = named(on, obs, do)
        if e is None:
            return None, f"there is no {'control' if do == 'click' else 'field'} with these words on the page"
        if why := off_limits(e, self.target):
            return None, why
        if do == "click":
            act = self.do("click", e)
            return (act, "") if act.get("ok") else (None, str(act.get("error") or "the click did nothing"))
        value = ("false" if step["value"].strip().lower() in ("false", "off", "no") else "true") if do == "tick" else PASSWORD if e["type"] == "password" else inputs.allowed(e, step["value"])
        if value == "" or value is None:
            return None, f"\"{step['value'][:40]}\" may not be entered in \"{e['name'][:40]}\"" + (f"; it offers {', '.join(o['text'] for o in e['options'][:12])}" if e.get("options") else "")
        act = self.put(e, value)
        return (act, "") if act.get("ok") else (None, str(act.get("error") or "nothing could be entered"))

    def mend(self, t: dict, n: int, why: str, obs: dict) -> bool:
        """The page is not as the model thought. It sees the page and writes the rest of the steps anew; what was done stays done."""
        t["mends"] += 1
        self.usage["cases_mended"] += 1
        c, done = t["case"], [told(x) for x in t["steps"][:n]]
        ans = self.think("cases", "\n".join([
            "You are carrying out a test case and one step was not possible. Write the steps that are left, from the page that is open now. No steps if it cannot be done.",
            f"Case: {c['title']}. {c['idea']}", f"Rule of the site: {c['rule']}", f"At the end the page has to show: {c['right']}",
            "Done so far:\n" + brain.lines_of(done), f"Not possible: {told(t['steps'][n])}: {why}", HOW, "<page>", brain.describe(obs, text=1800), "</page>"]), MEND, max_tokens=1500)
        if not ans or not ans["steps"]:
            return False
        t["steps"] = [*t["steps"][:n], *ans["steps"]][: STEPS + 8]
        return True

    def judged(self, t: dict, first: dict, obs: dict, act: dict):
        c = t["case"]
        ans = self.think("cases", "\n".join([
            "A test case was carried out on a website. Compare what the last page shows with the rule, and work the numbers out again yourself.",
            "decision: wrong only when the page clearly goes against the rule; cannot_tell when the steps did not lead to what was to be seen, or the rule leaves room. "
            "quote: words copied exactly from the page that show the fault (for cannot_tell and as_expected: that show it is right, or nothing). seen: what the site did, in one sentence.",
            f"Rule of the site: {c['rule']}", f"Case: {c['idea']}", f"Expected before the test: {c['right']}", "Steps:\n" + brain.lines_of([told(x) for x in t["steps"]]),
            "New after the last step: " + " / ".join(oracles.added_lines(first, obs, 8)), "<page>", brain.describe(obs, text=4000), "</page>"]), VERDICT, max_tokens=900)
        if not ans or ans["decision"] == "cannot_tell":
            t["told"] = "not decided" + (f", {ans['reason'][:120]}" if ans else "")
            return self.outcome(first, obs, act, [], [f"Not decided: {ans['reason'] if ans else 'the AI model gave no usable answer.'}"], unclear=True)
        if ans["decision"] == "as_expected":
            t["told"] = "the site is right"
            return self.outcome(first, obs, act, [], [ans["seen"] or "The site keeps to its rule."])
        if not oracles.quoted(ans["quote"], obs):
            self.usage["claims_without_quote"] += 1
            t["told"] = "not decided"
            return self.outcome(first, obs, act, [], ["Not decided: the words that should prove the fault are not on the page."], unclear=True)
        t["told"] = "a fault"
        s = {"kind": "agent_judged", "severity": "high", "quote": ans["quote"], "expected": c["right"], "observed": ans["seen"], "evidence": {"rule": c["rule"]},
             "params": {"title": c["title"], "expected": f"{c['right']} (\"{c['rule']}\")", "observed": ans["seen"]}}
        page = self.place_of(obs["url"])
        # Some things can be done only once (a claim is approved). Then the result has to stand there in a new session too.
        s["proof"] = lambda: self.repeat(s, t) or self.read_again(s, page, lambda o: oracles.quoted(s["quote"], o))
        return self.outcome(first, obs, act, [s], [])


def named(words: str, obs: dict, do: str) -> dict | None:
    """The control with these words: exactly, else the only one that begins with or contains them."""
    roles = {"click": ("button", "link", "clickable", "tab", "menuitem", "checkbox", "radio", "switch"), "type": ("field",), "choose": ("select",), "tick": ("checkbox", "radio", "switch")}[do]
    have, want = [e for e in obs["elements"] if e["role"] in roles], fold(re.sub(r"^(?:button|link|field|select|radio|checkbox)\s+", "", words.strip()).strip(" \"'“”«»"))
    if not want:
        return None
    for fits in (lambda n: n == want, lambda n: n.startswith(want) or want.startswith(n) and len(n) > 5, lambda n: want in n):
        if got := [e for e in have if e["name"] and fits(fold(e["name"]))]:
            own = [e for e in got if not e.get("nav")] or got
            return own[0] if len(own) == 1 or fits(want) and fold(own[0]["name"]) == want or len({fold(e["name"]) for e in own}) == 1 else None
    return None


def told(step: dict) -> str:
    return f"{step['do']} \"{step['on']}\"" + (f": {step['value']}" if step["value"] else "")

