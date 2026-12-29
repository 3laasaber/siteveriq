"""The model reaches a goal by itself, one step at a time: observe, decide, act, verify, adapt.

Each goal (a mission) has a browser session of its own. The model sees the page as it is now and what its last steps really
did, and answers with one step and with what should happen. Code decides whether that step is allowed, performs it, checks
the expectation on the page, and tells the model the truth about it. A goal counts as reached only when words that the model
quotes as proof are on the page, and when code finds the state that the goal names (goals.py): something in the bag, a form
that the site accepted.

While the model thinks, the browser goes on with other tests. When the model gives no usable answer, the goal ends and says
so: no prepared step takes its place.
"""

from __future__ import annotations

import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

from ..scope import same_origin
from ..worker_client import WorkerError
from . import brain, flows, goals, inputs, oracles
from .actions import CARD, PASSWORD, SIGN_OUT, fields_of, find, off_limits, submit_of, words
from .oracles import fold

SESSION = "goal"
MAX_MOVES = 14  # steps for one goal
MAX_MISSES = 3  # steps in a row that were refused, failed or changed nothing
ABOUT_CODE = re.compile(r"\bcodes?\b|coupon|promo|discount|voucher|كود|كوبون|خصم|قسيمة", re.I)
ABOUT_DELIVERY = re.compile(r"deliver|shipping|شحن|توصيل", re.I)
TAB = {"new": " in a new tab, go_back closes it", "closed": ", the tab before"}
FIELDS = ("field", "select", "checkbox", "radio", "switch")


@dataclass
class Move:
    op: str  # click, type, choose, tick, send_form, go_back
    el: dict | None = None
    value: str = ""
    filled: list = field(default_factory=list)  # send_form: what was typed, so that a repetition types the same

    def at(self, obs: dict) -> tuple:
        return obs["state"], self.op, self.el["selector"] if self.el else "", self.value if self.op != "click" else ""

    def told(self) -> str:
        name = f"\"{self.el['name'][:60]}\"" if self.el else ""
        with_ = f" with \"{self.value[:40]}\"" if self.value else ""
        return {"click": f"click {name}", "type": f"type \"{self.value}\" into {name}", "choose": f"choose \"{self.value}\" in {name}",
                "tick": f"tick {name}", "send_form": f"fill in the form{with_} and press {name}", "go_back": "go back"}[self.op]


@dataclass
class Journey:
    mission: dict
    role: str
    start: str
    obs: dict | None = None
    first: dict | None = None  # the page on which the goal began
    moves: list[Move] = field(default_factory=list)
    history: list[str] = field(default_factory=list)
    misses: int = 0
    unproven: int = 0
    checks: list[dict] = field(default_factory=list)  # what the last look at the goal's state gave
    silent: int = 0  # answers that could not be used
    trail: list[dict] = field(default_factory=list)  # each step with the page before and after it
    been: dict = field(default_factory=dict)  # what was done on which page, and what it led to
    stale: bool = False  # a person used the browser since the page was read
    answer: dict | None = None
    news: list[str] = field(default_factory=list)
    asked_with: list = field(default_factory=list)  # (question, answer), kept when the goal is reached


def holds(check: str, words_: str, before: dict, after: dict, act: dict, names: list[str] | None = None) -> bool | None:
    """Did what the model expected happen? None: it named nothing that can be checked."""
    w = fold(words_).strip(" .\"'«»“”")
    if check in ("words_appear", "words_gone"):
        if len(w) < 2:
            return None
        there = lambda o: oracles.quoted(words_, o)  # noqa: E731
        return there(after) if check == "words_appear" else there(before) and not there(after)
    if check == "new_page":
        return after["url"].split("#")[0] != before["url"].split("#")[0] or after["headings"][:1] != before["headings"][:1]
    if check in ("list_shorter", "list_longer"):
        a, b = oracles.main_list(before), oracles.main_list(after)
        if not a:
            return None
        return (b["count"] if b else 0) < a["count"] if check == "list_shorter" else bool(b) and b["count"] > a["count"]
    if check == "refused":
        return oracles.refused(before, after, act, names)
    return None


def moved_on(before: dict, after: dict) -> bool:
    """Did typing alone bring something new, as in a search that answers while one types?"""
    return after["url"] != before["url"] or bool(oracles.added_lines(before, after, 1))


def shown(words_: str, obs: dict) -> bool:
    w = fold(words_)
    return len(w) >= 3 and (oracles.quoted(words_, obs) or w in fold(obs["title"]))


def shown_new(words_: str, first: dict, now: dict) -> bool:
    """Words that were there before the first step prove nothing, unless they are now what the page is about."""
    w = fold(words_)
    return not shown(words_, first) or now["url"] != first["url"] and (w in fold(now["title"]) or any(w in fold(h) for h in now["headings"]))


class Journeys:
    """Part of AgentRun."""
    journey: Journey | None = None

    # ---------- which goal ----------
    def next_goal(self) -> dict | None:
        """A goal that nobody has reached, and that this kind of visitor has not tried."""
        if not self.agent.goals:
            return None
        # Visitors who are not signed in try two goals of the plan: the accounts can do more. What a person asked for always counts.
        enough = not self.role and self.accounts and len([m for m in self.missions if "" in m.get("tried", []) and m.get("by") != "person"]) >= 2
        first = sorted(self.missions, key=lambda m: (m.get("by") != "person", len(m.get("tried", []))))  # what nobody has tried comes before a second try
        return next((m for m in first if m.get("title") and (not enough or m.get("by") == "person") and m["status"] != "problem" and self.role not in m.setdefault("tried", [])
                     and not (m.get("goal") or {}).get("reached")), None)

    def goal_left(self) -> bool:
        return self.journey is not None or (bool(self.missions) and self.next_goal() is not None)

    def pursue(self) -> bool:
        """One turn of the goal in hand, if its answer has arrived. True when the browser was used."""
        j = self.journey
        if j is None:
            if (m := self.next_goal()) is None:
                return False
            self.begin(m)
            return True
        if j.answer is None:
            return False
        with self.visiting(j.role):
            self.turn(j)
        if j.role != self.role:
            self.call({"cmd": "use_session", "name": self.role})
        return True

    @contextmanager
    def visiting(self, role: str):
        """A goal can take longer than the time of the visitor who began it. What it finds belongs to that visitor."""
        if role == self.role:
            yield
            return
        now, mine = self.role, (self.pages, self.queued, self.per_template, self.more)
        self.role, (self.pages, self.queued, self.per_template, self.more) = role, self.rest.get(role, ([], set(), {}, []))
        try:
            yield
        finally:
            self.rest[role] = (self.pages, self.queued, self.per_template, self.more)
            self.role, (self.pages, self.queued, self.per_template, self.more) = now, mine

    def begin(self, m: dict) -> None:
        m["tried"].append(self.role)
        j = self.journey = Journey(m, self.role, self.home.get(self.role) or self.target.url)
        self.usage["goals_tried"] += 1
        m.update(status="running", goal={"reached": False, "steps": 0, "by": self.role})
        self.tell_mission(m)
        try:
            self.call({"cmd": "new_session", "name": SESSION})
            account = next((a for a in self.accounts if a.role == self.role), None)
            if account and self.sign_in(account) is None:
                return self.finish("blocked", "Signing in did not work.")
            self.do("goto", value=j.start, label=j.start)
            j.obs = j.first = self.look()
            self.ask_for_step(j)
        except WorkerError:
            self.finish("blocked", "The browser stopped answering.")
            raise
        finally:
            self.call({"cmd": "use_session", "name": self.role})

    # ---------- decide ----------
    def ask_for_step(self, j: Journey, arrived: bool = False) -> None:
        """What to do next. `arrived`: something new is on the page, so first a short question whether the goal is reached already."""
        j.answer = None
        about = [j.role, j.mission["title"], "\n".join(j.history), [brain.control(i, e) for i, e in brain.shown_controls(j.obs, brain.STEP_CONTROLS)]]
        if arrived:
            def looked(ans: dict | None) -> None:
                proof = self.proof(j, ans["words"], ans["shows"]) if ans and ans["decision"] == "done" else ""
                if proof and not self.is_reached(j, proof):
                    if (note := f"the goal is not reached yet: {goals.why_not(j.checks)}") not in j.history:
                        j.history.append(note)
                    self.ask_for_step(j)
                elif proof:
                    j.answer = {"action": "done", "seen": ans["shows"], "words": proof}
                else:  # not there yet, or it says so without any proof on the page
                    self.ask_for_step(j)
            return self.put_question(j, ["arrived", *about], brain.arrived(j.mission["title"], j.history, j.obs), brain.ARRIVED, looked, 120, "Answer in JSON.")
        text = brain.step(j.mission["title"], self.site, j.history, j.obs, j.role, self.lab, j.news, self.told(j))

        def use(ans: dict | None) -> None:
            j.answer = ans if ans is not None else {"action": "none"}
        self.put_question(j, ["step", *about], text, brain.STEP, use, 190, brain.SYSTEM)

    def put_question(self, j: Journey, key: list, text: str, schema: dict, then, max_tokens: int, system: str) -> None:
        def use(ans: dict | None) -> None:
            if self.journey is j:
                if ans is not None:
                    j.asked_with.append((key, ans, page))
                then(ans)
        page = j.obs["text"]
        if known := self.recall("goal", *key, text=page):
            use(known)
        else:
            self.usage["goal_questions"] += 1
            self.later("step", text, schema, use, max_tokens=max_tokens, system=system)

    def told(self, j: Journey) -> list[str]:
        """What a visitor who had read the site would know about this goal: the words of its own offers. Others would only lead astray."""
        goal = j.mission["title"]
        known = ([w for _, _, w in self.codes] if ABOUT_CODE.search(goal) else []) + ([w for _, w in self.promised] if ABOUT_DELIVERY.search(goal) else [])
        return [w for w in dict.fromkeys(known) if not oracles.quoted(w, j.obs)][:3]

    # ---------- act and verify ----------
    def turn(self, j: Journey) -> None:
        d, j.answer = j.answer, None
        if j.stale:  # the decision was about a page that may have changed: look again, then decide again
            return self.look_again(j)
        if d["action"] == "none":
            j.silent += 1
            return self.finish("blocked", "The AI model gave no usable answer.") if j.silent >= 2 else self.ask_for_step(j)
        if d["action"] == "done":
            return self.claim_done(j, d)
        if d["action"] == "stuck":
            return self.finish("blocked", d["seen"] or "The AI model found no way to go on.")
        if d["action"] == "problem":
            self.report_seen(j, d)
            return self.finish("blocked", d["seen"]) if j.misses >= MAX_MISSES else self.ask_for_step(j)
        move, why = self.checked_move(j, d)
        if move and (led := j.been.get(move.at(j.obs))):  # a small model likes to walk in circles
            why = f"you did exactly this here before ({move.told()}) and it led to {led}. Use another control, or answer done if the goal is reached"
        if why:
            j.misses += 1
            j.history.append(f"{d['action']} [{d['control']}]: not possible, {why}")
            return self.finish("blocked", why) if j.misses >= MAX_MISSES else self.ask_for_step(j)
        found, self.busy_with = [], "goal"
        try:
            self.call({"cmd": "use_session", "name": SESSION})
            found = self.carry_out(j, move, d)
            if len(j.moves) >= MAX_MOVES:
                self.finish("blocked", f"Not reached in {MAX_MOVES} steps.")
            elif j.misses >= MAX_MISSES:
                self.finish("blocked", "Three steps in a row led nowhere.")
            else:
                self.ask_for_step(j, arrived=bool(j.news) and move.op not in ("type", "choose", "tick"))
        except WorkerError:
            self.finish("blocked", "The browser stopped answering.")
            raise
        finally:
            self.busy_with = ""
            self.call({"cmd": "use_session", "name": self.role})
        t = self.as_test(j)
        for s in found:
            self.raise_suspect(s, t, self.meter.steps)

    def after_person(self) -> None:
        if self.journey:
            self.journey.stale = True

    def look_again(self, j: Journey) -> None:
        self.call({"cmd": "use_session", "name": SESSION})
        try:
            before, j.obs, j.stale = j.obs, self.look(), False
            j.news = oracles.added_lines(before, j.obs, 8)
            j.history.append("a person used the browser" + (" and changed the page" if j.obs["state"] != before["state"] else ""))
            self.ask_for_step(j)
        finally:
            self.call({"cmd": "use_session", "name": self.role})

    def checked_move(self, j: Journey, d: dict) -> tuple[Move | None, str]:
        """The step as it may be done, or why not. The model has no other way to the browser."""
        op = d["action"]
        if op == "go_back":
            return Move(op), ""
        el = dict(brain.shown_controls(j.obs, brain.STEP_CONTROLS)).get(d["control"])
        if el is None:
            return None, "there is no control with that number"
        if why := off_limits(el, self.target):
            return None, why
        if SIGN_OUT.match(el["name"].strip()):
            return None, "signing out ends the test"
        inputs_ = fields_of(j.obs, el["group"])
        if op in ("click", "send_form"):
            if el["role"] in FIELDS:
                return None, "this is a field: type, choose or tick"
            if not self.lab and any(f["type"] != "search" for f in inputs_) and len(inputs_) > 2:
                return None, "forms are not sent on a live website"
            if op == "send_form" and not inputs_:
                op = "click"
            return Move(op, el, d["value"]), ""
        if op == "tick":
            return (Move(op, el, "false" if el["checked"] else "true"), "") if el["role"] in ("checkbox", "radio", "switch") else (None, "this control cannot be ticked")
        if el["role"] not in ("field", "select"):
            return None, "this control takes no text"
        if el["type"] == "password":
            return Move("type", el, PASSWORD), ""
        if CARD.search(words(el) + " " + (el.get("autocomplete") or "")):
            value = dict((f["selector"], v) for f, v in self.good(j.obs, el)).get(el["selector"], "")
        else:
            value = inputs.allowed(el, d["value"])
        if not value:
            return None, f"\"{d['value'][:40]}\" may not be entered here"
        return Move("choose" if el["role"] == "select" else "type", el, value), ""

    def do_move(self, move: Move, before: dict) -> dict:
        """The same code acts for the model and for the repetition that proves a problem."""
        if move.op == "go_back":
            return self.do("back", label="Back")
        el = find(move.el, before)
        if el is None:
            return {"ok": False, "error": "the control is gone", "requests": [], "dialogs": [], "status": None}
        if move.op == "send_form":
            if move.filled:
                by_place = {f["selector"]: f for f in fields_of(before, el["group"])}
                values = [(by_place[sel], v) for sel, v in move.filled if sel in by_place]
            else:  # what the model has typed already stays; the rest gets good data
                mine = {m.el["selector"] for m in self.journey.moves if m.op in ("type", "choose", "tick")} if self.journey else set()
                values = [(f, v) for f, v in self.good(before, el, move.value) if f["selector"] not in mine]
                texts = [f for f in fields_of(before, el["group"]) if f["role"] == "field" and f["type"] != "password" and not CARD.search(words(f))]
                if len(texts) == 1 and (said := inputs.allowed(texts[0], move.value)):  # a search box, a code: the model's own word
                    values = [(f, v) for f, v in values if f["selector"] != texts[0]["selector"]] + [(texts[0], said)]
                move.filled = [(f["selector"], v) for f, v in values]
            self._fill(values)
        if move.op in ("type", "choose", "tick"):
            return self.put(el, move.value)
        return self.do("click", el)

    def carry_out(self, j: Journey, move: Move, d: dict) -> list[dict]:
        before, idx, began = j.obs, self.meter.steps + 1, time.time()
        self.live.publish("action", step=idx, phase="start", test=True, kind=move.op, label=move.told(), reason=d["seen"], expect=d["expect"],
                          value=None, mission=j.mission["id"], goal=True)
        act = self.do_move(move, before)
        after = self.look()
        self.remember(after)
        j.obs = after
        j.moves.append(move)
        j.trail.append({"before": before, "after": after, "move": move, "act": act})
        j.mission["goal"]["steps"] = len(j.moves)
        self.usage["goal_steps"] += 1
        names = [f["name"] for f in fields_of(before, move.el["group"])] if move.el else None
        came = holds(d["check"], d["words"], before, after, act, names)
        if move.op in ("type", "choose", "tick") and not came:  # what was entered stands there: that is all this step can show
            now = find(move.el, after)
            came = None if now is None else (str(bool(now["checked"])).lower() == move.value if move.op == "tick" else fold(move.value) == fold(now["value"] or "") or
                                             any(o["value"] == move.value and fold(o["text"]) == fold(now["value"] or "") for o in now.get("options") or []))
        moved = after["state"] != before["state"]
        j.misses = 0 if moved and act.get("ok") else j.misses + 1
        j.news = oracles.added_lines(before, after, 8)
        done = "done" if act.get("ok") else f"failed ({str(act.get('error'))[:60]})"
        saw = "" if came is None else " As expected." if came else f" NOT as expected ({d['expect'][:70]})."
        waits = move.op == "type" and came and not moved_on(before, after) and submit_of(after, move.el["group"])
        head = f"\"{(after['headings'] or [after['title']])[0][:50]}\"" if after["url"] != before["url"] else ""
        j.been[move.at(before)] = (f"the page {head}" if head else "a change here" if moved else "nothing") + (f": {j.news[0][:60]}" if j.news and moved else "")
        j.history.append(f"{move.told()}: {done}.{saw}" + (f" Now on the page {head}{TAB.get(act.get('tab'), '')}." if head else f" Not sent yet: press \"{waits['name'][:40]}\"." if waits else "" if moved else " The page did not change."))
        observed = " / ".join(j.news[:2])[:160] or ("the page changed" if moved else "nothing changed on the page")
        if self.lab and any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in act.get("requests", [])):
            self.sent += 1
        if same_origin(after["url"], self.target) and (after["signals"].get("main_status") or 200) < 400:
            self.follow(after)
        new = 0
        if f"{self.role}|{self.page_key(after)}" not in self.sensed:
            new = self.sense(after, idx, submitted=move.op == "send_form")
        self.map_page(after, None, label=move.told())
        self.log_step(idx, "goal", move.told(), d["seen"] or d["expect"], after, act, new, began, {"mission": j.mission["id"], "value": move.value if move.op in ("type", "choose") else None})
        self.live.publish("action", step=idx, phase="done", test=True, kind=move.op, label=move.told(), ok=came is not False, undecided=came is None, observed=observed,
                          mission=j.mission["id"], goal=True)
        return self.wrong_after(move, before, after, act)

    def wrong_after(self, move: Move, before: dict, after: dict, act: dict) -> list[dict]:
        """What can be calculated or read about this one step."""
        if after.get("refused", 0) > before.get("refused", 0):
            return []  # the browser held it back on a live site
        found = []
        if move.op in ("click", "send_form") and act.get("ok") and move.el:
            found = oracles.check_told(before, after, act) or (oracles.check_dead(move.el, before, after, act) if move.op == "click" else []) \
                or (flows.removed_more(move.el["name"], before, after) if self.lab else [])
        return found + [s for s in self.numbers(after) if s["kind"] not in {f["kind"] for f in found}]

    # ---------- say what came of it ----------
    def as_test(self, j: Journey) -> dict:
        from .runner import Place
        return {"type": "goal", "place": Place(j.start), "el": None, "label": j.mission["title"], "value": "", "mission": j.mission["id"], "key": f"goal-{j.mission['id']}-{j.role}",
                "moves": list(j.moves)}

    def report_seen(self, j: Journey, d: dict) -> None:
        """The model says that something is wrong. It needs the page's own words, and it has to happen again."""
        j.misses += 1
        title, quote = d["seen"], d["words"]
        ok = self.claim({"title": title[:80], "quote": quote, "expected": d["expect"], "observed": quote, "severity": "medium"}, self.as_test(j), self.meter.steps, j.obs)
        j.history.append(f"report \"{title[:60]}\": " + ("confirmed" if ok else "noted. Go on with the goal"))

    def claim_done(self, j: Journey, d: dict) -> None:
        on_page = bool(j.moves) and shown(d["words"], j.obs)
        proof = self.proof(j, d["words"], d["seen"])
        if proof and self.is_reached(j, proof):
            return self.arrived(j, proof)
        j.unproven += 1
        if proof:
            why = goals.why_not(j.checks)
            wrong_sum = [c["name"] for c in j.checks if c["ok"] is False] == ["total"]
            if j.unproven >= 3 or wrong_sum:  # nobody can go on to a right total
                return self.finish("blocked", f"Not reached: {why}.")
            j.history.append(f"done: not accepted, {why}")
            return self.ask_for_step(j)
        if j.unproven >= 2:
            return self.finish("blocked", "The AI model said it was done, and the page does not show it.")
        j.history.append("done: not accepted. " + ("Nothing has been done yet." if not j.moves else "Those words were there from the start and prove nothing. Copy words that only the reached goal shows."
                                                   if on_page else "The words you gave as proof are not on the page."))
        self.ask_for_step(j)

    def proof(self, j: Journey, words_: str, seen: str) -> str:
        """Words of the answer that are on the page and were not there from the start."""
        said = [words_, *re.split(r"\s+/\s+|(?<=[.!?])\s+", seen)]
        return next((w for w in said if j.moves and shown(w, j.obs) and shown_new(w, j.first, j.obs)), "")

    def is_reached(self, j: Journey, proof: str) -> bool:
        """The words are there. Is the state there that the goal names?"""
        j.checks = goals.judge(j.mission["title"], j.first, j.trail, j.obs, proof)
        if ok := goals.reached(j.checks):
            return ok
        self.usage["goals_refused"] += 1
        return False

    def arrived(self, j: Journey, proof: str) -> None:
        for key, ans, text in j.asked_with:
            self.memory.keep("goal", ans, *key, text=text)
        self.finish("passed", proof, reached=True)

    def finish(self, status: str, result: str, reached: bool = False) -> None:
        j, self.journey = self.journey, None
        self.waiting = [w for w in self.waiting if w[1] != "step" or not w[0].cancel()]
        m = j.mission
        m["goal"].update(reached=reached, steps=len(j.moves), result=result[:200], checks=[{k: c[k] for k in ("name", "ok", "params")} for c in j.checks])
        self.usage["goals_reached"] += reached
        m["status"] = "problem" if m["status"] == "problem" else status
        if m["status"] != "problem":
            m["result"] = result[:200]
        self.tell_mission(m)

    def tell_mission(self, m: dict) -> None:
        self.live.publish("mission", **{k: v for k, v in m.items() if k != "tried"})
