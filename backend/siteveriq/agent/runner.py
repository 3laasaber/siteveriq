"""The autonomous scan: understand the site, plan missions, act in a real browser, judge, and prove each problem.

The model decides what to test, in which order and with which data. Code decides what is allowed, performs the
actions, measures the outcome and repeats every suspected problem in a fresh session before it is reported.
"""

from __future__ import annotations

import base64
import re
import time
import traceback
from concurrent.futures import TimeoutError as NotYet
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlsplit

from .. import checks
from ..orchestrator import RunContext, seen_on, tidy
from ..scope import looks_destructive, normalize_url, same_origin
from ..worker_client import WorkerError, WorkerTimeout
from .. import ledger
from . import brain, facts, flows, habits, house, inputs, laws, limits, oracles, outcomes
from .actions import AGREE, CARD, days_after, LOGIN_LINK, SEARCH, SIGN_OUT, SORT, fields_of, find, good_values, is_coupon, is_file, lettered, off_limits, options, page_key, parent, shape, submit_of, template, words
from .cases import Cases
from .returns import Returns
from .habits import Habits
from .journey import SESSION, Journeys, holds  # noqa: F401
from .memory import Memory
from .model import BudgetSpent, ModelError, make_model
from .oracles import fold, main_list, suspect
from .texts import SECURITY
from .thinker import Thinker
from .trials import ACTS, COLLECTS, NEXT_PART, Trials, calculator

MAX_PER_TEMPLATE = 3
MAX_RESTARTS = 2  # of the browser in one scan
MAX_LEFTOVERS = 40  # further pages of a known kind, opened once each when everything else is done and time is left
CHECK = "check"  # name of the clean session used to repeat a problem
TAG = '<i data-iye="1">iye</i>'  # harmless: shows as text when the site escapes it


def holds(value: str, obs: dict) -> bool:
    """Is this value shown, as a word of its own?"""
    value = value.strip()
    more = r"(?<!\d[ -])", r"(?![ -]\d)"  # 0555 is not shown by the example "0555 010 200"
    return len(value) >= 3 and re.search(rf"(?<!\w){more[0] if value.isdigit() else ''}{re.escape(value)}(?!\w){more[1] if value.isdigit() else ''}", obs["text"]) is not None


class PageUnreadable(RuntimeError):
    pass


class Skipped(Exception):
    """A person asked to leave out what is running now."""


class Disturbed(Exception):
    """A person used the browser in the middle of a test or a visit: what the page shows now is not its result."""


class TimeUp(Exception):
    pass


@dataclass(frozen=True)
class Account:
    role: str
    username: str
    password: str = field(repr=False)
    login_url: str = ""


@dataclass
class Place:
    """How to get to a page: its address, then the controls to use from there."""
    url: str
    clicks: tuple = ()
    came: str = "opening the address"
    missing: bool = False  # an entry that does not exist: answering 404 is right
    done: bool = False  # a control of something already completed
    next_step: bool = False  # reached by sending a form: the next step of something that was begun
    tongue: str = ""  # the language the page declared when tests were planned for it

    def key(self) -> str:
        return self.url + "".join(">" + c["name"] for c in self.clicks)


@dataclass
class Outcome:
    before: dict
    after: dict
    act: dict
    suspects: list = field(default_factory=list)
    facts: list = field(default_factory=list)
    unclear: bool = False  # the test ran and says nothing about the site, for good or bad


ADMIN = re.compile(r"/(admin\w*|manage(ment)?|staff|internal|back-?office|superuser)(/|$)", re.I)
ONE_CAUSE = {"agent_raw_code", "agent_currency", "agent_opens_other", "agent_garbled", "agent_percent_wrong", "agent_direction", "agent_count_stale", "agent_weekday", "agent_closed_day", "agent_sort_one_way"}  # proved once, they are not proved again on every page
# These send something away; their fields are expected to start again.
PER_LANGUAGE = {"agent_untranslated", "agent_lang_wrong", "agent_direction", "agent_garbled", "agent_weekday", "agent_judged"}  # a fault of one language, not of the page
ODD = "+966 (5*"  # characters that people paste into a search box and that some servers take for commands
CARD_NUMBER = re.compile(r"card.?(number|no)|cc-number|رقم البطاقة", re.I)
ORDERS = re.compile(r"/(orders?|bookings?|trips?|purchases?|invoices?|reservations?|appointments?|payments?|tickets?|account)/?$", re.I)
EDITS = re.compile(r"/[^/]*\d[^/]*/(edit|change|update|manage)/?$", re.I)
SHOWS = re.compile(r"\b(?:show|display|share|publish)\b.*?\b(e-?mail|phone|address|birthday|location)\b|(?:اظهار|اظهر|عرض|مشاركه).*?(البريد|الهاتف|العنوان)")
ALIKE = {"e-mail": "e-?mail", "email": "e-?mail", "location": "city|location|address", "birthday": "birth"}
TAKEN_ONCE = re.compile(r"(^|&)(slot|time|seat|table|room)=", re.I)
RECORD = re.compile(r"^(.*/)(\d+)(/.*)?$")
MOVES = re.compile(r"\b(change|move|reschedule)\b|نقل|تغيير", re.I)
GONE = re.compile(r"cancell?ed|(was|been|is) (moved|replaced|rescheduled)|moved to|status:? (moved|replaced|rescheduled)|ملغي|تم (نقل|تغيير|استبدال)")
ADDS = re.compile(r"\badd\b.*\b(bag|cart|basket)\b|أضف.*(سله|سلة|عربه|عربة)|(اضافه|إضافة).*(سله|سلة)", re.I)
BAG = re.compile(r"\b(bag|cart|basket|checkout)\b|السله|السلة|عربه التسوق|عربة التسوق|الدفع", re.I)
ADDS = re.compile(r"\badd\b.*\b(?:cart|bag|basket|order)\b|^add$|اضف|اضافه الي")
SENDS = re.compile(r"\b(add|buy|send|search|subscribe|order|book|post|create|invite|sign|log|register|apply)\b|أضف|اضافة|إضافة|اشتر|إرسال|ارسال|أرسل|اشترك|بحث|احجز|إنشاء|دعوة|دخول", re.I)


class AgentRun(Journeys, Trials, Habits, Cases, Returns, laws.Laws, RunContext):
    outcome, place_of = Outcome, Place

    def __init__(self, *args, agent, accounts=(), goal: str = "", lang: str = "en", model=None, mode: str | None = None, **kw):
        super().__init__(*args, **kw)
        self.agent, self.accounts, self.goal, self.lang = agent, list(accounts), goal, lang
        self.live.guided = True
        self.alone = False  # while a test or a visit runs, whose result counts only when nobody else used the browser
        self.disturbed: list = []  # the ones that were started again because of it
        self.busy_with = ""  # "test" or "goal" while one is running: what a person can skip
        self.model, self.mode = model, mode
        self.site: dict = {}
        self.missions: list[dict] = []
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, str] = {}
        self.suspects: list[dict] = []
        self.corpus: dict[str, list[str]] = {}
        self.book: dict[str, tuple] = {}  # sentences in which the site says how it works -> (page, heading, is it a page about rules) (cases.py)
        self.cases_done: list[str] = []
        self.tongue_tried = False
        self.swung: set[tuple] = set()  # forms whose values were changed and changed back (laws.py)
        self.door = ""  # a page with one password field that a visitor was sent to
        self.returned: set[str] = set()  # pages whose form was tried together with cancelling (returns.py)
        self.looked_through: set[str] = set()  # accounts whose own turn is over; what comes then is what others left
        self.shelf: dict[tuple, dict] = {}  # (account, kind of page) -> what can be done there
        self.role = ""
        self.pages: list[Place] = []
        self.more: list[Place] = []
        self.tests: list[dict] = []
        self.queued: set[str] = set()
        self.per_template: dict[str, int] = {}
        self.reviewed: dict[str, str] = {}
        self.done: set[str] = set()
        self.ran: dict[str, dict] = {}  # the test behind each signature in `done`
        self.results: list[str] = []
        self.changes: dict[str, list[dict]] = {}
        self.visited: dict[str, dict[str, dict]] = {}
        self.linked: dict[str, set[str]] = {}
        self.house: list[dict] = []  # rules that the site writes about itself (see house.py)
        self.house_read: set[str] = set()
        self.house_new = False
        self.begun: dict[str, tuple[list, str, str]] = {}  # role -> what was chosen in the steps so far, what they said, and the next step
        self.public_lines: dict[str, list[str]] = {}
        self.stood: set[str] = set()  # pages that were watched without touching them
        self.list_pages: dict[str, dict[str, str]] = {}  # role -> path of a page with a list -> its address
        self.spoken: dict[tuple[str, str], tuple[str, set[str]]] = {}  # (role, kind of page) -> one address, the languages it was read in
        self.stood_there: dict[int, set[str]] = {}  # form -> the fields it had when its values were chosen
        self.times: dict[str, tuple[str, list]] = {}  # page without its language -> (language, the times of day it names)
        self.names: dict[str, str] = {}
        self.names_shown: list[tuple[dict, str]] = []
        self.rule_tried: dict[tuple, int] = {}
        self.told_files: set[tuple[str, str]] = set()  # (what is wrong, kind of file): once, however many files of that kind there are
        self.rules_asked = self.rules_first = 0
        self.known_forms: dict[tuple, tuple] = {}  # (role, kind of page, button) -> (test, place, fields, what the page is about)
        self.row_files: dict[str, dict[str, list[tuple[str, str]]]] = {}  # role -> page -> (file, the row it stands in)
        self.list_rows: dict[tuple[str, str], list[str]] = {}  # (role, page) -> the rows of a list that is shown whole
        self.list_links: dict[tuple[str, str], list[tuple[str, str | None]]] = {}  # (role, page) -> title and address of every entry
        self.states_seen: dict[tuple, dict[str, tuple[str, str]]] = {}  # (role, how often something was sent, language) -> record -> state
        self.per: dict[tuple[str, str], tuple[str, str, str]] = {}  # (page without its language, amount) -> (month or year, the words, language)
        self.closed: set[int] = set()  # weekdays on which the site says it is closed
        self.page_lang: dict[str, str] = {}
        self.taken: set[str] = set()  # addresses with data on which something was sent
        self.started_at = ""  # address of the page the last test began on
        self.odd_searches: set[str] = set()
        self.listed: dict[tuple, set[str]] = {}  # (role, page) -> the addresses that page links to
        self.home: dict[str, str] = {}
        self.sensed: set[str] = set()
        self.failures = 0
        self.waiting: list[tuple] = []
        self.unjudged: list[dict] = []
        self.unplanned: list = []  # pages seen before the model had understood the site
        self.memory: Memory | None = None
        self.kinds: set[str] = set()  # folders whose pages are all alike (/product/...)
        self.shapes: dict[str, dict[str, set[str]]] = {}
        self.failed_before: set[str] = set()  # script errors and addresses that failed, already reported
        self.buys: dict[str, dict] = {}  # kind of page -> its "add to bag" button
        self.back_tried: set[str] = set()
        self.signed_out = False
        self.limits_tried: set[str] = set()  # promises such as "free delivery over $100", tested at that amount
        self.accepted: set[str] = set()  # forms that took ordinary data
        self.took: set[tuple[str, str, str]] = set()  # (visitor, method, kind of address) that the server carried out
        self.learned: dict[str, dict[str, dict]] = {}  # form -> what its fields want, as the site said or the model worked out
        self.asked_for: set[str] = set()  # forms about which the model was asked what they want
        self.offered: dict[str, set[str]] = {}  # page -> the tests it has offered so far
        self.codes: list = []  # discount codes the site itself advertises
        self.promised: list = []  # what the site says about free delivery
        self.rows: dict[str, tuple[str, str]] = {}  # address -> how a list describes the entry that opens there
        self.row_read: dict[str, int] = {}  # address -> how many changes had been sent when that list was read
        self.sent = 0
        self.bags: set[str] = set()  # accounts whose basket was looked at in another language
        self.addresses = 0  # invented e-mail addresses used so far
        self.list_fields: dict[str, set[str]] = {}  # path -> names of its search and filter fields
        self.files: dict[str, dict[str, tuple[str, str]]] = {}  # role -> address of a file -> (link text, page)
        self.switch: dict[str, str] = {}  # role -> the address that chose the language in use
        self.tried: dict[str, str] = {}  # test -> the visitor who had it first
        self.no_such: set[str] = set()  # kinds of entries asked for with a number that does not exist
        self.marked: dict[str, dict[str, dict]] = {}  # role -> the fields into which a tag was typed, each with its test
        self.entries: dict[str, dict[str, tuple]] = {}  # role -> address of an entry -> (the list that names it, title, columns, state columns)
        self.spread: dict[str, int] = {}  # role -> how often a change was followed to the list
        self.differing: dict[str, set[str]] = {}  # kind of entry -> the columns in which its list and its page were already found to differ
        self.shared_files: set[str] = set()  # exports already found open to an account whose pages are closed
        self.tables: dict[str, list[tuple]] = {}  # role -> files with records that its pages offer: (address, link text, page, path, text)
        self.rest: dict[str, tuple] = {}  # role -> what its share of the time did not reach: (pages, queued, per_template, more)
        self.cut_by = "max_seconds"
        self.handed: list[dict] = []  # tests that the time of one visitor did not reach: the next one runs them on the same page
        self.says: dict[str, str] = {}  # language -> the address that chooses it
        self.once_only: set[str] = set()  # kinds of pages whose form was gone after it had been sent once
        self.typed_over: set[str] = set()  # roles whose earlier changes were made again for a proof: that can replace a typed tag
        self.priced: dict[tuple[str, str], set[str]] = {}  # amount with currency -> the kinds of pages that show it
        self.hides: dict[str, dict[str, tuple[str, str]]] = {}  # role -> what its settings say is hidden from others: (option, value)
        self.without: dict[str, str] = {}  # form -> what came after it when no extra was ticked
        self.gated: list[Place] = []  # what a visitor could begin but not go on with, because the site asked to sign in
        self.steps_seen: set[tuple] = set()  # (role, controls) of the pages that a sent form led to
        self.quiet = False  # while a problem is being repeated: no model, no new discoveries
        self.seek: set[str] = set()  # names of the fields and buttons that the problem being repeated is about
        self.spot: dict | None = None  # where one of them was seen: which picture, and where on it
        self.pool = Thinker()
        self.thinks = True
        self.usage |= {"ai_models": {}, "model_seconds": 0.0, "tests_run": 0, "suspects": 0, "suspects_rejected": 0, "claims_without_quote": 0, "ai_calls_saved": 0, "tests_unclear": 0, "forms_learned": 0,
                       "goals_tried": 0, "goals_reached": 0, "goals_refused": 0, "goal_steps": 0, "goal_questions": 0,
                       "cases_written": 0, "cases_refused": 0, "cases_mended": 0, "rules_asked": 0}

    # ---------- set-up ----------
    def prepare(self) -> None:
        self.model = self.model or make_model(self.agent, self.settings.ai, self.meter, self.ai_client, self.mode)
        if self.model is None:
            raise ModelError("no_model")
        if problem := self.model.problem():
            raise ModelError(problem)
        self.thinks = self.model.provider != "none"
        if not self.thinks:  # chosen by a person: nothing is asked, and nobody can give it a goal
            self.live.guided = False
        self.memory = Memory(self.db, self.org_id, self.target.origin, self.model.name, self.lang, self.goal)
        self.head_start = self.memory.head_start()

    def recall(self, kind: str, *key, text: str | None = None):
        if (value := self.memory.recall(kind, *key, text=text)) is not None:
            self.usage["ai_calls_saved"] += 1
        return value

    def worker_config(self) -> dict:
        return {"agent": True, **super().worker_config()}

    def snapshot(self) -> dict:
        nodes = [{k: v for k, v in n.items()} for n in self.nodes.values()]
        return {"model": {"provider": self.model.provider, "name": self.model.name} if self.model else None, "site": self.site,
                "missions": [{k: v for k, v in m.items() if k != "tried"} for m in self.missions], "map": {"nodes": nodes, "edges": [{"from": a, "to": b, "label": t} for (a, b), t in self.edges.items()]},
                "suspects": [{k: s[k] for k in ("id", "title", "expected", "observed", "status", "severity", "reason", "why")} for s in self.suspects]}

    def save_usage(self) -> None:
        super().save_usage()
        self.db.update_run(self.run_id, agent=self.snapshot())

    # ---------- thinking ----------
    # The browser never waits for the model unless there is nothing else to do: questions are asked in the background,
    # one at a time, and `settle` applies the answers between two browser actions.
    def later(self, about: str, text: str, schema: dict, then, image: bytes | None = None, max_tokens: int = 450, system: str = brain.SYSTEM) -> None:
        if self.agent.vision == "off":
            image = None
        system += "\n" + brain.LANGUAGE[self.lang]
        if self.lang != "en":  # a small model forgets this unless it is the last thing it reads
            text += "\n" + brain.LANGUAGE[self.lang]

        def ask():
            # Told from here and not from `settle`: the next question may start before this answer is applied.
            if self.thinks:
                self.live.publish("thinking", about=about, model=self.model.name, phase="start")
            began, ok = time.monotonic(), False
            try:
                reply = self.model.ask(system, text, schema, image, max_tokens)
                ok = True
                return reply
            finally:
                if self.thinks:
                    self.live.publish("thinking", about=about, model=self.model.name, phase="done", ok=ok, seconds=round(time.monotonic() - began, 1))
        self.waiting.append((self.pool.submit(about, ask), about, then))

    def settle(self, wait: bool = False) -> None:
        """Apply the answers that have arrived. `wait`: stay until at least one has."""
        while self.waiting:
            this = next((w for w in self.waiting if w[0].done()), None)  # not always in the order in which they were asked
            job, about, then = this or self.waiting[0]
            try:
                if this is None:
                    if wait:
                        time.sleep(0.1)
                    raise NotYet()
                reply = job.result(timeout=0)
            except NotYet:
                if not wait:
                    return
                self.checkpoint()
                if self.meter.remaining_seconds <= 0:
                    raise TimeUp() from None
                continue
            except BudgetSpent:
                raise
            except ModelError as exc:
                self.waiting.remove(this)
                self.failures += 1
                self.event("warning", "The AI model did not give a usable answer.", about=about, reason=str(exc))
                if self.failures >= 3 or str(exc) in ("not_running", "model_http_404"):
                    raise
                then(None)
                wait = False
                continue
            self.waiting.remove(this)
            self.failures = 0
            self.usage["ai_calls"] += self.thinks
            if reply.by:
                mine = self.usage["ai_models"].setdefault(reply.by, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0})
                for k, v in (("calls", 1), ("tokens_in", reply.input_tokens), ("tokens_out", reply.output_tokens), ("cost_usd", reply.cost_usd)):
                    mine[k] = round(mine[k] + v, 6)
            self.usage["ai_input_tokens"] += reply.input_tokens
            self.usage["ai_output_tokens"] += reply.output_tokens
            self.usage["model_seconds"] = round(self.usage["model_seconds"] + reply.seconds, 1)
            then(reply.data)
            wait = False

    def think(self, about: str, text: str, schema: dict, image: bytes | None = None, max_tokens: int = 450) -> dict | None:
        """Ask and wait. None when this one answer was unusable."""
        got: list = []
        self.later(about, text, schema, got.append, image, max_tokens)
        while not got:
            self.settle(wait=True)
        return got[0]

    def thinking_about(self, about: str) -> int:
        return sum(w[1] == about for w in self.waiting)

    # ---------- a person's wishes ----------
    def checkpoint(self) -> None:
        super().checkpoint()
        if self.live.skip and self.live.skip == self.busy_with:
            self.live.skip, self.busy_with = "", ""
            raise Skipped()

    def after_person(self) -> None:
        super().after_person()  # a goal reads the page again and decides anew (journey.py)
        if self.alone:
            self.alone = False
            raise Disturbed()

    def listen(self) -> None:
        """Between two tests: goals that a person typed while the scan runs come first."""
        if self.live.skip:  # what it was about has ended, or is a goal that waits for the model
            if self.live.skip == "goal" and self.journey:
                self.finish("skipped", "Skipped by a person.")
            self.live.skip = ""
        while self.live.goals:
            m = {"id": f"m{len(self.missions) + 1}", "title": self.live.goals.popleft(), "why": "", "status": "pending", "result": "", "page": None, "ran": 0, "by": "person"}
            self.missions.append(m)
            self.tell_mission(m)

    # ---------- acting ----------
    def do(self, op: str, el: dict | None = None, value: str | None = None, label: str = "", secret: bool = False) -> dict:
        """The only way to touch the page. Every action passes the policy, whoever asked for it."""
        self.checkpoint()
        if self.meter.remaining_seconds <= 0:
            raise TimeUp()
        if el is not None and (why := off_limits(el, self.target)) and not (op == "file" and why == "file" and self.lab and not el.get("href")):
            self.skip(el, why)
            return {"ok": False, "error": why, "requests": [], "dialogs": [], "status": None}
        if op == "goto" and not same_origin(value or "", self.target):
            return {"ok": False, "error": "leaves the site", "requests": [], "dialogs": [], "status": None}
        self.live.publish("action", step=self.meter.steps + 1, phase="start", kind=op, label=label or (el or {}).get("name") or value or "",
                          value=None if secret or op == "goto" else value, checking=self.quiet)
        about = el is not None and fold(el["name"]) in self.seek
        if about and op == "click":  # after the click it may be gone
            self.mark({"selector": el["selector"]})
        res = self.call({"cmd": "act", "op": op, "selector": el["selector"] if el else None, "value": value, "secret": secret})
        if about and op != "click":  # with what was entered
            self.mark({"selector": el["selector"]})
        self.took |= {(self.role, r["method"], self.template(r["url"])) for r in res.get("requests", []) if r["method"] not in ("GET", "HEAD") and 200 <= (r["status"] or 0) < 400}
        return {"requests": [], "dialogs": [], "status": None, **res}

    def mark(self, *targets: dict) -> bool:
        """Remember where the first of these is, on a picture taken now. The last one marked counts."""
        spots = self.call({"cmd": "locate", "targets": list(targets), "shot": None, "best": True}).get("spots") or []
        spot = next((s for s in spots if s), None)
        if spot:
            self.spot = tidy(spot)
        return bool(spot)

    def show_place(self, s: dict) -> None:
        """The problem is on the screen again: where? The words that are wrong come first, then the control that was used."""
        p = s["params"]
        near = str(p.get("label") or p.get("field") or "")[:80]
        words = [s["quote"], *[p.get(k) for k in ("message", "text", "wrong", "after", "shown", "label", "control")]]
        self.mark(*[{"text": str(w)[:200], "near": near} for w in dict.fromkeys(words) if w])
        if self.spot:
            s["spot"] = self.spot

    def skip(self, el: dict, why: str) -> None:
        entry = {"url": (el.get("href") or el["name"])[:200], "reason": f"{why}: {el['name'][:60]}"}
        if entry not in self.state.skipped and len(self.state.skipped) < 50:
            self.state.skipped.append(entry)

    def look(self, image: bool = False) -> dict:
        res = self.call({"cmd": "agent_observe", "image": image})
        if not res.get("ok"):
            raise PageUnreadable(res.get("error") or "the page could not be read")
        obs = res["observation"]
        if image and res.get("image"):
            obs["_image"] = base64.b64decode(res["image"])
        self.learn_fields(obs)
        self.usage["pages_observed"] += 1
        blocked = obs["signals"].get("blocked_requests", [])
        self.usage["blocked_requests"] += len(blocked)
        self.skip_unsent(blocked)
        return obs

    def go(self, place: Place, image: bool = False) -> tuple[dict, dict]:
        act = self.do("goto", value=place.url, label=place.url)
        obs = None
        for c in place.clicks:
            obs = self.look()
            el = find(c, obs)
            if el is None:
                break
            act = self.do("click", el)
        return self.look(image), act

    def put(self, f: dict, value: str, secret: bool = False) -> dict:
        op = "select" if f["role"] == "select" else "check" if f["role"] in ("checkbox", "radio", "switch") else "type"
        return self.do(op, f, value, label=f["name"], secret=secret or f["type"] == "password")

    # ---------- the scan ----------
    def drive(self) -> str:
        try:
            if self.writes_cases:
                self.read_first()
            self.explore(None, share=0.45 if self.accounts else 1.0, again="" in self.rest)
            self.check_open_data()
            for i, a in enumerate(self.accounts):
                self.explore(a, share=1 / (len(self.accounts) - i + (1 if len(self.accounts) > 1 else 0)), again=a.role in self.rest)
            if self.accounts:
                self.go_on()
                if self.lab:
                    self.check_access()
                    self.check_hidden()
                for _ in range(2):  # each round leaves something for signing out
                    self.go_on()
                if self.lab:
                    for a in self.accounts:
                        self.check_sign_out(a)
            if self.writes_cases and self.agent.cases > 1 and not self.model.local:
                self.by_cases(1)
            self.usage["tests_left"], self.usage["pages_left"] = len(self.handed), sum(len(r[0]) for r in self.rest.values())
            reason = self.meter.exhausted_reason() or (self.cut_by if self.handed or self.usage["pages_left"] else "tested_what_was_planned")
        except TimeUp:
            reason = self.meter.exhausted_reason() or "max_seconds"
        except BudgetSpent:
            reason = "ai_budget"
        except ModelError as exc:
            self.event("error", "The scan stopped: the AI model is not available.", reason=str(exc))
            raise
        finally:
            self.pool.shutdown()
            if hasattr(self.model, "stop"):
                self.model.stop()
            for x in self.suspects:
                if x["status"] == "checking":
                    x.update(status="suspected", reason="The scan ended before this was checked.", why="not_checked")
                    self._tell(x)
            for m in self.missions:
                if self.journey and self.journey.mission is m:
                    self.finish("blocked", "The scan ended before the goal was reached.")
                elif m["status"] in ("pending", "running"):  # still open: nothing wrong was proved
                    m["status"], m["result"] = ("passed", m["result"]) if m["ran"] else ("skipped", "not reached")
                    self.tell_mission(m)
        return reason

    def go_on(self) -> None:
        """What one visitor did not use, another can: go back to whoever had something left, then to goals nobody has reached."""
        left = [a for a in [None, *self.accounts] if self.left_by(a.role if a else "")]
        for i, a in enumerate(left):
            self.explore(a, share=0.6 / (len(left) - i), again=True)
        for role in self.goal_seekers():
            if self.goals_for(role):
                self.explore(next((a for a in self.accounts if a.role == role), None), share=0.6, again=True)

    def goal_seekers(self) -> list[str]:
        """Who can go on with goals that nobody has reached: first whoever is in the middle of one."""
        now = [self.journey.role] if self.journey else []
        return [r for r in dict.fromkeys([*now, *(a.role for a in self.accounts), ""]) if r in self.rest] if self.accounts else []

    def goals_for(self, role: str) -> bool:
        now, self.role = self.role, role
        try:
            return self.goal_left()
        finally:
            self.role = now

    def left_by(self, role: str) -> bool:
        return bool(self.rest.get(role, ([],))[0]) or any(t["role"] == role for t in self.handed)

    def explore(self, account: Account | None, share: float, again: bool = False, read: bool = False) -> None:
        """Look around and test as one kind of visitor, for a share of the remaining time and steps. `read`: only open pages; the tests wait."""
        self.role = account.role if account else ""
        time_end = self.meter.elapsed + self.meter.remaining_seconds * share * 0.9  # the rest is for answers still to come
        step_end = self.meter.steps + (self.meter.limits.max_steps - self.meter.steps) * share
        if again:
            self.pages, self.queued, self.per_template, self.more = self.rest.pop(self.role, ([], set(), {}, []))
            self.tests = [t for t in self.handed if t["role"] == self.role]
            self.handed = [t for t in self.handed if t["role"] != self.role]
            self.call({"cmd": "use_session", "name": self.role})
        else:
            self.pages, self.tests, self.queued, self.per_template, self.more = [], [], set(), {}, []
            self.visited[self.role], self.linked[self.role], self.changes[self.role] = {}, set(), []
        if again:
            pass
        elif account:
            self.call({"cmd": "new_session", "name": self.role})
            landed = self.sign_in(account)
            if landed is None:
                self.event("warning", "Signing in did not work, so this account was not tested.", role=account.role)
                self.live.publish("note", text=f"sign_in_failed:{account.role}")
                return
            self.home[self.role] = landed
            self.queue(Place(landed, came=f"signing in as {account.role}"))
            for place in self.gated[:8]:
                self.queue(Place(place.url, place.clicks, came="a page that asked a visitor to sign in"))
        else:
            self.home[""] = self.target.url
            self.queue(Place(self.target.url))
        since_page = 0
        self.unplanned.clear()  # what the last visitor's pages still wanted to ask
        while True:
            self.settle()
            self.listen()
            if self.house_new and self.lab and not read:
                self.by_the_rules()
            self.tell_names()
            open_ = self.meter.elapsed < time_end and self.meter.steps < step_end
            if not open_:  # no time left to act on a plan: do not ask for one
                self.unplanned.clear()
                self.waiting = [w for w in self.waiting if w[1] not in ("page", "next") or not w[0].cancel()]
            elif self.missions and not read and (len(self.visited[self.role]) >= 2 or not (self.pages or self.tests)):
                self.guarded(lambda _: self.pursue(), Place(self.home.get(self.role) or self.target.url))
            while self.unplanned and self.missions and self.thinking_about("page") < (2 if not self.model.local else 0 if self.goal_left() and open_ else 2):
                self.unplanned.pop(0)()
            if open_ and self.pages and (read or self.pages[0].next_step or not self.tests or since_page >= 3 or self.tests[0]["rank"] > 60 or len(self.visited[self.role]) < 2):
                self.guarded(self.visit, self.pages.pop(0))
                since_page = 0
            elif read and not self.waiting:
                break
            elif open_ and self.tests and not read:
                self.guarded(self.run_test, self.tests.pop(0))
                since_page += 1
                if self.usage["tests_run"] % 8 == 0 and not self.thinking_about("next"):
                    self.reorder()
            elif open_ and not read and (t := self.at_the_limit()):
                self.guarded(self.run_test, t)
            elif self.unjudged and self.may_judge():
                self.judge_results()
            elif open_ and self.pages:
                self.guarded(self.visit, self.pages.pop(0))
            elif self.waiting and (open_ or self.thinking_about("step") < len(self.waiting)):  # (a goal goes on beside the next visitor)
                self.settle(wait=True)
            elif open_ and self.more:
                self.guarded(self.visit, self.more.pop(0))
            elif not (self.unplanned and self.missions) and not (open_ and self.goal_left()):
                break  # (a remembered plan can have brought new tests: then the loop goes on)
            if len(self.unjudged) >= 5 and self.may_judge():
                self.judge_results()
            self.save_usage()
            if self.meter.remaining_seconds <= 0:
                raise TimeUp()
        self.handed += [{**t, "role": self.role} for t in self.tests]
        self.rest[self.role] = (self.pages, self.queued, self.per_template, self.more)
        if read:
            return
        if self.meter.steps >= step_end:
            self.cut_by = "max_steps"
        self.check_files()
        self.check_entries()
        self.check_bag()
        if self.role not in self.looked_through:
            self.looked_through.add(self.role)
            self.check_stored()
            self.guarded(lambda _: self.read_in_both(), Place(self.home.get(self.role) or self.target.url))

    def guarded(self, what, of: Place | dict) -> None:
        """One page that freezes or uses up the browser costs that page and not the whole scan. It is told in the report."""
        self.alone = isinstance(of, dict) or what == self.visit
        try:
            what(of)
        except Disturbed:
            self.quiet, self.seek = False, set()
            self.suspects = [x for x in self.suspects if x["status"] != "checking" or x["reason"]]  # raised again when the test runs again
            self.call({"cmd": "use_session", "name": self.role})
            test, again = isinstance(of, dict), of not in self.disturbed
            if test:
                if not again:
                    self.count(of, "left_out", "person")
                self.live.publish("action", step=self.meter.steps + 1, phase="done", test=True, kind=of["type"], label=of["label"], ok=True, undecided=True,
                                  observed="A person used the browser. " + ("The test starts again." if again else "The test is left out."), mission=of["mission"])
            if again:
                self.disturbed.append(of)
                (self.tests if test else self.pages).insert(0, of)
            else:
                self.state.skipped.append({"url": of["place"].url if test else of.url, "reason": "a person used the browser here twice"})
        except Skipped:
            self.quiet, self.seek = False, set()
            if self.journey and not isinstance(of, dict):
                self.finish("skipped", "Skipped by a person.")
            elif isinstance(of, dict):
                self.count(of, "left_out", "person")
                self.live.publish("action", step=self.meter.steps + 1, phase="done", test=True, kind=of["type"], label=of["label"], ok=True, undecided=True,
                                  observed="Skipped by a person.", mission=of["mission"])
            for x in self.suspects:
                if x["status"] == "checking" and x["reason"] == "":
                    x.update(status="suspected", reason="Skipped by a person before it was checked.", why="not_checked")
                    self._tell(x)
            self.call({"cmd": "use_session", "name": self.role})
        except (WorkerError, PageUnreadable) as exc:
            if self.revoked_reason is not None or self.db.cancel_requested(self.run_id) or self.usage["browser_restarts"] >= MAX_RESTARTS \
                    or self.meter.remaining_seconds < 30 or (isinstance(exc, WorkerTimeout) and self.meter.remaining_seconds <= 1):
                raise
            url = of.url if isinstance(of, Place) else of["place"].url
            self.event("warning", "The browser stopped answering and was started again.", url=url, error=str(exc)[:300])
            self.state.skipped.append({"url": url, "reason": "the browser stopped answering here and was started again"})
            self.usage["browser_restarts"] += 1
            if isinstance(of, dict):
                self.count(of, "stopped", "browser")
            else:
                self.ledger.put("pages", urlsplit(url).path, "stopped", "browser", url=url, role=self.role)
            self.quiet = False
            if self.journey:
                self.finish("blocked", "The browser stopped answering.")
            self.worker.kill()
            self.start_worker()
            for a in self.accounts:
                if a.role in self.home:
                    self.call({"cmd": "new_session", "name": a.role})
                    if self.sign_in(a) is None and a.role == self.role:
                        raise WorkerError("signing in again did not work after the browser was started again") from exc
            self.call({"cmd": "use_session", "name": self.role})
            if isinstance(of, Place) and not any(self.visited.values()):  # without a first page there is no scan
                self.pages.insert(0, of)
        except (TypeError, AttributeError, LookupError) as exc:  # a mistake of ours costs this test and not the whole scan, and the report says so
            self.usage["own_errors"] = self.usage.get("own_errors", 0) + 1
            self.event("error", "A check failed by a mistake of its own.", label=of["label"] if isinstance(of, dict) else of.url, error=f"{type(exc).__name__}: {exc}"[:300], trace=traceback.format_exc()[-2000:])
            if self.usage["own_errors"] > 5 or not any(self.visited.values()):
                raise
            self.quiet, self.seek = False, set()
            if self.journey:
                self.finish("blocked", "The check failed by a mistake of its own.")
            if isinstance(of, dict):
                self.count(of, "unclear", "broke")
                self.live.publish("action", step=self.meter.steps + 1, phase="done", test=True, kind=of["type"], label=of["label"], ok=False, observed="The check itself failed. This says nothing about the site.", mission=of["mission"])
            else:
                self.ledger.put("pages", urlsplit(of.url).path, "unclear", "broke", url=of.url, role=self.role)
            for x in self.suspects:
                if x["status"] == "checking" and x["reason"] == "":
                    x.update(status="suspected", reason="The check failed before it was repeated.", why="not_checked")
                    self._tell(x)
            self.call({"cmd": "use_session", "name": self.role})
        finally:
            self.alone = False

    def take_over(self, obs: dict, place: Place) -> None:
        clicks = [c["name"] for c in place.clicks]
        for t in list(self.handed):
            if t["where"] == self.template(place.url) and [c["name"] for c in t["place"].clicks] == clicks and find(t["el"], obs) \
                    and not any(f["type"] == "password" for f in fields_of(obs, t.get("group"))):
                self.handed.remove(t)
                self.tests.append({**t, "place": place})
        self.tests.sort(key=lambda t: t["rank"])

    def plain(self, url: str) -> str:
        """A list with other filters in its address is still the same page."""
        p = urlsplit(url)
        names = self.list_fields.get(p.path)
        return p._replace(query="&".join(x for x in p.query.split("&") if x.split("=")[0] not in names)).geturl() if names and p.query else url

    def template(self, url: str) -> str:
        return template(self.plain(url), self.kinds)

    def page_key(self, obs: dict) -> str:
        return page_key({**obs, "url": self.plain(obs["url"])}, self.kinds)

    def learn_fields(self, obs: dict) -> None:
        for g in {e["group"] for e in obs["elements"] if e["role"] == "select" or SEARCH.search(words(e))} - {None}:
            fields = fields_of(obs, g)
            if len(fields) <= 8 and not any(f["type"] in ("password", "email", "tel") or f["tag"] == "textarea" for f in fields):
                self.list_fields.setdefault(urlsplit(obs["url"]).path, set()).update(f["field_name"] for f in fields if f["field_name"])

    def compare_shape(self, obs: dict) -> None:
        """Two pages of one folder with the same controls: the folder holds one kind of page, and a few of them are enough."""
        up, mine = parent(obs["url"]), shape(obs)
        if not up or up in self.kinds or len(mine) < 2:
            return
        seen = self.shapes.setdefault(up, {})
        path = urlsplit(obs["url"]).path
        if any(p != path and len(mine & s) >= 0.7 * len(mine | s) for p, s in seen.items()):
            self.kinds.add(up)
            t = self.template(obs["url"])
            self.per_template[t] = len({p for p in seen} | {path})
            waiting, self.pages = self.pages, []
            for p in waiting:
                if self.template(p.url) != t or p.clicks or p.missing:
                    self.pages.append(p)
                elif self.per_template[t] < MAX_PER_TEMPLATE:
                    self.per_template[t] += 1
                    self.pages.append(p)
                elif len(self.more) < MAX_LEFTOVERS:
                    self.more.append(p)
        seen[path] = mine

    def queue(self, place: Place) -> None:
        t = self.template(place.url) + "".join(">" + fold(re.sub(r"\d+", "#", c["name"])) for c in place.clicks) + ("|done" if place.done else "")
        if place.key() in self.queued or len(place.clicks) > 3:
            return
        if self.per_template.get(t, 0) >= MAX_PER_TEMPLATE:
            if not place.clicks and not urlsplit(self.plain(place.url)).query and len(self.more) < MAX_LEFTOVERS:
                self.queued.add(place.key())
                self.more.append(place)
            return
        self.queued.add(place.key())
        self.per_template[t] = self.per_template.get(t, 0) + 1
        # A second page of a kind already seen waits until every kind has been seen once.
        if self.per_template[t] == 1:
            i = next((i for i, p in enumerate(self.pages) if self.per_template.get(self.template(p.url), 0) > 1), len(self.pages))
            self.pages.insert(i, place)
        else:
            self.pages.append(place)

    def visit(self, place: Place) -> None:
        idx = self.meter.steps + 1
        began = time.time()
        vision = self.agent.vision != "off"
        obs, act = self.go(place, image=vision)
        self.compare_shape(obs)
        key = self.page_key(obs)
        first = f"{self.role}|{key}" not in self.sensed
        # A second page of a known kind is measured again only when something in it failed that had not failed before.
        sig = obs["signals"]
        failed = {*sig.get("page_errors", []), *(r["url"] for r in sig.get("bad_responses", []))}
        if urlsplit(obs["url"]).path != urlsplit(place.url).path and (act.get("status") or 200) < 400 and re.search(r"lang|locale|(^|/)(ar|en)(/|$)", place.url):
            self.switch[self.role] = place.url
        if place.missing:  # only a server that falls over is a fault here
            first, failed = (sig.get("main_status") or 0) >= 500, set()
        new = self.sense(obs, idx) if first or failed - self.failed_before else 0
        self.failed_before |= failed
        if place.missing:
            if sig.get("main_status") and sig["main_status"] < 500:
                new = 0
            self.log_step(idx, "visit", place.url, place.came, obs, act, new, began, clicks=len(place.clicks))
            return
        self.ask_for_nothing(place)
        self.map_page(obs, place)
        self.remember(obs)
        self.log_step(idx, "visit", place.url, place.came, obs, act, new, began, clicks=len(place.clicks))
        for s in self.numbers(obs):
            self.raise_suspect(s, {"type": "visit", "place": place, "label": f"open {self.template(place.url)}"}, idx)
        if (act.get("status") or 200) >= 400:
            return
        self.asks_to_sign_in(place, obs)
        self.follow(obs)
        self.ask_for_rules(obs)
        self.plan_page(obs, place, key, idx)

    def asks_to_sign_in(self, place: Place, obs: dict) -> None:
        if not self.role and self.accounts and urlsplit(obs["url"]).path != urlsplit(place.url).path and any(e["type"] == "password" for e in obs["elements"]) \
                and self.template(place.url).split("?")[0] not in {self.template(g.url).split("?")[0] for g in self.gated}:
            self.gated.append(place)

    def ask_for_nothing(self, place: Place) -> None:
        """Once per kind of entry: the address of one that does not exist, as an old bookmark or a typing mistake would give."""
        path = urlsplit(place.url).path
        kind = self.template(place.url)
        if m := re.fullmatch(r"(.*/)\d{1,9}(/?)", path):
            if kind not in self.no_such:
                self.no_such.add(kind)
                self.pages.append(Place(f"{self.target.origin}{m.group(1)}987654321{m.group(2)}", came="the address of an entry that does not exist", missing=True))

    def plan_page(self, obs: dict, place: Place, key: str, idx: int) -> None:
        """Ask the model what is worth testing here. Pages of a kind it has already planned are not planned twice."""
        text = fold(obs["text"])[:1500]
        place.tongue = (obs.get("lang") or "")[:2]
        if not self.missions:
            roles = [a.role for a in self.accounts]

            def use(plan: dict | None) -> None:
                if not plan:  # tests go on without missions; the next page asks again
                    self.understanding = False
                    return
                self.site = {"type": plan["type"], "purpose": plan["purpose"]}
                self.missions = [{"id": f"m{i}", "title": m["title"], "why": m["why"], "status": "pending", "result": "", "page": None, "ran": 0}
                                 for i, m in enumerate(plan["missions"], 1)] or [{"id": "m1", "title": self.site["purpose"], "why": "", "status": "pending",
                                                                                  "result": "", "page": None, "ran": 0}]
                self.memory.keep("site", plan, key, roles, text=obs["text"])
                self.live.publish("plan", site=self.site, missions=[{k: v for k, v in m.items() if k != "tried"} for m in self.missions])
            if known := self.recall("site", key, roles, text=obs["text"]):
                use(known)
            elif not self.understanding:
                self.understanding = True
                self.later("understand", brain.understand(obs, self.goal, roles), brain.UNDERSTAND, use, obs.get("_image"))
        if not self.role and not self.door and sum(e["type"] == "password" for e in obs["elements"]) == 1 and any(LOGIN_LINK.match(e["name"].strip()) for e in obs["elements"] if e["role"] == "button"):
            self.door = obs["url"]
        opts = options(obs, self.target, self.lab)
        if not self.lab:  # its forms are found and named, and not sent
            for o in options(obs, self.target, True):
                if o["type"] == "form":
                    self.ledger.put("forms", f"{self.template(obs['url'])}|{o['el']['name']}", "blocked", "read_only", o["el"]["name"], obs["url"], self.role)
        if buy := next((o["el"] for o in opts if o["type"] == "form" and ADDS.search(o["el"]["name"])), None):
            self.buys.setdefault(self.template(place.url), buy)
        for o in opts if self.lab else []:
            if o["type"] == "form":
                about = house.stems(" ".join([*obs.get("headings", [])[:1], obs["title"]]))
                if self.known_forms.setdefault((self.role, self.template(place.url), fold(o["el"]["name"])), (o, place, fields_of(obs, o["group"]), about))[0] is o:
                    self.house_new = True
        for g in dict.fromkeys(e["group"] for e in obs["elements"] if e["group"] is not None and e["role"] in ("field", "select")) if not any(o["type"] in ("search", "filter", "range", "sort", "days") for o in opts) else []:
            if len(fields := calculator(obs, g)) >= 2:
                self.add_test({"id": "", "type": "calc", "el": fields[0], "fields": fields, "group": g, "label": f"change each field of the calculator ({', '.join(f['name'] for f in fields[:5])}) in turn"}, place, 44, by="coverage")
        self.plan_habits(obs, place)
        self.plan_laws(obs, place)
        if oracles.finished(obs):  # what may be done to an entry depends on its state
            opts = [{**o, "label": o["label"] + " on something already completed", "done": True} if o["type"] == "click" and any(
                oracles.CANCEL.match(fold(x)) for x in (o["el"]["name"], *[c["name"] for c in place.clicks])) else o for o in opts]
        # A filled cart offers other tests than the empty one had.
        name = lambda o: fold(re.sub(r"\d+", "#", f"{o['type']}|{o.get('done', '')}|{o['el']['name'] if o['type'] == 'click' else o['label']}"))  # noqa: E731
        before = self.offered.get(f"{self.role}|{key}")
        others = set().union(*[v for k, v in self.offered.items() if k.endswith(f"|{key}")])
        self.offered[f"{self.role}|{key}"] = (before or set()) | {name(o) for o in opts}
        known = self.reviewed.get(key)
        if before is not None:
            opts = [o for o in opts if name(o) not in before]
        if known is not None and (not opts if before is not None else _alike(known, text) and not (self.role and place.url in {g.url for g in self.gated})):
            # The same page for another visitor: only what nobody was offered before, such as a vote for people who signed in.
            opts = [o for o in opts if name(o) not in others or o["type"] == "bad" and self.template(place.url) in self.once_only] if self.role and before is None else []
            if self.role and before is None:
                self.take_over(obs, place)
            if not opts:
                return
        self.reviewed[key] = text
        notes = oracles.count_facts(obs)
        # Everything the page offers is queued at once. The model's choices jump that queue when they arrive.
        base = {"tile": 43, "search": 40, "filter": 40, "pages": 42, "sort": 44, "column": 46, "range": 46, "days": 45, "form": 41, "bad": 50, "click": 55, "untick": 45, "marks": 45, "example": 43, "insert": 48}
        for o in opts:
            ends = 30 if oracles.CANCEL.match(fold(o["el"]["name"])) else 0  # what ends an entry comes after everything else that can be tried on it
            self.add_test(o, place, base[o["type"]] + ends - self.head_start.get(o["type"], 0) + (15 if o["el"]["nav"] else 0) + self.seen_by_others(o, place), by="coverage")
        if self.lab:
            for o in [o for o in opts if o["type"] == "search" or (o["type"] == "form" and any(
                    f["role"] == "field" and f["type"] in ("text", "textarea", "") for f in fields_of(obs, o["group"])))][:2]:
                self.add_test({**o, "type": "markup", "label": o["label"] + " using text that looks like code"}, place, 52, by="coverage")
            for o in [o for o in opts if o["type"] == "form" and any(lettered(f) for f in fields_of(obs, o["group"]))][:2]:
                self.add_test({**o, "type": "letters", "label": o["label"].replace("with good data", "with Arabic and accented letters")}, place, 48, by="coverage")
            for o in [o for o in opts if o["type"] == "form"]:
                fields = fields_of(obs, o["group"])
                more = lambda type_, label, rank, o=o: self.add_test({**o, "type": type_, "label": label}, place, rank, by="coverage")  # noqa: E731
                if outcomes.span(fields) and (outcomes.discount_from(obs) or outcomes.busy_spans(obs, date.today())):
                    more("stay", f"ask \"{o['el']['name']}\" for dates at the limits that this page names", 42)
                if any(CARD_NUMBER.search(words(f) + " " + f["autocomplete"]) for f in fields if f["role"] == "field"):
                    more("decline", f"pay with a test card that is always declined (\"{o['el']['name']}\")", 39)
        if self.role not in self.back_tried and (e := next((e for e in obs["elements"] if e["role"] == "link" and e["nav"] and e["in_view"] and (e["href"] or "").startswith("http")
                                               and urlsplit(e["href"]).path != urlsplit(obs["url"]).path and not off_limits(e, self.target)), None)) and self.role in (*self.home, ""):
            self.back_tried.add(self.role)
            self.add_test({"id": "", "type": "back", "el": e, "label": f"open \"{e['name'][:60]}\" and go back"}, place, 47, by="coverage")
        if place.next_step:
            for t in self.tests:
                if t["place"] is place and t["type"] in ("form", "untick", "marks", "decline", "click"):
                    t["rank"] -= 38 if t["type"] in ("decline", "untick", "marks") else 34 if t["type"] == "form" else 0
        self.tests.sort(key=lambda t: t["rank"])
        image = obs.get("_image") if self.agent.vision == "always" else None
        built = [self.role, key, [o["label"] for o in opts], [brain.control(i, {**e, "value": ""}) for i, e in brain.shown_controls(obs)]]

        def use_page(plan: dict | None) -> None:
            if plan:
                self.memory.keep("page", plan, *built, text=obs["text"])
            self.use_plan(plan, obs, place, opts, idx)

        def ask() -> None:
            if plan := self.recall("page", *built, text=obs["text"]):
                self.use_plan(plan, obs, place, opts, idx)
            else:
                self.later("page", brain.page_plan(obs, self.site, self.missions, opts, place.came, self.role, notes), brain.PAGE, use_page, image, 420)
        self.unplanned.append(ask)

    def use_plan(self, plan: dict | None, obs: dict, place: Place, opts: list[dict], idx: int) -> None:
        if not plan:
            return
        by_id = {o["id"]: o for o in opts}
        for n, t in enumerate(plan["tests"]):
            if o := by_id.pop(t["id"], None):
                self.add_test(o, place, 10 + n * 3, value=t["value"], expect=t["expect"], mission=t["mission"], by="ai")
        controls = dict(brain.shown_controls(obs))
        for i in plan["explore"]:
            e = controls.get(i)
            if e and not off_limits(e, self.target) and not e.get("href"):
                self.queue(Place(place.url, (*place.clicks, _slim(e)), came=f"\"{e['name'][:60]}\""))
        for w in plan["wrong"]:
            self.claim({**w, "observed": w["quote"]}, {"type": "visit", "place": place, "label": f"open {self.template(place.url)}"}, idx, obs)
        self.tests.sort(key=lambda t: t["rank"])

    def at_the_limit(self) -> dict | None:
        """The site promises something from an amount on ("free delivery over $100"): buy for a little more than that."""
        for least, words_ in self.promised if self.lab else []:
            if words_ in self.limits_tried or not least:
                continue
            offers = [(url, next(iter(found))) for url, (item, _) in self.rows.items()
                      if self.template(url) in self.buys and len(found := oracles.prices(item)) == 1]
            if not (choice := oracles.just_above(least, offers)):
                continue
            self.limits_tried.add(words_)
            url, n = choice
            return {"id": "", "key": f"limit{len(self.limits_tried)}", "sig": f"limit|{words_}", "type": "limit", "el": self.buys[self.template(url)], "place": Place(url),
                    "label": f"buy for a little more than {least}: \"{self.rows[url][1]}\" × {n}", "count": n, "value": "", "rank": 0, "by": "coverage", "mission": None,
                    "expect": words_[:120], "where": self.template(url)}
        return None

    def seen_by_others(self, o: dict, place: Place) -> int:
        """What another visitor already tested here comes later: first the things that nobody has tried."""
        sig = f"{self.template(place.url)}|{o['type']}|{fold(re.sub(r'[0-9]+', '#', o['label']))}"
        first = self.tried.setdefault(sig, self.role)
        return 25 if first != self.role and o["type"] not in ("form", "bad") else 0

    def add_test(self, o: dict, place: Place, rank: int, value: str = "", expect: str = "", mission: int = 0, by: str = "coverage") -> None:
        sig = f"{self.role}|{self.template(place.url)}|{'>'.join(c['name'] for c in place.clicks)}|{o['type']}|{fold(re.sub(r'[0-9]+', '#', o['label']))}"
        shared = o["el"]["nav"] or o["type"] == "click" and o["el"]["group"] is None and len(o["el"]["name"]) < 25
        if shared and o["type"] == "click" and not o.get("done"):  # the same menu button on every page is one test
            sig = f"{o['type']}|{o['el']['name']}|{o['el']['nav']}"
        elif o["el"]["nav"] and o["type"] in ("search", "markup"):  # the search field in the header is on every page too
            sig = f"{self.role if o['type'] == 'search' else ''}|{o['type']}|{o['el']['name']}|header"
        m = self.missions[mission - 1]["id"] if 0 < mission <= len(self.missions) else None
        if by == "ai":  # it may be waiting, or already done with other data: then the model's own data is a new test
            waiting = next((t for t in self.tests if t["sig"] == sig), None)
            if waiting:
                waiting.update(rank=rank, value=value, expect=expect, mission=m, by=by)
                return
            if (ran := self.ran.get(sig)) and m and not ran["mission"]:  # the rules were faster than the model: what they found counts for its mission
                ran["mission"] = m
                if ran.get("proved"):
                    self.mission_failed(ran, ran["proved"])
            sig += "|" + fold(value) if value and o["type"] in ("search", "filter", "sort", "form") else ""
        if sig in self.done:
            return
        if o["type"] == "bad" and self.template(place.url) in self.once_only:
            rank = min(rank, 31 if o.get("may") else 30)  # the last visitor could send this form only once: now the wrong values go first
        self.done.add(sig)
        self.ran[sig] = {**o, "key": f"t{len(self.done)}", "place": place, "rank": rank, "value": value, "expect": expect, "mission": m, "by": by, "sig": sig,
                         "where": self.template(place.url)}
        self.tests.append(self.ran[sig])

    def another(self, place: Place) -> Place:
        """The same kind of page for another entry: what was just done here cannot be done here again."""
        here, kind = normalize_url(place.url), self.template(place.url)
        return next((Place(u, place.clicks) for u in sorted(self.linked.get(self.role, set())) if u != here and self.template(u) == kind), place)

    def reorder(self) -> None:
        """Let the model use the results so far to decide what comes next."""
        if len(self.tests) < 4 or not self.missions or not self.usage["ai_calls"] or not self.may_judge():
            return
        head = self.tests[:12]

        def use(ans: dict | None) -> None:
            for i, key in enumerate(ans["order"] if ans else []):
                for t in self.tests:
                    if t["key"] == key:
                        t["rank"] = min(t["rank"], 20 + i)
            self.tests.sort(key=lambda t: t["rank"])
        self.later("next", brain.next_order(head, self.results, self.missions), brain.NEXT, use, max_tokens=160)

    # ---------- what was tried ----------
    def count(self, t: dict, result: str, why: str = "") -> None:
        self.ledger.put(ledger.group_of(t["type"]), t["sig"], result, why, t["label"], t["place"].url, t.get("role") or self.role)

    def count_all(self, reason: str) -> None:
        over = ledger.left_because(reason)
        for t in [*self.handed, *self.tests]:
            if not self.ledger.has(ledger.group_of(t["type"]), t["sig"]):
                self.count(t, "untried", over)
        for m in self.missions:
            if m.get("goal"):
                reached = m["goal"].get("reached")
                end = ("problem", "") if m["status"] == "problem" else ("ok", "") if reached else ("left_out", "person") if m["result"].startswith("Skipped by a person") \
                    else ("stopped", over) if m["status"] == "blocked" else ("untried", over) if not m["goal"].get("steps") else ("unclear", "not_reached")
                self.ledger.put("goals", m["id"], *end, label=m["title"])
            elif m["ran"]:
                self.ledger.put("goals", m["id"], "problem" if m["status"] == "problem" else "unclear", "" if m["status"] == "problem" else "not_reached", label=m["title"])
            else:
                self.ledger.put("goals", m["id"], "untried", over, label=m["title"])
        for role in ["", *(a.role for a in self.accounts)]:
            seen = bool(self.visited.get(role))
            self.ledger.put("accounts", role, *(("ok",) if seen else ("stopped", "no_sign_in") if role in self.visited and role not in self.home else ("untried", over)), label=role, role=role)
        super().count_all(reason)

    def page_kind(self, url: str) -> str:
        return self.template(url)

    # ---------- one test ----------
    def run_test(self, t: dict) -> None:
        idx = self.meter.steps + 1
        began = time.time()
        mission = next((m for m in self.missions if m["id"] == t["mission"]), None)
        if mission:
            mission["ran"] += 1
            if mission["status"] == "pending":
                mission.update(status="running", page=t["where"])
                self.tell_mission(mission)
        self.live.publish("action", step=idx, phase="start", test=True, kind=t["type"], label=t["label"], reason=t["expect"], expect=t["expect"],
                          value=t["value"] or None, mission=t["mission"])
        self.busy_with = "test"
        try:
            out = self.perform(t)
        finally:
            self.busy_with = ""
        self.usage["tests_run"] += 1
        self.memory.learned(t["type"], False)
        if out is None:
            self.count(t, "unclear", "gone")
            if t["type"] == "bad":
                self.once_only.add(self.template(t["place"].url))
            self.live.publish("action", step=idx, phase="done", test=True, kind=t["type"], label=t["label"], ok=False, observed="could not be run", mission=t["mission"])
            return
        if self.lab and self.role and t["type"] == "click" and t["el"]["role"] == "button" and ACTS.search(fold(t["el"]["name"])) \
                and any(r["method"] == "POST" and r["type"] in ("fetch", "xhr") and 200 <= (r["status"] or 0) < 300 for r in out.act.get("requests", [])):
            self.add_test({"id": "", "type": "twice", "el": t["el"], "label": f"press \"{t['el']['name'][:60]}\" twice quickly"}, self.another(t["place"]), 38, by="coverage")
            self.tests.sort(key=lambda x: x["rank"])
        if self.lab and t["type"] == "click" and t["el"]["role"] == "button" and not t["place"].clicks and COLLECTS.search(fold(t["el"]["name"])) and not ADDS.search(fold(t["el"]["name"])) \
                and not out.suspects and out.after["url"] == out.before["url"] and out.after["state"] != out.before["state"] and self.template(t["place"].url) != urlsplit(t["place"].url).path:
            self.add_test({"id": "", "type": "collect", "el": t["el"], "label": f"use \"{t['el']['name'][:60]}\" for several entries and take one out again"}, self.another(t["place"]), 38, by="coverage")
            self.tests.sort(key=lambda x: x["rank"])
        if t["type"] == "form" and not out.suspects and not out.unclear and _posted(out.act):
            self.plan_return(t, out)
        sig = out.after["signals"]
        key = self.page_key(out.after)
        new = 0
        if f"{self.role}|{key}" not in self.sensed or sig.get("page_errors") or sig.get("bad_responses") or (sig.get("main_status") or 0) >= 400:
            # A refused form often answers 4xx, which is right and no dead end.
            new = self.sense(out.after, idx, submitted=t["type"] in ("form", "bad", "markup", "letters") or _posted(out.act), blamed=any(s["kind"] in ("agent_letters", "agent_search_crash") for s in out.suspects))
        self.map_page(out.after, t["place"], label=t["el"]["name"])
        self.discover(t, out)
        self.log_step(idx, t["type"], t["label"], t["expect"] or ("chosen by the AI" if t["by"] == "ai" else "coverage: not picked by the AI, run because time was left"),
                      out.after, out.act, new, began, t)
        if out.after.get("refused", 0) > out.before.get("refused", 0):
            # The browser stopped a request that would change a live site: what the page did next says nothing about the site.
            self.skip(t["el"], "live website: would send data")
            self.count(t, "blocked", "read_only")
            self.live.publish("action", step=idx, phase="done", test=True, kind=t["type"], label=t["label"], ok=False, observed="Not sent: a live website is only read.", mission=t["mission"])
            return
        sums = "" if out.suspects else oracles.right_sums(out.after)
        known = {s["kind"] for s in out.suspects}
        if t["type"] != "bad" or _posted(out.act):  # a wrong number that the browser kept back stands in its field: nothing was calculated with it
            out.suspects += [s for s in self.numbers(out.after) if s["kind"] not in known]
        verdict, observed = "unclear" if out.unclear else "as_expected", ""
        self.usage["tests_unclear"] += out.unclear and not out.suspects
        for s in out.suspects:
            verdict = "problem" if self.raise_suspect(s, t, idx) else verdict
            observed = s["observed"]
        if not out.suspects:
            observed = (sums and f"The amounts are right: {sums}") or next((f for f in out.facts if f), "") or " / ".join(oracles.added_lines(out.before, out.after, 2))[:160] or "nothing new on the page"
            invented = t["type"] == "form" and any(f["type"] == "password" for f in fields_of(out.before, t.get("group"))) and SENDS.search(t["el"]["name"])
            if t["type"] not in ("markup", "pages", "tile", "back", "days", "case", "return", "path", "tongue", *habits.RANK) and not invented:  # an account that does not exist is rightly refused
                text = brain.result(t, out.before, out.after, out.act, out.facts)
                if not self.recall("fine", self.role, _portless(text, self.target.origin)):
                    self.unjudged.append({"t": t, "idx": idx, "before": out.before, "after": out.after, "facts": out.facts,
                                          "text": text})
        unsure = verdict == "unclear" or verdict != "problem" and out.suspects  # suspected and not proved is no clean result
        self.count(t, *(("unclear", "undecided") if unsure else ("problem",) if verdict == "problem" else ("ok",)))
        self.results.append(f"{t['label'][:80]}: {verdict}. {observed[:100]}")
        if t.get("rule_key") and not out.unclear:
            self.rule_over(t)
        changed = any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in out.act.get("requests", []))
        page = normalize_url(out.after["url"])
        if changed and self.lab and page in self.entries.get(self.role, {}) and self.spread.get(self.role, 0) < 6:
            self.spread[self.role] = self.spread.get(self.role, 0) + 1
            self.compare_entry(page)  # what was changed here must also be changed in the list
        self.live.publish("action", step=idx, phase="done", test=True, kind=t["type"], label=t["label"], ok=verdict != "problem", undecided=verdict == "unclear", observed=observed, mission=t["mission"])
        if mission and not mission["result"]:
            mission["result"] = observed

    def may_judge(self) -> bool:
        """The opinion of a small model never becomes a finding by itself, so its time goes to the goals first."""
        if self.agent.opinions or not self.agent.goals or not (self.goal_left() or self.unplanned or self.thinking_about("page")):
            return True
        self.unjudged = self.unjudged[-10:]
        return False

    def judge_results(self) -> None:
        batch, self.unjudged = self.unjudged[:5], self.unjudged[5:]

        def use(ans: dict | None) -> None:
            named = {p["result"] for p in ans["problems"]} if ans else set(range(9))
            for i, b in enumerate(batch, 1):
                if i not in named:
                    self.memory.keep("fine", True, self.role, _portless(b["text"], self.target.origin))
            for p in ans["problems"] if ans else []:
                if 1 <= p["result"] <= len(batch):
                    b = batch[p["result"] - 1]
                    self.claim({**p, "observed": p["quote"]}, b["t"], b["idx"], b["after"])
        self.later("judge", brain.judge([b["text"] for b in batch], self.site), brain.JUDGE if self.agent.opinions else brain.JUDGE_ONE, use, max_tokens=300)

    def follow(self, obs: dict) -> None:
        """Queue the pages this page links to."""
        for e in obs["elements"]:
            if is_file(e) and same_origin(e["href"], self.target):
                if not self.quiet:
                    self.files.setdefault(self.role, {}).setdefault(normalize_url(e["href"]), (e["name"][:80], obs["url"]))
            elif e["role"] == "link" and (e.get("href") or "").startswith("http") and not off_limits(e, self.target):
                url = e["href"] if "#/" in e["href"] or "#!" in e["href"] else normalize_url(e["href"])
                self.linked[self.role].add(url)
                self.listed.setdefault((self.role, normalize_url(obs["url"])), set()).add(url)
                self.queue(Place(url, came=f"the link \"{e['name'][:60]}\""))
                if house.RULE_PAGE.search(fold(e["name"])) and (i := next((i for i, p in enumerate(self.pages) if p.url == url), 0)) > 1 and self.rules_first < 6:
                    self.rules_first += 1  # what a site promises is read before its forms are tried
                    self.pages.insert(1, self.pages.pop(i))
            elif e["role"] == "link" and (why := off_limits(e, self.target)) == "looks destructive":
                self.skip(e, why)

    def discover(self, t: dict, out: Outcome) -> None:
        a = out.after
        if t["type"] == "back":
            return
        self.asks_to_sign_in(t["place"], a)
        if same_origin(a["url"], self.target) and (a["signals"].get("main_status") or 200) < 400:
            self.follow(a)  # a filled cart links to the checkout, an empty one does not
        opened = t["type"] == "click" and t["el"]["role"] != "menuitem" and any(e["role"] == "menuitem" for e in a["elements"]) and not any(e["role"] == "menuitem" for e in out.before["elements"])
        if t["type"] == "click" and not opened and a["url"] == out.before["url"]:  # a part of the page that was folded away: its buttons were on no page so far
            usable = lambda o: {(e["role"], fold(e["name"])) for e in o["elements"] if e["role"] in ("button", "field", "select") and e["name"]}  # noqa: E731
            opened = bool(usable(a) - usable(out.before)) and usable(a) >= usable(out.before)
        controls = frozenset(shape(a))
        # The steps of an order can differ in no more than a number in their address: then the controls tell them apart.
        step = (_posted(out.act) or any(r["method"] not in ("GET", "HEAD") for r in out.act.get("requests", []))) and controls and controls != shape(out.before) \
            and urlsplit(a["url"]).path != urlsplit(out.before["url"]).path and (self.role, controls) not in self.steps_seen
        if (self.page_key(a) == self.page_key(out.before) and not opened and not step) or (a["signals"].get("main_status") or 200) >= 400:
            return
        moved = a["url"] != out.before["url"]
        if moved and same_origin(a["url"], self.target):
            place = Place(a["url"], came=t["label"])
            if place.key() in self.queued:
                self.plan_page(a, place, self.page_key(a), self.meter.steps)
            if step:
                # The next step of an order: gone on with at once, before another test begins a new order.
                self.steps_seen.add((self.role, controls))
                place.next_step = True
                self.pages = [p for p in self.pages if p.key() != place.key()]
                self.queued.add(place.key())
                self.pages.insert(0, place)
            else:
                self.queue(place)
        elif not moved and t["type"] == "click":
            self.queue(Place(t["place"].url, (*t["place"].clicks, _slim(t["el"])), came=f"\"{t['el']['name'][:60]}\"", done=bool(t.get("done"))))

    def perform(self, t: dict) -> Outcome | None:
        """Run a test from a fresh load of its page. The same code runs again to prove a problem."""
        kind = t["type"]
        t["place"] = self.not_taken(t["place"])
        before, act = self.go(t["place"])
        if kind != "visit" and t["place"].tongue and (before.get("lang") or "")[:2] not in ("", t["place"].tongue) and (self.hear(before) or (link := self.says.get(t["place"].tongue))):
            self.do("goto", value=link, label=link)  # the site remembers a language, and another one was chosen since this test was planned
            if not self.quiet:
                self.switch[self.role] = link
            before, act = self.go(t["place"])
        if kind == "visit":
            return Outcome(before, before, act)
        if kind == "goal":
            return self.walk(t, before)
        el = t["el"] if kind in ("still", "hover", "case") else find(t["el"], before)
        if el is None and t.get("signup") and self.lab and not self.quiet:
            return self.as_a_stranger(t)
        if el is None:
            return None
        self.remember(before)
        out = getattr(self, "_" + kind)(t, el, before)
        if out and not self.quiet and kind != "tongue" and el["role"] == "link" and flows.LANG_LINK.match(fold(el["name"])) and (el.get("href") or "").startswith(self.target.origin) and habits.tongue(out.after) != habits.tongue(before):
            self.switch[self.role] = el["href"]  # the site remembers it: a second try must ask for the same language
        if out and any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in out.act.get("requests", [])):
            self.taken.add(normalize_url(t["place"].url))
            self.sent += 1
            if kind != "markup" and self.marked.get(self.role):
                self.typed_over.add(self.role)  # the same form, filled in again, replaces the tag that was typed into it
        if out and not out.suspects:
            out.suspects = oracles.check_told(out.before, out.after, out.act) or (flows.silent_error(el["name"], out.before, out.after, out.act) if kind in ("click", "form") else [])
        if out and any(r["method"] not in ("GET", "HEAD", "OPTIONS") and (r["status"] or 500) < 400 for r in out.act.get("requests", [])) \
                and not self.quiet and t["type"] in ("form", "click", "bad") and len(self.changes[self.role]) < 8:
            self.changes[self.role].append({**t, "before": {"elements": before["elements"]}})
        return out

    def walk(self, t: dict, before: dict) -> Outcome | None:
        """The steps by which the model found something, once more and without it."""
        after, act, found = before, {}, []
        for move in t["moves"]:
            before = after
            act = self.do_move(move, before)
            after = self.look()
            if not act.get("ok"):
                return None
            found = self.wrong_after(move, before, after, act)
        return Outcome(before, after, act, found)

    def as_a_stranger(self, t: dict) -> Outcome | None:
        """The page to create an account is closed to who has one: its rules are tried in a clean session."""
        self.call({"cmd": "new_session", "name": CHECK})
        try:
            before, _ = self.go(t["place"])
            el = find(t["el"], before)
            return self._bad(t, el, before) if el else None
        finally:
            self.call({"cmd": "use_session", "name": self.role})

    def not_taken(self, place: Place) -> Place:
        """An address for one time or seat can be used once. The next test takes another one from the same list."""
        if (url := normalize_url(place.url)) not in self.taken or not once(url):
            return place
        path = urlsplit(url).path
        for (role, _), links in self.listed.items():
            for other in sorted(links) if role == self.role and url in links else []:
                if urlsplit(other).path == path and once(other) and other not in self.taken:
                    return Place(other, place.clicks, place.came, done=place.done)
        return place

    def fill_bag(self, times: int) -> bool:
        """Put things into the basket as before, in the ways that worked in this scan."""
        adds = [c for c in self.changes[self.role] if c["type"] in ("form", "click") and ADDS.search(fold(c["el"]["name"]))][:2]
        was, self.quiet = self.quiet, True
        try:
            for i in range(times if adds else 0):
                self.perform(dict(adds[i % len(adds)]))
        finally:
            self.quiet = was
        return bool(adds)

    def _click(self, t: dict, el: dict, before: dict) -> Outcome:
        if self.lab and flows.TAKE_OUT.match(fold(el["name"])) and flows.entries(el["name"], before) < 2 and self.fill_bag(2):  # one entry alone does not show what else is taken out
            again, _ = self.go(t["place"])
            if (el2 := find(t["el"], again)) is not None:
                before, el = again, el2
        act = self.do("check", el, "false" if el["checked"] else "true") if el["role"] == "checkbox" else self.do("click", el)
        after = self.look()
        found = oracles.check_dead(el, before, after, act) or oracles.check_menu(el, before, after, act) or self.old_left(t, el, after)
        if not found and (done := oracles.check_finished([el["name"], *[c["name"] for c in t["place"].clicks]], before, after)):
            later, _ = self.go(t["place"])  # it can be done only once, so reading it again is the proof
            if any(oracles.CANCELLED.search(fold(x)) for x in later.get("lines", [])) and not oracles.finished(later):
                done[0]["again"] = Place(t["place"].url), lambda o: not oracles.finished(o)
                return Outcome(before, later, act, done)
        if not found and after["url"] == before["url"] and oracles.order_of(after) != oracles.order_of(before) and oracles.check_undone(el["name"], before, after, before):
            later, _ = self.go(Place(t["place"].url))
            found = oracles.check_undone(el["name"], before, after, later)
        if not found and self.lab and act.get("ok") and after["url"] == before["url"]:
            known = (main_list(before) or {}).get("titles", []) + [title for _, title in self.rows.values()]
            found = outcomes.check_opens_other(el["name"], known, before, after)
            if not found and self.role and outcomes.KEEPS.search(fold(el["name"])) and after["state"] != before["state"]:
                later, _ = self.go(t["place"])
                found = outcomes.check_forgotten(el["name"], before, after, later)
            if not found and outcomes.VOTES.search(fold(el["name"])) and act.get("requests"):
                seen = [before, after]
                while len(seen) < 4 and (again := find(t["el"], seen[-1])):
                    self.do("click", again)
                    seen.append(self.look())
                found = outcomes.check_votes(el["name"], seen)
        if not found and self.lab and outcomes.still_waiting(after) and (s := self.never_ready(after)):
            found = s
        if not found and self.lab and act.get("ok"):
            found = flows.removed_more(el["name"], before, after) or (flows.removed_other(el["entry"], el["name"], before, after) if flows.TAKE_OUT.match(fold(el["name"])) and el.get("entry") else [])
            if not found and any(r["method"] not in ("GET", "HEAD", "OPTIONS") for r in act.get("requests", [])) and (said := flows.said_done(el["name"], before, after)):
                later, _ = self.go(t["place"])
                found = flows.no_effect(el["name"], said, before, later)
        if not found and self.lab and el.get("posts") and self.role in self.begun and act.get("ok") and urlsplit(after["url"]).path != urlsplit(before["url"]).path and (after["signals"].get("main_status") or 200) < 400:
            found = self.kept_to_the_end([], before, after, False)  # the last step has no field any more, only "Reserve"
        if not found:
            found = habits.check_partial_total(el["name"], before, after)
        if not found and act.get("ok") and after.get("overlay") and not before.get("overlay") and not after["overlay"]["focus"] and after["url"] == before["url"]:
            self.do("key", value="Escape", label="Escape")
            if self.look().get("overlay"):
                found = [suspect("agent_dialog_keyboard", "medium", {"control": el["name"][:80]}, "The window takes the focus when it opens, and Escape closes it.",
                                 "The focus stayed on the page behind the window, and Escape did not close it.", "")]
        return Outcome(before, after, act, found)

    def never_ready(self, after: dict) -> list[dict]:
        """The page says "Loading". Two more looks, some seconds apart, decide whether that ever ends."""
        said = outcomes.still_waiting(after)
        for _ in range(2):
            time.sleep(1.5)
            if outcomes.still_waiting(self.look()) != said:
                return []
        return [suspect("agent_loading", "medium", {"text": said}, "The page shows what it found, or says that there is nothing.", f"It still says '{said}'.", said)]

    def _back(self, t: dict, el: dict, before: dict) -> Outcome:
        """Pages that a script swaps must come back with the browser's Back button. A normal page load always does."""
        act = self.do("click", el)
        there = self.look()
        if there["url"] == before["url"] or any(r.get("type") == "document" for r in act["requests"]) or fold(there["text"]) == fold(before["text"]):
            return Outcome(before, there, act, [], ["The page was loaded in the normal way, so Back works."])
        self.do("back", label="Back")
        after = self.look()
        stuck = after["url"] == before["url"] and fold(after["text"]) == fold(there["text"])
        return Outcome(before, after, act, [suspect("agent_back_broken", "high", {"from": checks.path_of(there["url"]), "to": checks.path_of(before["url"])},
                                                    "Back shows the page that was open before.", "The address changes back, but the page on the screen stays the same.", "")] if stuck else [],
                       ["Back showed the earlier page again."])

    def _enter(self, el: dict, before: dict) -> dict:
        """Send a search or filter the way its page offers: its own button, else the Enter key."""
        btn = submit_of(before, el["group"]) if el["group"] is not None else None
        if btn and not off_limits(btn, self.target) and len([b for b in before["elements"] if b["group"] == el["group"] and b["role"] == "button"]) <= 2:
            return self.do("click", btn)
        return self.do("key", value="Enter") if el["role"] == "field" else {"requests": [], "dialogs": [], "ok": True}

    def _query(self, el: dict, before: dict, text: str) -> tuple[dict, dict]:
        typed = self.put(el, text)
        act = self._enter(el, before)
        act["requests"] = [*typed["requests"], *act["requests"]]
        return self.look(), act

    def _search(self, t: dict, el: dict, before: dict) -> Outcome:
        corpus = self.corpus.get(self.list_key(before), []) or (main_list(before) or {}).get("titles", [])
        query = t["value"] or _word(corpus)
        t["value"] = query
        after, act = self._query(el, before, query)
        if urlsplit(after["url"]).path != urlsplit(before["url"]).path:  # a search field in the header answers with another list than the one here
            corpus = self.corpus.get(self.list_key(after), [])
        suspects, facts = oracles.check_search(query, before, after, corpus)
        if suspects and suspects[0]["kind"] == "agent_search_miss" and oracles.not_searched(el["name"], query, main_list(before), main_list(after)):
            suspects = []
        suspects = self.typed_apart(t, query, el, after, act, corpus) or suspects
        found = (main_list(after) or {}).get("count", 0)
        if not suspects and found and any(fold(query) in fold(c) for c in corpus):
            for variant in dict.fromkeys([query.upper(), query.lower(), query + " ", query.translate(oracles.AR_FOLD)]):
                if variant == query:
                    continue
                again, _ = self.go(t["place"])
                el2 = find(t["el"], again)
                if el2 is None:
                    break
                got, act2 = self._query(el2, again, variant)
                n = (main_list(got) or {}).get("count", 0)
                names = {fold(x) for x in (main_list(got) or {}).get("titles", [])}
                if n < found and not all(fold(x) in names for x in main_list(after)["titles"]):
                    suspects.append(suspect("agent_search_variant", "medium", {"query": query, "variant": variant, "found": found, "count": n},
                                            f"'{variant}' should find the same {found} entries as '{query}'.", f"It finds {n}."))
                    return Outcome(before, got, act2, suspects, facts)
        sig = f"{self.role}|{self.template(t['place'].url)}|{el['name']}"
        if not suspects and self.lab and (self.quiet or sig not in self.odd_searches):
            self.odd_searches.add(sig)
            again, _ = self.go(t["place"])
            if el2 := find(t["el"], again):  # what people paste: a phone number, a name with a bracket, a quote
                got, act2 = self._query(el2, again, ODD)
                if self._crashed(got, act2):
                    t["value"] = ODD
                    return Outcome(again, got, act2, [suspect("agent_search_crash", "high", {"query": ODD}, "Any text can be searched for, and the page says when nothing is found.",
                                                              "The server failed.")], facts)
        if not suspects and (named := oracles.name_in(main_list(before))):
            whole, title = named
            hits = {}
            for q in (whole, whole.split()[1]):
                again, _ = self.go(t["place"])
                if (el2 := find(t["el"], again)) is None:
                    break
                hits[q] = self._query(el2, again, q)
                if q == whole and fold(title) in fold(hits[q][0]["text"]):
                    break
            else:
                one = hits[whole.split()[1]][0]
                if fold(title) in fold(one["text"]) and main_list(one) and not (main_list(hits[whole][0]) or {}).get("count"):
                    t["value"] = whole
                    return Outcome(again, hits[whole][0], hits[whole][1], [suspect("agent_search_miss", "high", {"query": whole, "missing": title, "count": main_list(one)["count"]},
                                                                                  f"'{title}' names '{whole}', and a search for '{whole.split()[1]}' alone finds it.", "Nothing is found.")], facts)
        if not suspects and not t.get("nonsense"):
            again, _ = self.go(t["place"])
            if el2 := find(t["el"], again):
                got, act2 = self._query(el2, again, "zqxjv")
                extra, _ = oracles.check_search("zqxjv", again, got, corpus)
                extra = extra or flows.silent_empty(again, got)
                if extra:
                    return Outcome(again, got, act2, extra, facts)
        return Outcome(before, after, act, suspects or oracles.check_count(before, after), facts)

    def _choose(self, el: dict, wanted: str) -> dict | None:
        opts = [o for o in el["options"] if fold(o["text"]) != fold(el["value"] or "")]
        return next((o for o in opts if wanted and fold(o["text"]) == fold(wanted)), None) or \
            next((o for o in opts if o["value"] and o["text"] in oracles._values([x["text"] for x in opts])), None) or (opts[0] if opts else None)

    def _filter(self, t: dict, el: dict, before: dict) -> Outcome | None:
        suspects, facts, last, paged, one = [], [], None, False, None
        start = before
        names = [o["text"] for o in el["options"] if o["value"]]  # one without a value asks for everything, whatever it says
        first = self._choose(el, t["value"])
        if not first:
            return None
        if re.search(r"\b12\b", " ".join(names)) and re.search(r"\b24\b", " ".join(names)):  # a way of writing the time, not a filter
            act = self.put(el, first["value"])
            after = self.look()
            t["value"] = first["text"]
            return Outcome(before, after, act, flows.check_clock(names, before, after), ["The times are the same in both ways of writing."])
        rest = [o for o in el["options"] if o["text"] in oracles._values(names) and o is not first][:7]
        for opt in [first, *rest]:
            if last is not None:
                start, _ = self.go(t["place"])
                el = find(t["el"], start)
                if el is None:
                    break
            act = self.put(el, opt["value"])
            btn = submit_of(start, el["group"])
            mid = self.look()
            if btn and mid["url"] == start["url"] and main_list(mid) and main_list(start) and main_list(mid)["items"] == main_list(start)["items"]:
                act = self._enter(el, start)
                mid = self.look()
            s, f = oracles.check_filter(opt["text"], names, start, mid)
            s = s or habits.check_month(opt["text"], mid) or oracles.check_count(start, mid)
            facts += f
            if not s and not paged and (nxt := oracles.next_control(mid) or next((e for e in mid["elements"] if e["role"] in ("link", "button") and not e["nav"] and not e.get("disabled") and NEXT_PART.match(fold(e["name"]))), None)) \
                    and not off_limits(nxt, self.target):
                paged = True
                turn = self.do("click", nxt)
                second = self.look()
                lost = [x for x in oracles.check_filter(opt["text"], names, start, second)[0] if x["kind"] == "agent_filter_wrong"]
                if lost:
                    t["value"] = opt["text"]
                    suspects = [{**lost[0], "kind": "agent_filter_lost", "expected": f"The next page also shows only '{opt['text']}'."}]
                    last = Outcome(start, second, turn)
                    break
            if last is None or s:
                last = Outcome(start, mid, act)
                t["value"] = opt["text"]
            if s:
                suspects = s
                break
            # A second condition must not switch the first one off.
            other = next((e for e in mid["elements"] if e["role"] == "select" and e["selector"] != el["selector"] and len(e["options"]) > 1
                          and not re.search(r"sort|order|ترتيب", fold(e["name"] + e["field_name"]))), None)
            one = mid if opt is first else one
            pick = other and self._choose(other, "")
            if pick and opt is first:
                act = self.put(other, pick["value"])
                seen = self.look()
                if submit_of(mid, other["group"]) and seen["url"] == mid["url"] and (main_list(seen) or {}).get("items") == (main_list(mid) or {}).get("items"):  # the list waits for the button
                    act = self._enter(other, mid)
                both = self.look()
                if s := habits.check_kept(el, opt["text"], other, pick["text"], both):
                    last, suspects = Outcome(start, both, act), s
                    break
                s, _ = oracles.check_filter(opt["text"], names, start, both)
                s = [x for x in s if x["kind"] == "agent_filter_wrong"] or laws.more_with_both(mid, both, (opt["text"], pick["text"]))
                if s and s[0]["kind"] == "agent_filter_widens":
                    last, suspects = Outcome(start, both, act), s
                    break
                if s:
                    s[0]["params"]["filter"] = f"{opt['text']} + {pick['text']}"
                    last, suspects = Outcome(start, both, act), s
                    break
        if last and not suspects and self.lab and (got := self.filter_on_a_later_page(t, first, one)):
            t["value"], (start, after, act, suspects) = first["text"], got
            last = Outcome(start, after, act)
        if last:
            last.suspects, last.facts = suspects, facts[:3]
        return last

    def _tile(self, t: dict, el: dict, before: dict) -> Outcome:
        act = self.do("click", el)
        after = self.look()
        return Outcome(before, after, act, oracles.check_tile(el["name"], before, after), ["The number and the list agree, or the list does not say how long it is."])

    def _range(self, t: dict, el: dict, before: dict) -> Outcome | None:
        prices = sorted(p for p in (oracles.price_of(i) for i in main_list(before)["items"]) if p is not None)
        if len(prices) < 3:
            return None
        lo, hi = find(t["lo"], before) if t["lo"] else None, find(t["hi"], before) if t["hi"] else None
        low, high = str(int(prices[len(prices) // 3])), str(int(prices[2 * len(prices) // 3]) + 1)
        if t.get("none"):
            return self.nothing_fits(t, before)
        if t.get("cents"):  # a price that is not a whole number
            low, high = f"{low}.50", f"{int(high) - 1}.50"
        for f, v in ((lo, low), (hi, high)):
            if f:
                self.put(f, v)
        act = self._enter(hi or lo, before)
        after = self.look()
        bounds = low if lo else None, high if hi else None
        t["value"] = f"{low if lo else '…'} - {high if hi else '…'}"
        if oracles.refused(before, after, act, [f["name"] for f in (lo, hi) if f]):  # a field for whole numbers takes no cents, so the list was never filtered
            return self.outcome(before, after, act, [], [f"Not decided: {t['value']} was not accepted."], unclear=True)
        suspects = oracles.check_range(*bounds, after)
        if suspects:
            return Outcome(before, after, act, suspects)
        # The same range together with another condition.
        page = self.go(t["place"])[0] if not t.get("cents") else {"elements": []}
        lo, hi = find(t["lo"], page) if t["lo"] else None, find(t["hi"], page) if t["hi"] else None
        other = next((e for e in page["elements"] if e["role"] == "select" and e["group"] == (hi or lo or {"group": -1})["group"] and not SORT.search(words(e))), None)
        pick = self._choose(other, "") if other else None
        if pick and (lo or hi):
            self.put(other, pick["value"])
            for f, v in ((lo, low), (hi, high)):
                if f:
                    self.put(f, v)
            act2 = self._enter(hi or lo, page)
            got = self.look()
            if s := oracles.check_range(*bounds, got):
                s[0]["params"]["filter"] += f" + {pick['text']}"
                return Outcome(page, got, act2, s)
        if t["hi"] and not t.get("cents") and (got := self.other_digits(t, high, after)):
            return got
        return Outcome(before, after, act, [], ["Every listed price is inside the range."])

    def _days(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """From the day of one entry to that same day: this entry stays, and only entries of that day."""
        lst = main_list(before)
        lo, hi = find(t["lo"], before) if t["lo"] else None, find(t["hi"], before) if t["hi"] else None
        col = next((c for f in (lo, hi) if f and (c := oracles.day_column(lst, f["name"])) is not None), None) if lst else None
        if col is None:
            return None
        days = sorted({"-".join(f"{n:02d}" for n in d) for r in lst["cells"] if len(r) > col for d in oracles.dates(r[col])})
        first = last = days[len(days) // 2]
        if t.get("wide"):  # about half of the entries: several, but not all
            first, last = (days[len(days) // 3], days[-1]) if lo else (None, days[2 * len(days) // 3])
        for f, day in ((lo, first), (hi, last)):
            if f:
                self.put(f, day)
        btn = submit_of(before, (lo or hi)["group"])
        act = self.do("click", btn) if btn and not off_limits(btn, self.target) else self._enter(hi or lo, before)
        after = self.look()
        t["value"] = f"{first if lo else '…'} - {last if hi else '…'}"
        return Outcome(before, after, act, oracles.check_days(first if lo else None, last if hi else None, col, before, after), ["The list has exactly the entries of these days."])

    def _sort(self, t: dict, el: dict, before: dict) -> Outcome | None:
        last = None
        wanted = self._choose(el, t["value"])
        for opt in sorted(el["options"], key=lambda o: o is not wanted)[:4]:
            now = self.look() if last else before
            el = find(t["el"], now)
            if el is None:
                break
            act = self.put(el, opt["value"])
            after = self.look()
            same = (main_list(after) or {}).get("items") == (main_list(now) or {}).get("items")
            if after["url"] == now["url"] and same and submit_of(now, el["group"]):
                act = self._enter(el, now)
                after = self.look()
            s, f = oracles.check_sort(opt["text"], after)
            if last is None or s:
                last = Outcome(now, after, act, s, f)
                t["value"] = opt["text"]
            if s:
                break
        return last

    def _column(self, t: dict, el: dict, before: dict) -> Outcome:
        act = self.do("click", el)
        after = self.look()
        s, f = oracles.check_sort(el["name"], after, column=el["name"])
        return Outcome(before, after, act, s or self.turned(t, el, after), f)

    def _pages(self, t: dict, el: dict, before: dict) -> Outcome:
        seen, now, act, complete = [before], before, {"requests": [], "dialogs": [], "ok": True}, False
        for n in range(1, 8):
            nxt = oracles.next_control(now, n)
            if nxt is None or off_limits(nxt, self.target):
                complete = True
                break
            act = self.do("click", nxt)
            later = self.look()
            if later["state"] == now["state"] or (main_list(later) or {}).get("items") == (main_list(now) or {}).get("items"):
                complete = True
                break
            self.remember(later)
            seen.append(later)
            now = later
        grows = len(seen) > 1 and main_list(seen[1]) and main_list(seen[0]) and main_list(seen[1])["items"][:1] == main_list(seen[0])["items"][:1] \
            and main_list(seen[1])["count"] > main_list(seen[0])["count"]
        found = oracles.check_pages(seen[-1:] if grows else seen, complete)
        if not found and len(seen) > 1 and not self.quiet:
            self.look_far(before, now, t["place"])
        return Outcome(before, now, act, found, [f"{len(seen)} pages were opened."])

    def _fill(self, values: list[tuple[dict, str]]) -> None:
        for f, v in values:
            self.put(f, v)
        # "A part of one day" brings fields for the hours: a person fills them in too.
        if (pick := next((f for f, _ in reversed(values) if f["role"] in ("radio", "checkbox", "switch", "select")), None)) and pick["group"] is not None:
            now = self.look()
            for f, v in good_values(now, pick["group"], arabic=(now.get("lang") or "").startswith("ar")):
                if f["selector"] not in self.stood_there.get(pick["group"], ()) and not f["value"]:
                    self.put(f, v)

    def form_key(self, obs: dict, el: dict) -> str:
        """The same form on every page (a newsletter in the footer) is one form."""
        return f"{fold(el['name'])}|{','.join(sorted(inputs.name_of(f) for f in fields_of(obs, el['group'])))}"

    def good(self, obs: dict, el: dict, target_value: str = "") -> list[tuple[dict, str]]:
        """One honest try, with what is known about this form from earlier refusals, in this scan or an earlier one."""
        key = self.form_key(obs, el)
        if key not in self.learned:
            self.learned[key] = self.memory.recall("form", key) or {} if self.memory else {}
        known, out = self.learned[key], []
        self.stood_there[el["group"]] = {f["selector"] for f in fields_of(obs, el["group"])}
        for f, v in good_values(obs, el["group"], target_value, arabic=(obs.get("lang") or "").startswith("ar")):
            kept = known.get(inputs.name_of(f))
            out.append((f, inputs.restore(kept) if kept and not (target_value and v == target_value) else v))
        return out

    def formatted(self, obs: dict, el: dict) -> set[str]:
        """Fields of this form that want a format of their own: other text in them is refused, whatever its letters are."""
        known = self.learned.get(self.form_key(obs, el), {})
        return {f["selector"] for f in fields_of(obs, el["group"]) if inputs.name_of(f) in known or inputs.first_value(f)}

    def learn(self, key: str, fields: list[dict], fix: dict[str, str]) -> None:
        for f in fields:
            if f["selector"] in fix:
                self.learned.setdefault(key, {})[inputs.name_of(f)] = inputs.store(f, fix[f["selector"]])

    def correct(self, t: dict, el: dict, before: dict, after: dict, act: dict, values: list) -> tuple[dict, dict, dict, list, bool]:
        """The site refused ordinary data: read why, correct it and send it again, at most twice. (before, after, act, values, refused)"""
        key, no = self.form_key(before, el), True
        for _ in range(2):
            fix = inputs.repair(values, inputs.messages(before, after))
            if not fix or self.meter.remaining_seconds <= 0:
                break
            self.learn(key, [f for f, _ in values], fix)
            again, _ = self.go(t["place"])
            if (btn := find(t["el"], again)) is None:
                break
            values = self.good(again, btn, t["value"])
            self._fill(values)
            act = self.do("click", btn)
            before, after = again, self.look()
            no = oracles.refused(before, after, act, [f["name"] for f in fields_of(before, btn["group"])])
            if not no:
                break
        return before, after, act, values, no

    def ask_what_it_wants(self, t: dict, el: dict, before: dict, after: dict, values: list) -> None:
        """The words of the page were not enough for the code: once per form, the model proposes other data."""
        key, role = self.form_key(before, el), self.role
        if self.quiet or key in self.asked_for:
            return
        self.asked_for.add(key)
        fields = [(i, f, v) for i, (f, v) in enumerate(values, 1) if f["role"] in ("field", "select") and f["type"] not in ("password", "file")]

        def use(ans: dict | None) -> None:
            by_number = {i: (f, v) for i, f, v in fields}
            fix = {}
            for x in ans["values"] if ans else []:
                f, v = by_number.get(x["field"], (None, ""))
                want = inputs.allowed(f, x["value"]) if f else None
                if want is not None and want != v:
                    fix[f["selector"]] = want
            if fix:
                self.learn(key, [f for _, f, _ in fields], fix)
                if self.role == role:
                    self.tests.insert(0, {**t, "key": t["key"] + "+", "rank": 0, "corrected": True})
        if fields:
            self.later("form", brain.refused_form(after, el["name"], fields, inputs.messages(before, after)), brain.FORM, use, max_tokens=260)

    def _form(self, t: dict, el: dict, before: dict) -> Outcome:
        values = self.good(before, el, t["value"])
        edits = [(f["selector"], f["name"], next((o["text"] for o in f["options"] if o["value"] == v), v) if f["role"] == "select" else v)
                 for f, v in values if f["type"] != "password" and f["role"] in ("field", "select") and not CARD.search(words(f) + " " + f["autocomplete"])]
        if not any(f["value"] and f["role"] == "field" for f, _ in values):  # an empty form is for sending, a filled one for changing
            edits = []
        picks = [(f["selector"], f["name"], o["text"]) for f, v in values if not edits and el.get("posts") and f["role"] == "select" and f["value"] for o in f["options"] if o["value"] == v]
        code = next(((c, p, w) for c, p, w in self.codes if not t["value"]), None)
        used = [f for f, _ in values if code and f["type"] in ("text", "") and is_coupon(f, el["name"])]
        values = [(f, code[0] if f in used else v) for f, v in values]  # try the code the site advertises, as a visitor would
        self._fill(values)
        act = self.do("click", el)
        after = self.look()
        mine = [f["name"] for f in fields_of(before, el["group"])]
        no = oracles.refused(before, after, act, mine)
        if no and self.lab and (pair := outcomes.span([f for f, _ in values])):  # these days may be taken: once more, later in the year
            again, _ = self.go(t["place"])
            if (btn := find(t["el"], again)) and (days := outcomes.span(fields_of(again, btn["group"]))):
                start = days_after(next(v for f, v in values if f is pair[0]), 38)
                self._fill([(f, start if f is days[0] else days_after(start, 3) if f is days[1] else v) for f, v in self.good(again, btn, t["value"])])
                act = self.do("click", btn)
                before, after = again, self.look()
                no = oracles.refused(before, after, act, mine)
        secret = any(f["type"] == "password" for f, _ in values)  # signing in with an invented account is rightly refused
        if no and self.lab and not self._crashed(after, act) and (not secret or len(values) > 2):
            before, after, act, values, no = self.correct(t, el, before, after, act, values)
            if no and not secret:
                self.ask_what_it_wants(t, el, before, after, values)
        chosen = [(f["field_name"], f["name"], [r["name"] for r in fields_of(before, f["group"]) if r["field_name"] == f["field_name"] and r is not f])
                  for f, _ in values if f["type"] == "radio"]
        chosen += [(f["name"], o["text"], [x["text"] for x in f["options"] if x is not o]) for f, v in values if f["role"] == "select" for o in f["options"] if o["value"] == v]
        facts = [f"Data sent: {', '.join(f['name'] + '=' + ('***' if f['type'] == 'password' else v[:30]) for f, v in values[:8])}."]
        suspects = []
        if not no:
            self.without.setdefault(self._form_id(t), fold(after["text"]))
        if self.lab and outcomes.still_waiting(after) and (s := self.never_ready(after)):
            return Outcome(before, after, act, s, facts)
        if no:
            facts.append("This account was invented for the test and does not exist: refusing it is right." if any(f["type"] == "password" for f, _ in values)
                         else "The site did not accept this data. Decide whether refusing it was right.")
        elif used and (wrong := [*oracles.check_code(code, after), *self.code_again(code[0], el, after)]):
            suspects = wrong
        elif lost := oracles.check_choices(chosen, after):
            suspects = lost
        elif left := self.still_offered(t, after) or self.old_left(t, el, after):
            suspects = left
        elif edits and not SENDS.search(el["name"]) and not asks_for_a_page(act) and urlsplit(after["url"]).path == urlsplit(before["url"]).path and (act.get("requests") or after["state"] != before["state"]):
            if not (told := oracles.confirmed(before, after)) and ((said := [x for x in oracles.added_lines(before, after) if not any(oracles.echoes(x, v) for _, _, v in edits)][:1]) or not habits.took(act)):
                # Nothing was stored (a calculator), or an answer in words that we do not know: perhaps a refusal.
                return Outcome(before, after, act, [], [f"Not decided: nothing says that it was saved{f' ({said[0][:120]})' if said else ''}."], unclear=True)
            later, _ = self.go(t["place"])
            if find(t["el"], later):
                message = told or next(iter(after.get("messages", [])), "")
                suspects = oracles.check_saved(edits, later, message)
                facts.append("After reloading, the changed fields still hold the new values." if not suspects else "")
        elif len(picks) > 1 and self.lab and oracles.confirmed(before, after):
            later, _ = self.go(t["place"])
            if find(t["el"], later):
                suspects = oracles.half_saved(picks, later, next(iter(after.get("messages", [])), ""))
        if not suspects and not no and self.lab and not self._crashed(after, act):
            suspects = (self.not_everywhere(values, before) if edits else []) or self.kept_to_the_end(chosen, before, after, oracles.next_step(before, after, mine))
        if not suspects and not no and self.lab and not self._crashed(after, act) and act.get("requests"):
            suspects = flows.total_moved(before, after, [f for f, _ in values])
            typed = [(f["field_name"] or f["name"], f["name"], v) for f, v in values if f["role"] == "field" and f["type"] in ("text", "email", "tel", "textarea", "", "date", "number") and v and not CARD.search(words(f) + " " + f["autocomplete"])]
            back = next((e for e in after["elements"] if e["role"] in ("link", "button") and not e["nav"] and flows.BACK.match(fold(e["name"])) and not off_limits(e, self.target)), None)
            if typed and back and any(e["role"] in ("field", "radio", "select") and not e["nav"] for e in after["elements"]):
                self.do("click", back)
                suspects += flows.step_lost(typed, self.look())
        if not suspects and not self._crashed(after, act):
            suspects = oracles.check_language(before, after)
        if not no and not self._crashed(after, act):
            self.accepted.add(self._form_id(t))
            if (known := self.learned.get(key := self.form_key(before, el))) and not self.quiet:
                self.usage["forms_learned"] += 1
                self.memory.keep("form", known, key)
        return Outcome(before, after, act, suspects, facts, unclear=no and not secret and not suspects)

    def code_again(self, code: str, el: dict, after: dict) -> list[dict]:
        """A discount code that is used already must not lower the price once more."""
        btn = find(el, after)
        field = next((f for f in fields_of(after, btn["group"]) if f["role"] == "field" and is_coupon(f, btn["name"])), None) if btn else None
        total = lambda o: next((r[1] for r in reversed(oracles.amounts(o)) if oracles.TOTAL.search(r[0]) and not oracles.SUB.search(r[0])), None)  # noqa: E731
        was = total(after)
        if not field or not was:
            return []
        self.put(field, code)
        self.do("click", btn)
        now = total(self.look())
        if now is None or now >= was:
            return []
        return [suspect("agent_code_repeat", "high", {"code": code, "before": str(was), "after": str(now)}, f"'{code}' lowers the price once.", f"Entered again, it lowered the total from {was} to {now}.")]

    def _limit(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """An empty bag, a purchase just above the promised amount, then the pages that show what is charged."""
        own = self.quiet  # a repeat has a clean session already
        if not own:
            self.call({"cmd": "new_session", "name": CHECK})
        try:
            before, _ = self.go(t["place"])
            if (el := find(t["el"], before)) is None:
                return None
            values = [(f, v) for f, v in self.good(before, el) if f["type"] != "number"]
            count = next((f for f in fields_of(before, el["group"]) if f["type"] == "number" or re.search(r"qty|quantity|الكميه|الكمية", words(f), re.I)), None)
            if count is None and t["count"] > 1:
                return None
            if count is not None:
                many = str(t["count"])
                if count["role"] == "select" and (many := next((o["value"] for o in count["options"] if o["text"].strip() == many), "")) == "":
                    return None
                values = [(f, v) for f, v in values if f is not count] + [(count, many)]
            self._fill(values)
            act = self.do("click", el)
            after, seen = self.look(), set()
            for _ in range(3):
                if s := oracles.check_promise(after, self.promised):
                    return Outcome(before, after, act, s)
                seen.add(normalize_url(after["url"]))
                to = next((e for e in after["elements"] if e["role"] == "link" and BAG.search(e["name"]) and (e.get("href") or "").startswith("http")
                           and normalize_url(e["href"]) not in seen and not off_limits(e, self.target)), None)
                if to is None:
                    break
                after, _ = self.go(Place(to["href"]))
            return Outcome(before, after, act, [], ["The site charges what it promises at this amount."])
        finally:
            if not own:
                self.call({"cmd": "use_session", "name": self.role})

    def _form_id(self, t: dict) -> str:
        return f"{self.template(t['place'].url)}|{fold(t['el']['name'])}"

    @staticmethod
    def _crashed(after: dict, act: dict) -> bool:
        return (after["signals"].get("main_status") or 0) >= 500 or any((r["status"] or 0) >= 500 for r in act.get("requests", []))

    def _letters(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """The same form with a name and an address as many customers write them."""
        if self._form_id(t) not in self.accepted:
            return None  # it does not take ordinary data either: nothing to learn about letters
        own = self.formatted(before, el)
        # As long as the plain text that was accepted, so that a refusal is about the letters and not about the length.
        values = [(f, "ليلى حسن Zoë" + " نور é" * max(0, -(-(len(v) - 12) // 6))) if lettered(f) and f["selector"] not in own else (f, v) for f, v in self.good(before, el)]
        names = [f["name"] for f, v in values if v.startswith("ليلى حسن Zoë")]
        if not names:
            return None
        self._fill(values)
        act = self.do("click", el)
        after = self.look()
        crashed = self._crashed(after, act)
        no = oracles.refused(before, after, act, [f["name"] for f in fields_of(before, el["group"])])
        if crashed or no:  # is it the letters? An address already registered, or a bag now empty, is refused with plain data as well
            again, _ = self.go(t["place"])
            if (btn := find(t["el"], again)) is None:
                return None
            self._fill(self.good(again, btn))
            plain = self.do("click", btn)
            then = self.look()
            if self._crashed(then, plain) or oracles.refused(again, then, plain, [f["name"] for f in fields_of(again, btn["group"])]):
                return Outcome(before, after, act, [], ["The form refuses plain data now as well, so this says nothing about letters."])
        s = [suspect("agent_letters", "high", {"field": names[0], "entered": "ليلى حسن Zoë"}, "The form takes a name in any alphabet, as it took a plain one.",
                     "The server failed." if crashed else "The form refused it.")] if crashed or no else []
        return Outcome(before, after, act, s, ["Arabic and accented letters were accepted."])

    def _bad(self, t: dict, el: dict, before: dict) -> Outcome | None:
        f = find(t["field"], before)
        if f is None:
            return None
        if t.get("owed"):  # an earlier test may have paid a part of it
            due = outcomes.owed(f, el["name"], before)
            if due is None:
                return None
            t.update(bad=f"{due + 1:f}", limit=str(due))
        if t.get("share"):  # of an amount that this page names
            if (bad := limits.part_of(t["share"], before)) is None:
                return None
            t["bad"] = bad
        values = [(g, v) for g, v in self.good(before, el) if g["selector"] != f["selector"] and (not t.get("left_out") or g["field_name"] != t["left_out"])]
        # Another choice than the one that stands may take the field away that this is about.
        stands = {g["field_name"] for g in fields_of(before, el["group"]) if g["type"] == "radio" and g["checked"]}
        values = [(g, v) for g, v in values if not (g["type"] == "radio" and g["field_name"] in stands)]
        typed = [(g["selector"], g["name"], g["tag"], v) for g, v in values if g["role"] == "field" and g["type"] in ("text", "textarea", "") and v and not CARD.search(words(g) + " " + g["autocomplete"])]
        if t.get("stock") and (n := flows.left(f, before)) != t["limit"]:  # an earlier test may have taken some
            more = None if n is None else str(n + 1) if f["role"] == "field" else next((o["value"] for o in f["options"] if o["text"].strip() == str(n + 1)), None)
            if more is None:
                return None
            t.update(bad=more, limit=n)
        if t.get("other"):
            values = [(g, t["other_value"] if g["selector"] == t["other"]["selector"] else v) for g, v in values]
            if t["other"]["selector"] not in [g["selector"] for g, _ in values] and (other := find(t["other"], before)):
                values.append((other, t["other_value"]))
        if t.get("rule"):  # an address that is already registered would be refused for that reason
            self.addresses += 1
            values = [(g, f"qa.rule-{self.run_id[:6]}-{self.addresses}@example.test" if g["role"] == "field" and v.endswith("@example.test") else v) for g, v in values]
        for g, v in t.get("also") or []:  # the rest of the data keeps the rule
            values = [*[(x, y) for x, y in values if x["selector"] != g["selector"]], *([(h, v)] if (h := find(g, before)) else [])]
        self._fill(values if t.get("left_out") else [*values, (f, t["bad"])])
        act = self.do("click", el)
        after = self.look()
        t["value"] = t["why"] if f["type"] == "password" else t["bad"] or "(empty)"
        t["expect"] = t["expect"] or f"The site refuses {t['why']} in \"{f['name']}\" and explains why."
        sent = any(r["method"] not in ("GET", "HEAD", "OPTIONS") and 200 <= (r["status"] or 0) < 400 for r in act.get("requests", []))
        no = oracles.refused(before, after, act, [f["name"] for f in fields_of(before, el["group"])])
        if sent and not no and flows.came_back([(s, v) for s, _, _, v in typed], el["name"], before, after, act):
            return Outcome(before, after, act, [suspect("agent_silent_error", "medium", {"control": el["name"][:80], "status": next((r["status"] for r in act["requests"] if r["method"] == "POST"), "")},
                                                        "The page says what is wrong, in words.", f"The form with {t['why']} in \"{f['name']}\" came back without a word.", el["name"][:80])])
        if sent and not no and flows.answered(act) and urlsplit(after["url"]).path == urlsplit(before["url"]).path and not oracles.added_lines(before, after) and not after.get("messages") and find(t["el"], after):
            return Outcome(before, after, act, [], ["The same form came back without a word, so nothing says whether it was taken."], unclear=True)
        if sent and not no and after["state"] != before["state"]:
            shown = f"The form was accepted. Now shown: {' / '.join(oracles.added_lines(before, after, 3))[:200]}"
            if t.get("limit"):  # the page itself names the limit: no opinion is involved
                s = suspect("agent_limit_ignored", "medium", {"field": f["name"], "limit": t["limit"], "entered": t["bad"]}, t["expect"], shown)
                much = oracles.parse_money(t["bad"])
                if t.get("owed"):  # paid is paid: the proof is that it is still booked
                    was = oracles.prices(before["text"])
                    s["again"] = Place(after["url"]), lambda o: outcomes.overdrawn(o) or (much in oracles.prices(o["text"]) and much not in was)
                return Outcome(before, after, act, [s])
            if t.get("other"):
                return Outcome(before, after, act, [suspect("agent_ends_reversed", "medium", {"low": t["other"]["name"], "low_value": t["other_value"], "high": f["name"], "high_value": t["bad"]}, t["expect"], shown)])
            if t.get("rule"):
                return Outcome(before, after, act, [suspect("agent_rule_ignored", "medium", {"rule": t["rule"], "field": f.get("legend") or f["name"], "entered": t["value"]}, t["expect"], shown, "")])
            if t.get("may"):  # both are right, taking it and explaining the format; only a failure is not
                return Outcome(before, after, act, [], [f"The site took {t['why']}."])
            if t.get("trial"):
                return Outcome(before, after, act, [], ["This field may be left empty."])
            if t["bad"] == "" and "*" in f["name"]:  # the site itself says that it is needed: no opinion is involved
                return Outcome(before, after, act, [suspect("agent_required_ignored", "medium", {"field": f["name"]}, t["expect"], shown)])
            if not self.quiet and holds(t["bad"], after) and not holds(t["bad"], before):
                t["kept_at"] = after["url"]
            return Outcome(before, after, act, [suspect("agent_invalid_accepted", "medium", {"field": f["name"], "entered": t["bad"]}, t["expect"], shown)])
        lost = outcomes.check_input_lost(typed, after) if no and any(r.get("type") == "document" and r["method"] == "POST" for r in act.get("requests", [])) else []
        if no and self._form_id(t) not in self.accepted and any(g["role"] == "field" for g, _ in values) and not any(fold(f["name"]) in fold(x) for x in inputs.messages(before, after)):
            # Refused, but so was ordinary data, and no message names this field: the reason can be another one.
            return Outcome(before, after, act, [*oracles.check_language(before, after), *lost], ["Not decided: this form has not taken ordinary data either, so the refusal says nothing about this value."], unclear=True)
        return Outcome(before, after, act, [*oracles.check_language(before, after), *lost] if no else [], ["The site refused the wrong value." if no else "Nothing was sent."], unclear=not no)

    def still_offered(self, t: dict, after: dict) -> list[dict]:
        """A time or a seat that was just taken must not be offered to the next person."""
        link = normalize_url(t["place"].url)
        if t["place"].clicks or urlsplit(after["url"]).path == urlsplit(link).path or not once(link):
            return []
        for (role, page), links in list(self.listed.items()):
            if role != self.role or link not in links or urlsplit(page).path == urlsplit(link).path:
                continue
            obs, _ = self.go(Place(page))
            e = next((e for e in obs["elements"] if e["role"] == "link" and not e.get("disabled") and normalize_url(e.get("href") or "") == link), None)
            if e and not oracles.ROOM.search(obs["text"]):
                s = suspect("agent_still_offered", "high", {"offer": e["name"][:60], "path": checks.path_of(page)},
                            f"'{e['name'][:60]}' is no longer offered after it was taken.", f"{checks.path_of(page)} still offers it.", e["name"][:60])
                return [{**s, "again": (Place(page), lambda o: any(e["role"] == "link" and not e.get("disabled") and normalize_url(e.get("href") or "") == link for e in o["elements"]))}]
            return []
        return []

    def old_left(self, t: dict, el: dict, after: dict) -> list[dict]:
        """Moving an entry must not leave a second one behind: /appointments/12/change that ends at /appointments/15."""
        was, now = RECORD.match(urlsplit(t["place"].url).path), RECORD.match(urlsplit(after["url"]).path)
        if not was or not now or was[1] != now[1] or was[2] == now[2] or not (MOVES.search(was[3] or "") or MOVES.search(el["name"])) or (after["signals"].get("main_status") or 200) >= 400:
            return []
        path = was[1] + was[2]
        stays = lambda o: (o["signals"].get("main_status") or 200) < 400 and urlsplit(o["url"]).path == path and not GONE.search(fold(o["text"]))  # noqa: E731
        if not stays(self.go(Place(self.target.origin + path))[0]):
            return []
        return [{"again": (Place(self.target.origin + path), stays), **suspect("agent_old_left", "high", {"old": path, "new": now[1] + now[2]}, f"After the change, {path} is replaced or marked as moved.",
                        f"{now[1] + now[2]} was made and {path} is still there as before.")}]

    def _markup(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """Does typed text become part of the page's code? Local copies only (see plan_page)."""
        if el["role"] == "field":
            after, act = self._query(el, before, TAG)
            name = el["name"]
        else:
            free = {f["selector"] for f, _ in self.good(before, el) if f["role"] == "field" and f["type"] in ("text", "textarea", "", "search")}
            free = free - self.formatted(before, el) or free
            values = [(f, TAG if f["selector"] in free else v) for f, v in self.good(before, el)]
            names = [f["name"] for f, v in values if v == TAG]
            if not names:
                return None
            name = names[0]
            self._fill(values)
            act = self.do("click", el)
            after = self.look()
            if not self.quiet:
                self.marked.setdefault(self.role, {}).setdefault(name, t)
        hit = self.call({"cmd": "has", "selector": "[data-iye]"})["count"]
        if not hit and el["role"] != "field":
            self.go(t["place"])
            hit = self.call({"cmd": "has", "selector": "[data-iye]"})["count"]
        s = [suspect("agent_markup", "high", {"field": name}, "Typed text is always shown as text.", "The tag became an element of the page.")] if hit else []
        return Outcome(before, after, act, s, ["The typed tag was shown as text or not shown, which is correct."])

    def _stay(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """Dates at the edges: exactly the length that earns a discount, and a stay that runs into a period already taken."""
        rule, busy = outcomes.discount_from(before), outcomes.busy_spans(before, date.today())
        plain = {fold(x) for x in before["lines"]}
        out = None

        def ask(start: date, nights: int) -> tuple[Outcome, bool, list[str]] | None:
            page, _ = self.go(t["place"])
            btn = find(t["el"], page)
            days = outcomes.span(fields_of(page, btn["group"])) if btn else None
            if not days:
                return None
            self._fill([(f, str(start) if f is days[0] else str(start + timedelta(nights)) if f is days[1] else v) for f, v in self.good(page, btn)])
            act = self.do("click", btn)
            after = self.look()
            new = [x for x in after["lines"] if fold(x) not in plain]
            no = oracles.refused(page, after, act, [f["name"] for f in fields_of(page, btn["group"])]) or not any(oracles.TOTAL.search(x) for x in new)
            return Outcome(page, after, act), no, new

        found: list[dict] = []
        free = lambda a, n: not any(a < e and s < a + timedelta(n) for s, e in busy)  # noqa: E731
        starts = [d for d in (date.today() + timedelta(n) for n in range(20, 300, 23))]
        taken_ok = False
        if rule:
            n, words_ = rule
            for start in [d for d in starts if free(d, n + 1)][:3]:
                more, exact = ask(start, n + 1), ask(start, n)
                if not more or not exact or more[1] or exact[1]:
                    continue
                out, taken_ok = exact[0], True
                less = lambda lines: any(oracles.OFF.search(x) for x in lines)  # noqa: E731
                if less(more[2]) and not less(exact[2]):
                    found.append(suspect("agent_threshold", "medium", {"promise": words_[:120], "count": n, "next": n + 1}, f"The discount is there from {n} on.",
                                         f"With {n} there is no discount; with {n + 1} there is."))
                break
        if not taken_ok and (start := next((d for d in starts if free(d, 2)), None)):
            got = ask(start, 2)
            taken_ok, out = bool(got) and not got[1], got[0] if got else out
        for s, e in busy[:3] if taken_ok else []:
            a = s - timedelta(1)
            if a <= date.today() or not free(a, 1):
                continue
            got = ask(a, 2)
            if got and not got[1]:
                out = got[0]
                found.append(suspect("agent_overlap", "high", {"start": str(a), "end": str(a + timedelta(2)), "taken": f"{s} – {e}"}, "The site says that these days are not free.",
                                     f"It offers {a} to {a + timedelta(2)}, although {s} to {e} is taken."))
                break
        return Outcome(out.before, out.after, out.act, found, ["The dates at the limits were handled as the page says."] if not found else []) if out else None

    def _untick(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """A choice that was taken out again must be gone, also from the price."""
        first = lambda o: next((f for f in fields_of(o, el["group"]) if f["type"] == "checkbox" and not f["disabled"] and not AGREE.search(words(f))), None)  # noqa: E731
        box = first(before)
        if box is None:
            return None
        name = re.sub(r"\s*[-–(+]?\s*(?:[$€£]|\b(?:egp|usd|eur)\b)?\s*\d[\d,.]*.*$", "", fold(box["name"])).strip()
        if len(name) < 4:
            return None
        texts, out = [], None
        for ticked in ("false", "true", "false"):
            page, _ = self.go(t["place"])
            btn, box = find(t["el"], page), first(page)
            if btn is None or box is None:
                return None
            if bool(box["checked"]) != (ticked == "true"):
                self.put(box, ticked)
            act = self.do("click", btn)
            after = self.look()
            if oracles.refused(page, after, act) or after["url"] == page["url"]:
                return None
            texts.append(fold(after["text"]))
            out = Outcome(page, after, act)
        gone = [name in x for x in texts]
        # The second time it is there from the start: that the first try left it behind is the fault itself.
        if gone == [False, True, True] or self.quiet and all(gone):
            out.suspects = [suspect("agent_extra_kept", "high", {"choice": box["name"][:80]}, "It is gone from the order and from the price.", f"The next page still lists '{box['name'][:80]}'.")]
        else:
            out.facts = ["The choice could be taken out again."] if gone == [False, True, False] else []
        return out

    def _marks(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """A list of ticks that is saved twice: what was ticked before must still be ticked after one more was added."""
        boxes = lambda o: {f["name"]: f for f in fields_of(o, el["group"]) if f["type"] == "checkbox" and not f["disabled"] and not AGREE.search(words(f))}  # noqa: E731
        page, had, out = before, {n for n, f in boxes(before).items() if f["checked"]}, None
        for _ in range(1 if had else 2):
            now, btn = boxes(page), find(t["el"], page)
            free = next((n for n, f in now.items() if not f["checked"]), None)
            if btn is None or len(now) < 3 or free is None:
                return out
            self.put(now[free], "true")
            act = self.do("click", btn)
            after = self.look()
            if oracles.refused(page, after, act) or self._crashed(after, act) or not act.get("requests"):
                return out
            out = Outcome(page, after, act)
            later, _ = self.go(t["place"])
            kept = {n for n, f in boxes(later).items() if f["checked"]}
            if free not in kept:  # nothing is stored here: a filter, or a form that starts afresh
                return out
            if lost := sorted(had - kept):
                out.after = later
                out.suspects = [suspect("agent_marks_lost", "high", {"added": free[:80], "lost": ", ".join(lost)[:120], "count": len(lost)}, f"'{lost[0][:80]}' is still ticked.", f"After saving once more, only what was added is ticked; {len(lost)} earlier are gone.")]
                return out
            had, page = kept, later
        out.facts = ["Ticks that were saved earlier are still there after saving again."]
        return out

    def _decline(self, t: dict, el: dict, before: dict) -> Outcome | None:
        """The bank says no: the order must not count as paid. Only cards made for testing are used, on an approved local copy."""
        values = [(f, "4000000000000002" if v == "4242424242424242" else v) for f, v in self.good(before, el)]
        if not any(v == "4000000000000002" for _, v in values):
            return None
        self._fill(values)
        act = self.do("click", el)
        after = self.look()
        new = [x for x in after["lines"] if x not in before["lines"]]
        if not any(outcomes.DECLINED.search(fold(x)) for x in new):
            return Outcome(before, after, act, [], ["The site did not say that this card was declined."])
        ref = next((x for x in reversed(urlsplit(t["place"].url).path.split("/")) if re.search(r"\d", x)), "")
        lists = [u for u in [*self.visited.get(self.role, {}), *self.own_pages(after)] if "#" not in self.template(u) and "?" not in u and ORDERS.search(urlsplit(u).path)]
        for url in list(dict.fromkeys(lists))[:3] if ref else []:  # also one that stands in the menu and was not opened yet
            page, _ = self.go(Place(url))
            if said := outcomes.settled(page, ref):
                s = suspect("agent_declined_ok", "critical", {"ref": ref, "path": checks.path_of(url), "says": said}, "It is still waiting for payment.", f"{checks.path_of(url)} describes it as '{said}'.", said)
                return Outcome(before, page, act, [{**s, "again": (Place(url), lambda o: bool(outcomes.settled(o, ref)))}])
        return Outcome(before, after, act, [], ["The card was declined, and nothing counts as paid."])

    def learn_hidden(self, obs: dict) -> None:
        """"Show my email address" is switched off: then nobody else may see that address."""
        for e in obs["elements"] if self.role else []:
            if e["type"] != "checkbox" or e["checked"] or not (m := SHOWS.search(fold(e["name"]))):
                continue
            what = m[1] or m[2]
            f = next((f for f in fields_of(obs, e["group"]) if f["role"] == "field" and f["value"] and len(f["value"]) >= 6
                      and re.search(ALIKE.get(what, what), fold(words(f)))), None)
            if f:
                self.hides.setdefault(self.role, {})[obs["url"]] = (e["name"], f["value"])

    def check_hidden(self) -> None:
        """What an account chose to hide, looked for on the pages that anybody can open."""
        for role, options_ in self.hides.items():
            for source, (option, value) in list(options_.items()):
                self.call({"cmd": "use_session", "name": ""})
                self.do("goto", value=self.target.url, label="as a visitor")
                for url, page in list(self.visited.get(role, {}).items()):
                    if normalize_url(source) == url or fold(value) not in fold(page["text"]):
                        continue
                    got = self.call({"cmd": "fetch_as_user", "url": url})
                    if not got.get("ok") or got["status"] != 200 or fold(value) not in fold(got["text"]):
                        continue
                    self.role = ""
                    idx, began = self.meter.steps + 1, time.time()
                    obs, act = self.go(Place(url))
                    if fold(value) in fold(obs["text"]):
                        path = checks.path_of(url)
                        self.log_step(idx, "access", f"open {path} as a visitor", f"\"{option}\" is switched off", obs, act, 1, began)
                        self.report(suspect("agent_private_shown", "high", {"option": option[:80], "path": path}, "Other people do not see it.", f"{path} shows it to everybody."),
                                    {"place": Place(url), "type": "visit", "label": path}, idx, obs, "reproduced")
                        break

    def check_open_data(self) -> None:
        """What the public pages load in the background: does it hold more than the page shows? The same requests, read again."""
        asked: set[str] = set()
        for url, page in list(self.visited.get("", {}).items()):
            for addr in page["api"]:
                kind = self.template(addr).split("?")[0]
                if kind in asked or len(asked) >= 12 or self.meter.remaining_seconds <= 0 or not same_origin(addr, self.target):
                    continue
                asked.add(kind)
                got = self.call({"cmd": "fetch_as_user", "url": addr})
                if not got.get("ok") or got["status"] != 200 or "json" not in got.get("type", "") or not (hit := outcomes.open_data(got["text"], page["text"])):
                    continue
                names, severity = hit
                idx, began, path = self.meter.steps + 1, time.time(), checks.path_of(addr)
                obs, act = self.go(Place(url))
                self.log_step(idx, "access", f"read the answer of {path}", "public pages load it", obs, act, 1, began)
                self.report(suspect("agent_open_data", severity, {"path": path.split("?")[0], "fields": ", ".join(names[:5])}, "The answer holds only what the page needs.",
                                    f"Everybody can read these fields: {', '.join(names[:5])}."), {"place": Place(url), "type": "visit", "label": path}, idx, obs, "measured")

    def check_entries(self) -> None:
        """Every row of the lists seen, compared with the page it opens. Pages are only fetched, which costs almost no time."""
        asked: dict[str, int] = {}
        for url, (source, title, row, states) in list(self.entries.get(self.role, {}).items()) if self.lab else []:
            kind = self.template(url)
            if asked.get(kind, 0) >= 20 or self.meter.remaining_seconds <= 20 or looks_destructive(url):
                continue
            asked[kind] = asked.get(kind, 0) + 1
            self.checkpoint()
            got = self.call({"cmd": "fetch_as_user", "url": url})
            if got.get("ok") and got["status"] == 200 and urlsplit(got["url"]).path == urlsplit(url).path and facts.differs(row, states, got["pairs"], self.differing.get(kind, set())):
                self.compare_entry(url)

    def compare_entry(self, url: str) -> bool:
        """Read the list and then the page again, one after the other, so that a change between the two visits is not taken for a fault."""
        kind, entry = self.template(url), self.entries.get(self.role, {}).get(normalize_url(url))
        if not entry:
            return False
        source, title, *_ = entry
        idx, began = self.meter.steps + 1, time.time()
        listing, _ = self.go(Place(source))
        now = next((r for r in facts.rows_of(listing) if normalize_url(r[0]) == normalize_url(url)), None)
        if now is None:
            return False
        obs, act = self.go(Place(url))
        found = facts.differs(now[2], now[3], obs.get("pairs", []), self.differing.get(kind, set()))
        self.log_step(idx, "visit", f"compare {checks.path_of(url)} with its row in {checks.path_of(source)}", "the list and the page must say the same", obs, act, int(bool(found)), began)
        if not found:
            return False
        self.differing.setdefault(kind, set()).add(fold(found[0]))
        s = facts.differing(title, found)
        return self.raise_suspect({**s, "again": (Place(url), lambda o: any(fold(label) == fold(found[0]) and fold(v) == fold(found[2]) for label, v in o.get("pairs", [])))},
                                  {"type": "visit", "place": Place(url), "label": f"open {checks.path_of(url)}"}, idx)

    def read_in_both(self) -> None:
        """Pages that were read in one language only are read once in the other, when the site has a link for it. Nothing is sent."""
        for _ in range(2):  # there, and back again
            here, _ = self.go(Place(self.home.get(self.role) or self.target.url))
            link = next((e for e in here["elements"] if e["role"] == "link" and flows.LANG_LINK.match(fold(e["name"])) and not e.get("current") and (e.get("href") or "").startswith(self.target.origin) and not off_limits(e, self.target)), None)
            if not link or self.meter.remaining_seconds <= 60:
                return
            there, _ = self.go(Place(link["href"]))
            lang = habits.tongue(there)
            if lang == habits.tongue(here) or self.template(there["url"]) != self.template(here["url"]) and urlsplit(there["url"]).path == urlsplit(link["href"]).path:
                return  # each language has addresses of its own: these are pages like any other
            self.switch[self.role] = link["href"]
            for url in self.only_once_read(lang)[:16]:
                if self.meter.remaining_seconds <= 30:
                    return
                idx, began, place = self.meter.steps + 1, time.time(), Place(url, came="the same page in the other language")
                obs, act = self.go(place)
                found = self.numbers(obs)
                self.log_step(idx, "visit", url, place.came, obs, act, len(found), began)
                for s in found:
                    self.raise_suspect(s, {"type": "visit", "place": place, "label": f"open {self.template(url)}"}, idx)

    def only_once_read(self, lang: str) -> list[str]:
        """Pages of this visitor that nobody has read in this language."""
        known = {kind for (_, kind), (_, seen) in self.spoken.items() if lang in seen}
        return [u for (role, kind), (u, _) in self.spoken.items() if role == self.role and kind not in known]

    def check_bag(self) -> None:
        """A filled basket, looked at in another language."""
        page = next((u for u in self.visited.get(self.role, {}) if BAG.search(urlsplit(u).path.replace("/", " "))), None)
        if not self.lab or not page or self.role in self.bags or self.meter.remaining_seconds <= 30:
            return
        before, act = self.go(Place(page))
        link = next((e for e in before["elements"] if e["role"] in ("link", "button") and flows.LANG_LINK.match(fold(e["name"])) and not e.get("current") and not off_limits(e, self.target)), None)
        if not link:
            return
        if (not oracles.prices(before["text"]) or flows.EMPTY.search(fold(before["text"]))) and (not self.fill_bag(1) or not oracles.prices(self.go(Place(page))[0]["text"])):
            return
        self.bags.add(self.role)
        idx, began = self.meter.steps + 1, time.time()

        def change() -> tuple[dict, list[dict]]:
            here, _ = self.go(Place(page))
            e = find(link, here)
            self.do("click", e) if e else None
            there = self.look()
            if urlsplit(there["url"]).path != urlsplit(here["url"]).path and not BAG.search(urlsplit(there["url"]).path.replace("/", " ")):
                return there, []  # the link leads to the start page: that says nothing about the basket
            return there, flows.bag_lost(here, there)

        after, found = change()
        self.log_step(idx, "click", f"look at the basket in another language (\"{link['name']}\")", "the basket holds the same things", after, act, int(bool(found)), began)
        self.go(Place(page))
        if found:
            def twice() -> dict | None:  # with the way back in between
                there, lost = change()
                return there if lost else None
            self.raise_suspect({**found[0], "proof": twice}, {"type": "click", "el": link, "place": Place(page), "label": f"use \"{link['name']}\""}, idx)
            self.go(Place(page))

    def check_stored(self) -> None:
        """Text typed on one page often appears on another, such as a public profile. Is the typed tag code there?"""
        if not self.marked.get(self.role) or not self.lab:
            return
        if self.role in self.typed_over:
            self.quiet = True
            for t in list(self.marked[self.role].values())[:3]:
                self.perform(dict(t))
            self.quiet = False
        name = fold(next((a.username for a in self.accounts if a.role == self.role), "")).split("@")[0]
        mine = lambda u: not ((name and name in fold(u)) or re.search(r"/(profile|account|me|u|users?|members?)(/|$)", u))  # noqa: E731
        kinds: set[str] = set()
        for url in sorted(self.visited.get(self.role, {}), key=mine):
            kind = self.template(url).split("?")[0]
            if (kind in kinds and mine(url)) or len(kinds) >= 10 or self.meter.remaining_seconds <= 0:
                continue
            kinds.add(kind)
            idx, began = self.meter.steps + 1, time.time()
            obs, act = self.go(Place(url))
            tagged = lambda _=None: self.call({"cmd": "has", "selector": "[data-iye]"})["count"] > 0  # noqa: E731
            if tagged():
                self.log_step(idx, "markup", f"open {checks.path_of(url)} after typing text that looks like code", "is it shown as text?", obs, act, 1, began)
                s = suspect("agent_markup", "critical", {"field": list(self.marked[self.role])[-1]}, "Typed text is always shown as text.", f"The tag became an element of {checks.path_of(url)}.")
                self.raise_suspect({**s, "again": (Place(url), tagged)}, {"type": "visit", "place": Place(url), "label": f"open {kind}"}, idx)
                return

    # ---------- proving ----------
    def numbers(self, obs: dict) -> list[dict]:
        row, entry = self.rows.get(normalize_url(obs["url"])), self.entries.get(self.role, {}).get(normalize_url(obs["url"]))
        if entry and {fold(h) for h in entry[2]} & {fold(label) for label, _ in obs.get("pairs", [])}:
            row = None  # compare_entry does this more exactly, column by column
        if self.row_read.get(normalize_url(obs["url"])) != self.sent:  # the scan itself may have changed the entry since
            row = None
        if (obs["signals"].get("main_status") or 200) < 400:
            self.spoken.setdefault((self.role, self.template(obs["url"])), (obs["url"], set()))[1].add(habits.tongue(obs))
        times = habits.check_times(obs, self.times)
        if not times and (named := habits.times_of(obs)):
            self.times.setdefault(flows.language_twin(obs["url"]), (habits.tongue(obs), named))
        return [*habits.read(obs, self.role), *times, *outcomes.check_raw_code(obs), *flows.check_tech(obs), *flows.check_reversed(obs), *flows.check_periods(obs, self.per), *flows.check_states(obs, {k: v for (role, sent, k), v in self.states_seen.items() if (role, sent) == (self.role, self.sent)}), *house.check_shown(obs, self.house, self.role), *outcomes.check_tab(obs), *(outcomes.check_closed_form(obs) or flows.check_called_off(obs)), *flows.check_pay_button(obs), *outcomes.check_currency(obs, self.template(obs["url"]), self.priced),
                *(oracles.check_lines(obs) or oracles.check_money(obs) or oracles.check_foot(obs) or oracles.check_left_out(obs)), *oracles.check_wordless(obs), *oracles.check_declared(obs), *oracles.check_percent(obs), *oracles.check_weekday(obs), *oracles.check_closed(obs, self.closed), *oracles.check_direction(obs), *oracles.check_badge(obs), *oracles.check_garbled(obs), *oracles.check_keyboard(obs), *oracles.check_promise(obs, self.promised),
                *(oracles.check_detail(*row, obs) if row else [])]

    def claim(self, c: dict, t: dict, idx: int, *seen: dict) -> bool:
        """A problem the model says it sees. Without words that are really on the page it goes no further."""
        if t["type"] == "form" and re.search(r"missing|empty|without|required|invalid|فارغ|بدون|ناقص|مطلوب", fold(c["title"])):
            self.usage["claims_without_quote"] += 1  # every field was filled in with good data, so the claim is about something that did not happen
            return False
        if not oracles.quoted(c["quote"], *seen):
            self.usage["claims_without_quote"] += 1
            return False
        return self.raise_suspect({"kind": "agent_judged", "severity": c["severity"], "quote": c["quote"], "expected": c["expected"],
                                   "observed": c["observed"], "evidence": {},
                                   "params": {"title": c["title"], "expected": c["expected"], "observed": c["observed"]}}, t, idx)

    def raise_suspect(self, s: dict, t: dict, idx: int) -> bool:
        """Repeat the test in a new session. Only what happens again, and survives a second look, becomes a finding."""
        where = self.template(t["place"].url)
        p = s["params"]
        if s["kind"] in ("agent_no_keyboard", "agent_badge_wrong", "agent_undone", "agent_false_success", "agent_untranslated", "agent_lang_wrong", "agent_number_reversed", "agent_time_wrong", "agent_period_differs", "agent_state_differs"):  # one component used on many pages
            ident = checks.fingerprint(s["kind"], fold(re.sub(r"\S*[@\d]\S*", "#", str(p.get("control") or p.get("label") or p.get("message") or p.get("text") or p.get("declared") or p.get("number")))).split()[:2])
        elif s["kind"] == "agent_not_saved" and t.get("el"):
            ident = checks.fingerprint(s["kind"], fold(t["el"]["name"]), fold(p["field"]))
        else:
            ident = checks.fingerprint(s["kind"], where, fold(str(p.get("rule") or p.get("field") or p.get("control") or p.get("filter") or p.get("order") or p.get("label")
                                                                   or (p.get("title") if s["kind"] == "agent_judged" else ""))))
        lang = self.page_lang.get(self.role, "")
        same = f"{s['kind']}|{self.template(self.started_at) if self.started_at else where}|{t['el']['selector'] if t.get('el') else ''}"
        if any(x["same"] == same and x["lang"] != lang and x["status"] == "confirmed" for x in self.suspects) and s["kind"] not in PER_LANGUAGE:
            return True  # the same fault on the same page in its other language
        if any(x["ident"] == ident for x in self.suspects):
            if known := any(x["ident"] == ident and x["status"] == "confirmed" for x in self.suspects):
                self.mission_failed(t, s["observed"])
            return known
        if s["kind"] in ONE_CAUSE and any(x["kind"] == s["kind"] and x["status"] == "confirmed" for x in self.suspects):
            return True  # the same calculation or setting, seen on another page
        title = checks.render(s["kind"], p, self.lang)[0]
        entry = {"id": f"s{len(self.suspects) + 1}", "ident": ident, "kind": s["kind"], "title": title, "expected": s["expected"], "observed": s["observed"],
                 "status": "checking", "severity": s["severity"], "reason": "", "why": "not_checked", "same": same, "lang": lang}
        self.suspects.append(entry)
        self.usage["suspects"] += 1
        self._tell(entry)
        self.spot, self.seek = None, {fold(str(p[k])) for k in ("field", "control", "label", "low", "high") if p.get(k)}
        try:
            if s.get("proof"):
                if again := s.pop("proof")():
                    self.show_place(s)
            else:
                again = self.read_again(s, *s.pop("again")) if s.get("again") else self.repeat(s, t)
        finally:
            self.seek = set()
        if again is None:
            entry.update(status="suspected", reason="It did not happen again in a new session.", why="not_again")
        elif s["kind"] == "agent_judged" and not self.agent.opinions:
            # A small model often calls normal behaviour a fault, and agrees with itself on a second look: not worth asking.
            entry.update(status="suspected", why="opinion", reason="رأي نموذج الذكاء الاصطناعي ولم يثبته أي قياس. راجعه بنفسك." if self.lang == "ar"
                         else "The AI model's opinion; nothing measured proves it. Please look at it yourself.")
        elif s["kind"] == "agent_judged" or (s["kind"] == "agent_invalid_accepted" and not self.plainly_wrong(p)):
            entry["reason"] = "Seen again. A second look is still to come."
            did = t["label"] + (f" ({t.get('value')})" if t.get("value") else "")

            def use(ans: dict | None) -> None:
                decision = ans["decision"] if ans else "not_sure"
                entry.update(status={"real_problem": "confirmed", "not_a_problem": "rejected"}.get(decision, "suspected"), reason=ans["reason"] if ans else "", why="not_sure")
                self.usage["suspects_rejected"] += entry["status"] == "rejected"
                self.close_suspect(entry, s, t, idx, again, "ai_reviewed")
            looked = [ident, s["quote"]]
            if earlier := self.recall("review", *looked, text=again["text"]):
                use(earlier)
                return entry["status"] == "confirmed"

            def keep(ans: dict | None) -> None:
                if ans:
                    self.memory.keep("review", ans, *looked, text=again["text"])
                use(ans)
            self.later("review", brain.review({**s, "title": title, "did": did}, again), brain.REVIEW, keep, max_tokens=140)
            return False
        else:
            entry["status"] = "confirmed"
        return self.close_suspect(entry, s, t, idx, again, "reproduced")

    @staticmethod
    def plainly_wrong(p: dict) -> bool:
        """No opinion is needed: text without an @ as an email address, a birth in the future, less than nothing as a price or a quantity."""
        if re.search(r"birth|\bdob\b|الميلاد", p["field"], re.I) and re.fullmatch(r"20\d\d-\d\d-\d\d", p["entered"]):
            return True
        if p["entered"].startswith("-") and re.search(r"amount|price|cost|\btotal\b|qty|quantity|guests|people|seats|nights|number of|المبلغ|السعر|سعر|التكلفة|الكمية|عدد", p["field"], re.I) and not re.search(r"credit|refund|adjust|correct|differen|change|balance|temperature|خصم|تعديل|فرق|رصيد|حرارة", p["field"], re.I):
            return True
        return "@" not in p["entered"] and bool(re.search(r"e-?mail|البريد", p["field"], re.I)) and not re.search(r"\bor\b|user|phone|mobile|/|\bأو\b|اسم|هاتف", p["field"], re.I)

    def close_suspect(self, entry: dict, s: dict, t: dict, idx: int, again: dict | None, proof: str) -> bool:
        self._tell(entry)
        if entry["status"] != "confirmed":
            return False
        if t["type"] not in ("visit", "goal"):
            self.memory.learned(t["type"], True)
        self.report(s, t, idx, again, proof)
        t["proved"] = s["observed"]
        if t.get("sig") and t["type"] not in ("visit", "goal"):
            self.count(t, "problem")  # also when the second look came after the test
        self.mission_failed(t, s["observed"])
        return True

    def mission_failed(self, t: dict, observed: str) -> None:
        """A test of this mission proved a problem, or met one that was proved before."""
        if mission := next((m for m in self.missions if m["id"] == t.get("mission")), None):
            mission.update(status="problem", result=observed)
            self.tell_mission(mission)

    def _tell(self, entry: dict) -> None:
        self.live.publish("suspect", **{k: v for k, v in entry.items() if k not in ("ident", "kind", "same", "lang")})

    def read_again(self, s: dict, place: Place, holds) -> dict | None:
        """What was done can be done only once (the time is taken now), so its result is read in a new session instead: as
        somebody else would see it, then signed in."""
        account, self.quiet = next((a for a in self.accounts if a.role == self.role), None), True
        try:
            for name in (CHECK, self.role):
                self.call({"cmd": "new_session" if name == CHECK else "use_session", "name": name})
                if name == CHECK and account and self.sign_in(account) is None:
                    continue
                if name == CHECK and (lang := self.switch.get(self.role)):
                    self.do("goto", value=lang, label=lang)
                obs, _ = self.go(place)
                if holds(obs):
                    self.show_place(s)
                    return obs
                if name == CHECK and urlsplit(obs["url"]).path == urlsplit(place.url).path and (obs["signals"].get("main_status") or 200) < 400:
                    return None  # it was shown, and is right
            return None
        finally:
            self.quiet = False
            self.call({"cmd": "use_session", "name": self.role})

    def repeat(self, s: dict, t: dict) -> dict | None:
        """The observation that shows the problem again, or None. Second try: after the changes made so far (a filled cart)."""
        account = next((a for a in self.accounts if a.role == self.role), None)
        lang, self.quiet = self.switch.get(self.role), True
        gone = True  # the form is not there any more
        try:
            joined = not account and any(f["type"] == "password" for c in self.changes[self.role] for f in fields_of(c["before"], c.get("group")))
            for before_it in ([], self.changes[self.role], None):
                if before_it is None:
                    if not joined:  # an account made during the scan cannot be made twice: then the visit is repeated in its own session
                        break
                    self.call({"cmd": "use_session", "name": self.role})
                    before_it = []
                else:
                    self.call({"cmd": "new_session", "name": CHECK})
                if account and self.sign_in(account) is None:
                    return None
                if lang:  # the language was chosen on an earlier page
                    self.do("goto", value=lang, label=lang)
                if before_it:
                    self.typed_over.add(self.role)
                for c in before_it:
                    if c["key"] != t.get("key"):
                        self.perform(dict(c))
                out = self.perform(dict(t))
                if out:
                    if s["kind"] == "agent_judged":
                        if oracles.quoted(s["quote"], out.after, out.before):
                            self.show_place(s)
                            return out.after if oracles.quoted(s["quote"], out.after) else out.before
                    elif any(x["kind"] == s["kind"] for x in [*out.suspects, *self.numbers(out.after)]):
                        self.show_place(s)
                        return out.after
                gone = gone and out is None
                if not self.changes[self.role]:
                    break
            # Some things can be done once for each person, such as one appointment. Then somebody else who has an account shows it again.
            for other in self.accounts if account and gone and t["type"] in ("form", "bad", "stored", "untick") else []:
                if other.role == self.role or re.sub(r"\W*\d+$", "", other.role) != re.sub(r"\W*\d+$", "", self.role):
                    continue
                self.call({"cmd": "new_session", "name": CHECK})
                if self.sign_in(other) is None:
                    continue
                if lang:
                    self.do("goto", value=lang, label=lang)
                if (out := self.perform(dict(t))) and any(x["kind"] == s["kind"] for x in out.suspects):
                    self.show_place(s)
                    return out.after
            if t.get("kept_at"):  # it cannot be sent again. What was taken stands there in a new session too
                self.call({"cmd": "new_session", "name": CHECK})
                if not account or self.sign_in(account) is not None:
                    obs, _ = self.go(Place(t["kept_at"]))
                    if holds(t["bad"], obs) and not any(holds(t["bad"], {"text": str(e.get("value") or "")}) for e in obs["elements"]):
                        return obs
            return None
        finally:
            self.quiet = False
            self.call({"cmd": "use_session", "name": self.role})

    def report(self, s: dict, t: dict, idx: int, obs: dict, proof: str) -> None:
        el = next((e for e in obs["elements"] if s["quote"] and fold(s["quote"]) in fold(e["name"])), None)
        evidence = {**s["evidence"], "proof": proof, "expected": s["expected"], "actual": s["observed"], "quote": s["quote"], "role": self.role or None,
                    "screenshot": obs.get("screenshot"), "screenshot_sha256": obs.get("screenshot_sha256"),
                    "steps": [f"open {t['place'].url}", *[f"use \"{c['name']}\"" for c in t["place"].clicks],
                              *([m.told() for m in t["moves"]] if t["type"] == "goal" else
                                [t["label"] + (f": {t['value']}" if t.get("value") else "")] if t["type"] != "visit" else [])]}
        if s["kind"] in SECURITY:
            evidence["engine"] = "security"
        if m := next((m for m in self.missions if m["id"] == t.get("mission")), None):
            evidence["objective"] = m["title"]
        if s.get("spot"):
            evidence["spot"] = s["spot"]
        elif el and el["in_view"] and obs.get("screenshot"):
            evidence["spot"] = {"shot": obs["screenshot"], "sha256": obs.get("screenshot_sha256"), **{k: round(min(max(v, 0), 1), 4) for k, v in el["box"].items()}}
        f = checks._finding(s["kind"], s["severity"], s["kind"], s["params"], obs["url"], idx, evidence, self.template(obs["url"]),
                            *[fold(str(s["params"].get(k, ""))) for k in (("rule",) if s["params"].get("rule") else ("field", "control", "filter", "order", "label", "title", "path"))])
        if s["kind"] == "agent_filter_wrong" and t["type"] == "range":  # the same filter with other prices, or beside another condition
            f["fingerprint"] = checks.fingerprint(s["kind"], "range", urlsplit(obs["url"]).path)
        self.record_findings([f])
        if n := self.nodes.get(self.page_key(obs)):
            n["problems"] += 1

    # ---------- fixed checks on every new page ----------
    def sense(self, obs: dict, idx: int, submitted: bool = False, blamed: bool = False) -> int:
        """The checks of the other engines (errors, access, security settings, speed) on a page the agent reached."""
        self.sensed.add(f"{self.role}|{self.page_key(obs)}")
        res = self.call({"cmd": "observe_full"})
        full = res.get("observation") or {}
        self.last_obs = full
        found, self.passed = checks.analyze_page(full, idx, is_form_submit=submitted and (obs["signals"].get("main_status") or 0) < 500)
        if full and "observe_error" not in full:
            self.did(full, "page", **seen_on(full))
            audited, speed = self.audit_page(full, idx)
            found += audited + self.audit_security(full, idx) + self.audit_performance(full, idx)
            self.locate(found)
            if speed is not None:
                found += self.audit_phone(full, idx)
        found = _grouped([f for f in found if not f["kind"].startswith("business_logic_")])  # `numbers` checks the sums, and proves them again
        if (obs["signals"].get("main_status") or 200) >= 400:  # an error page has one problem: that it is an error page
            found = [f for f in found if not f["kind"].startswith(("a11y_", "seo_"))
                     and not (f["kind"] == "http_4xx_page" and self.checked_links.get(normalize_url(obs["url"]), 0) == f["params"]["status"])]
        if self.rightly_refused(obs):
            found = [f for f in found if f["kind"] != "http_4xx_page"]
        if blamed:  # the test that ran already says which data makes the server fail
            found = [f for f in found if f["kind"] != "http_5xx"]
        for f in found:
            f["evidence"].setdefault("proof", "measured")
        n = self.record_findings(found)
        if not 400 <= (status := obs["signals"].get("main_status") or 200) < 500:  # opened already: no need to ask again
            self.checked_links.setdefault(normalize_url(obs["url"]), status)
        self.absorb_links(full)
        if not self.role:
            self.check_new_links()
        return n

    passed: list[str] = []
    understanding = False

    def rightly_refused(self, obs: dict) -> bool:
        """A page that this visitor is never offered, or an entry that an earlier step of the scan has already used up."""
        status, here = obs["signals"].get("main_status"), normalize_url(obs["url"])
        if status == 403:
            return here not in self.linked.get(self.role, set())
        sent = [r["method"] for r in obs["signals"].get("requests", []) if r["type"] == "document" and normalize_url(r["url"]) == here]
        return status in (404, 409, 410) and any((self.role, m, self.template(obs["url"])) in self.took for m in sent if m not in ("GET", "HEAD"))

    def list_key(self, obs: dict) -> str:
        """Which list this is: its page, language and the filters that are on. Page number and order do not change what is in it."""
        on = sorted(f"{e['field_name'] or e['name']}={fold(e['value'] or '')}" for e in obs["elements"]
                    if e["role"] == "select" and e["options"] and e["value"] and fold(e["value"]) != fold(e["options"][0]["text"])
                    and not SORT.search(words(e)))
        on += sorted(f"{k}={v}" for k, v in parse_qsl(urlsplit(obs["url"]).query) if not re.fullmatch(r"page|p|sort|dir|order|q|query|search|s", k))
        return "|".join([self.role, self.template(obs["url"]).split("?")[0], obs.get("lang") or "", *on])  # a manager does not see everybody's drafts

    def hear(self, obs: dict) -> None:
        """Which link chooses which language?"""
        for e in obs["elements"]:
            if e["role"] == "link" and (to := flows.leads_to(e["name"])) and (e.get("href") or "").startswith(self.target.origin) and not off_limits(e, self.target):
                self.says[to] = e["href"]

    def remember(self, obs: dict) -> None:
        self.page_lang[self.role] = obs.get("lang") or ""
        self.started_at = obs["url"]
        self.closed |= oracles.closed_days(obs)
        if self.quiet:
            return
        self.hear(obs)
        self.read_rules(obs)
        if self.lab and self.agent.cases:
            self.note_book(obs)
        self.learn_row_files(obs)
        self.learn_names(obs)
        for n, (p, line) in flows.periods(obs).items():
            self.per.setdefault((flows.language_twin(obs["url"]), n), (p, line, obs.get("lang") or ""))
        if states := flows.states_of(obs):
            self.states_seen.setdefault((self.role, self.sent, (obs.get("lang") or "")[:2]), {}).update(states)
        for url, title, row, states in facts.rows_of(obs):
            if same_origin(url, self.target):
                self.entries.setdefault(self.role, {})[normalize_url(url)] = (obs["url"], title, row, states)
        for amount in outcomes.priced(obs["text"]):
            self.priced.setdefault(amount, set()).add(self.template(obs["url"]))
        self.learn_hidden(obs)
        self.promised += [p for p in oracles.promises(obs) if p not in self.promised][:5]
        self.codes += [c for c in oracles.codes(obs) if c not in self.codes][:3]
        lst = main_list(obs)
        for item, title, url in zip(lst["items"], lst["titles"], lst.get("links", [])) if lst else []:
            if url and same_origin(url, self.target) and self.row_read.get(normalize_url(url)) != self.sent:
                self.rows[normalize_url(url)], self.row_read[normalize_url(url)] = (item, title), self.sent
        if lst and not re.search(r"(^|[?&])(q|query|search|s)=[^&]", urlsplit(obs["url"]).query):
            known = self.corpus.setdefault(self.list_key(obs), [])
            known += [t for t in lst["titles"] if t not in known][: max(0, 300 - len(known))]
        pages, here = self.visited.setdefault(self.role, {}), normalize_url(obs["url"])
        loads = [r["url"] for r in obs["signals"].get("requests", []) if r["method"] == "GET" and r["type"] in ("xhr", "fetch") and r["status"] == 200]
        pages[here] = {"title": obs["title"], "text": obs["text"][:3000], "api": list(dict.fromkeys([*pages.get(here, {}).get("api", []), *loads]))[:20]}

    def map_page(self, obs: dict, place: Place | None, label: str = "") -> None:
        key = self.page_key(obs)
        n = self.nodes.setdefault(key, {"id": key, "url": obs["url"], "title": obs["title"] or key, "shot": obs.get("screenshot"),
                                        "visits": 0, "tests": 0, "problems": 0, "role": self.role})
        n["visits"] += 1
        if label:
            n["tests"] += 1
        last = getattr(self, "_at", None)
        if last and last != key and (last, key) not in self.edges and len(self.edges) < 200:
            self.edges[(last, key)] = (label or (place.came if place else ""))[:60]
        self._at = key

    def log_step(self, idx: int, kind: str, label: str, why: str, obs: dict, act: dict, new: int, began: float, t: dict | None = None, clicks: int | None = None) -> None:
        self.meter.record_step()
        sig = obs["signals"]
        self.db.add_step(self.run_id, {
            "idx": idx, "planner": "agent", "rationale": why[:500], "url": obs["url"], "status_code": sig.get("main_status"),
            "action": {"type": kind, "label": label, "value": (t or {}).get("value") or None, "role": self.role or None, "clicks": clicks},
            "outcome": {"ok": act.get("ok", True), "error": act.get("error"), "title": obs["title"], "passed_checks": self.passed if kind == "visit" else [], "calculated": oracles.right_sums(obs) or None,
                        "new_findings": new, "candidate_id": label, "kind": kind, "lang": obs.get("lang"), "dir": obs.get("dir"),
                        "mission": (t or {}).get("mission"), "signals": {k: v for k, v in sig.items() if k != "html"}},
            "screenshot": obs.get("screenshot"), "screenshot_sha256": obs.get("screenshot_sha256"),
            "started_at": began, "duration_ms": int((time.time() - began) * 1000)})

    # ---------- accounts ----------
    def sign_in(self, a: Account) -> str | None:
        """Sign in with a test account the owner gave. Returns the address reached, or None."""
        self.do("goto", value=a.login_url or self.target.url, label="sign in")
        for _ in range(3):
            obs = self.look()
            secret = next((e for e in obs["elements"] if e["type"] == "password"), None)
            if secret:
                break
            link = next((e for e in obs["elements"] if LOGIN_LINK.match(e["name"].strip()) and not off_limits(e, self.target)), None)
            if not link and self.door and obs["url"] != self.door:  # no word on the page leads there, but a closed page did
                self.do("goto", value=self.door, label="sign in")
                continue
            if not link:
                return None
            self.do("click", link)
        else:
            return None
        user = next((f for f in reversed(obs["elements"][: obs["elements"].index(secret)]) if f["role"] == "field" and f["group"] == secret["group"]), None)
        if user is None:
            return None
        self.put(user, a.username)
        self.put(secret, a.password, secret=True)
        btn = submit_of(obs, secret["group"])
        self.do("click", btn, label=btn["name"]) if btn else self.do("key", value="Enter")
        after = self.look()
        return None if any(e["type"] == "password" for e in after["elements"]) else after["url"]

    def check_sign_out(self, a: Account) -> None:
        """After signing out, the same browser must not open the account's pages any more."""
        if a.role not in self.home or self.signed_out or self.meter.remaining_seconds < 20:
            return
        self.call({"cmd": "new_session", "name": CHECK})
        landed = self.sign_in(a)
        obs = self.look()
        btn = next((e for e in obs["elements"] if SIGN_OUT.search(e["name"].strip())), None)
        if landed is None or btn is None:
            return
        self.signed_out = True  # one rule for all accounts
        idx, began = self.meter.steps + 1, time.time()
        self.role = a.role
        # `do` never signs anybody out; here it is the point, and only this extra session is meant.
        act = {"requests": [], **self.call({"cmd": "act", "op": "click", "selector": btn["selector"], "value": None, "secret": False})}
        left = self.look()
        self.log_step(idx, "click", f"sign out as {a.role}", "after signing out, the account's pages must be closed", left, act, 0, began)
        if not act.get("ok") or any(SIGN_OUT.search(e["name"].strip()) for e in left["elements"]):  # nothing on the page says that this was a sign-out
            self.call({"cmd": "use_session", "name": a.role})
            return
        self.call({"cmd": "use_session", "name": ""})
        self.do("goto", value=self.target.url, label="as a visitor")
        gate = self.call({"cmd": "fetch_as_user", "url": landed})
        shut = gate.get("ok") and (gate["status"] in (401, 403) or urlsplit(gate["url"]).path != urlsplit(landed).path)
        self.call({"cmd": "use_session", "name": CHECK})
        if shut:
            idx, began = self.meter.steps + 1, time.time()
            again, act = self.go(Place(landed))
            if (act.get("status") or 200) < 400 and urlsplit(again["url"]).path == urlsplit(landed).path and _alike(fold(obs["text"]), fold(again["text"])) \
                    and any(SIGN_OUT.search(e["name"].strip()) for e in again["elements"]):
                path = checks.path_of(landed)
                self.log_step(idx, "visit", landed, "after signing out", again, act, 1, began)
                self.report(suspect("agent_logout", "high", {"path": path}, "The page asks to sign in again.", f"{path} still opens with the data of the account."),
                            {"place": Place(landed), "type": "visit", "label": path}, idx, again, "reproduced")
        self.save_usage()

    def hidden_from(self, visitor: str, addr: str) -> dict | None:
        """An administration page that this account is not offered anywhere, yet it opens by its address."""
        if not visitor or ADMIN.search("/" + visitor) or not ADMIN.search(urlsplit(addr).path) or len(self.visited.get(visitor, {})) < 2:
            return None
        return {"decision": "must_be_blocked", "reason": f"صفحة إدارة لا تظهر في قوائم الحساب «{visitor}» لكنها تفتح بعنوانها." if self.lang == "ar"
                else f"An administration page that the menus of the account '{visitor}' do not offer opens by its address."}

    def private_to(self, owner: str, visitor: str, addr: str, text: str) -> dict | None:
        """No opinion is needed when the page names the other account, the visitor's own pages of this kind name the
        visitor, and nothing the visitor was shown links to it."""
        names = {a.role: fold(a.username) for a in self.accounts}
        theirs, mine, kind = names.get(owner, ""), names.get(visitor, ""), self.template(addr)
        if len(theirs) < 5 or len(mine) < 5 or theirs not in fold(text) or mine in fold(text):
            return None
        if not any(self.template(u) == kind and mine in fold(p["text"]) and theirs not in fold(p["text"]) for u, p in self.visited.get(visitor, {}).items()):
            return None
        return {"decision": "must_be_blocked", "reason": f"الصفحة تعرض بيانات الحساب «{owner}» لحساب آخر." if self.lang == "ar" else f"The page shows the data of the account '{owner}' to another account."}

    def not_offered(self, owner: str, visitor: str, addr: str) -> dict | None:
        """The page that links to this form offers it to its owner. The visitor sees the same page without the link."""
        if not EDITS.search(urlsplit(addr).path):
            return None
        page = next((p for (role, p), links in self.listed.items() if role == owner and addr in links and p != addr), None)
        got = self.call({"cmd": "fetch_as_user", "url": page}) if page else {}
        if not got.get("ok") or got["status"] != 200 or urlsplit(got["url"]).path != urlsplit(page).path or addr in {normalize_url(u) for u in got.get("links", [])}:
            return None
        where = checks.path_of(page)
        return {"decision": "must_be_blocked", "reason": f"صفحة {where} لا تعرض هذا الرابط لهذا الحساب، لكنه يفتح بعنوانه." if self.lang == "ar"
                else f"The page {where} does not offer this to the account, yet it opens by its address."}

    def for_anyone(self, visitor: str, addr: str) -> bool:
        """A public page of a kind that visitors read without an account, such as one more vacancy."""
        kind = self.template(addr)
        if kind == urlsplit(addr).path or not any(self.template(u) == kind for u in [*self.visited.get("", {}), *self.linked.get("", set())]):
            return False
        self.call({"cmd": "use_session", "name": ""})
        got = self.call({"cmd": "fetch_as_user", "url": addr})
        self.call({"cmd": "use_session", "name": visitor})
        return bool(got.get("ok")) and got["status"] == 200 and urlsplit(got["url"]).path == urlsplit(addr).path

    def listed_apart(self, owner: str, visitor: str, addr: str) -> dict | None:
        """One page, such as "My orders", lists this entry for its owner and only other entries for the visitor."""
        kind = self.template(addr)
        if kind == urlsplit(addr).path:  # an address without a number or name in it is no entry
            return None
        for (role, page), links in self.listed.items():
            theirs = {u for u in links if self.template(u) == kind}
            mine = {u for u in self.listed.get((visitor, page), set()) if self.template(u) == kind}
            if role == owner and addr in theirs and mine and not mine & theirs:
                # The lists were read at different times, and the entry may be newer than the visitor's: read them again.
                now = [self.call({"cmd": "fetch_as_user", "url": p}) for (r, p), had in list(self.listed.items()) if r == visitor and any(self.template(u) == kind for u in had)][:6]
                if any(addr in {normalize_url(u) for u in g.get("links", [])} for g in now):
                    return None
                where = checks.path_of(page)
                return {"decision": "must_be_blocked", "reason": f"صفحة {where} تعرض هذا السجل للحساب «{owner}» فقط." if self.lang == "ar"
                        else f"The page {where} lists this entry for the account '{owner}' only."}
        return None

    def check_files(self) -> None:
        """The files this visitor's pages offer: do they exist, is a table intact, and are they as private as their page?"""
        mine, seen, open_ = self.files.get(self.role, {}), set(), []
        for url, (name, page) in list(mine.items()):
            kind = urlsplit(url).path
            if kind in seen or len(seen) >= 40 or self.meter.remaining_seconds <= 0:
                continue
            seen.add(kind)
            self.checkpoint()
            got = self.call({"cmd": "fetch_file", "url": url})
            if not got.get("ok"):
                continue
            path = checks.path_of(url)
            if got["status"] >= 400:
                again = self.call({"cmd": "fetch_file", "url": url})
                if again.get("status") == got["status"] and self.checked_links.get(url) != got["status"]:
                    self.report_file(suspect("agent_file_broken", "medium", {"label": name, "path": path, "status": got["status"]}, "The link gives the file it names.",
                                             f"HTTP {got['status']}.", name), page, path)
                continue
            if got.get("size") == 0 and got["complete"] and got["status"] == 200:
                self.report_file(suspect("agent_file_empty", "medium", {"label": name, "path": path}, "The link gives the file it names.", "The file has 0 bytes.", name), page, path)
                continue
            if urlsplit(got["url"]).path != kind or not got["text"]:
                continue
            if "csv" in got["type"] or kind.lower().endswith(".csv"):
                if odd := oracles.check_table_file(got["text"], got["complete"]):
                    line, want, found = odd
                    self.report_file(suspect("agent_table_file", "medium", {"path": path, "line": line, "want": want, "found": found, "label": name},
                                             f"Every row of the export has {want} columns.", f"Line {line} has {found}."), page, path)
            # Only tables of records: a text that anybody may read is often linked from a page for members.
            if self.role and got["text"].count("\n") >= 3 and ("csv" in got["type"] or "json" in got["type"] or oracles.EMAIL.search(got["text"])):
                open_.append((url, name, page, path, got["text"][:20000]))
            if ("csv" in got["type"] or kind.lower().endswith(".csv")) and got["complete"] and (few := self.shorter(name, page, got["text"])):
                self.report_file(suspect("agent_file_incomplete", "medium", {"path": path, "rows": few[0], "count": few[1], "label": name}, f"The file has the {few[1]} entries of its page.", f"It has {few[0]}."), page, path)
        self.check_row_files()
        self.tables[self.role] = open_
        if not open_:
            return
        role = self.role
        self.call({"cmd": "use_session", "name": ""})
        self.do("goto", value=self.home.get("", self.target.url), label="check files as a visitor")
        shown = []
        for url, name, page, path, text in open_:
            gate = self.call({"cmd": "fetch_as_user", "url": page})
            shut = gate.get("ok") and (gate["status"] in (401, 403) or urlsplit(gate["url"]).path != urlsplit(page).path)
            got = self.call({"cmd": "fetch_file", "url": url}) if shut else {}
            if got.get("status") == 200 and got["text"][:20000] == text:
                shown.append((name, page, path, text.count("\n")))
        self.call({"cmd": "use_session", "name": role})
        for name, page, path, rows in shown:
            self.report_file(suspect("agent_file_open", "high", {"path": path, "rows": rows, "label": name}, "The export asks to sign in, as its page does.",
                                     f"HTTP 200 with {rows} rows for a visitor who is not signed in."), page, path)

    def check_files_apart(self, owner: str, visitor: str) -> None:
        """The page with the export is closed to the other account. Is the export? (The session in use is the visitor's.)"""
        for url, name, page, path, text in self.tables.get(owner, [])[:6]:
            if url in self.files.get(visitor, {}) or path in self.shared_files:
                continue
            gate = self.call({"cmd": "fetch_as_user", "url": page})
            if not gate.get("ok") or not (gate["status"] in (401, 403, 404) or urlsplit(gate["url"]).path != urlsplit(page).path):
                continue
            got = self.call({"cmd": "fetch_file", "url": url})
            if got.get("status") == 200 and got["text"][:20000] == text:
                self.shared_files.add(path)
                self.report_file(suspect("agent_file_role", "high", {"path": path, "rows": text.count("\n"), "label": name, "visitor": visitor, "owner": owner, "page": checks.path_of(page)},
                                         "The export is refused, as its page is.", f"HTTP 200 with {text.count(chr(10))} rows for '{visitor}'."), page, path)

    def report_file(self, s: dict, page: str, path: str) -> None:
        once = (s["kind"], re.sub(r"\d+", "#", path))
        if once in self.told_files:
            return
        self.told_files.add(once)
        idx, began = self.meter.steps + 1, time.time()
        obs, act = self.go(Place(page))
        if s["kind"] == "agent_file_broken" and not any(fold(s["params"]["label"]) in fold(e["name"]) for e in obs["elements"]):
            self.told_files.discard(once)  # the page took the link back: what it belonged to was cancelled since
            return
        s["quote"] = s["params"]["label"]
        self.log_step(idx, "file", path, "a file that this page offers", obs, act, 1, began)
        self.report(s, {"place": Place(page), "type": "file", "label": f"open \"{s['params']['label']}\""}, idx, obs, "reproduced")
        self.save_usage()

    def check_access(self) -> None:
        """Open what one account can see as each of the others, by address only. Reading, never changing."""
        roles = [r for r in self.visited if r and self.visited[r]]
        asked: set[tuple] = set()
        proven: set[str] = set()
        public = {*self.linked.get("", set()), *self.visited.get("", {})}  # what anyone sees without an account
        for owner in roles:
            for visitor in [*[r for r in roles if r != owner], ""]:
                self.call({"cmd": "use_session", "name": visitor})
                self.do("goto", value=self.home.get(visitor, self.target.url), label=f"check access as {visitor or 'a visitor'}")
                if visitor:
                    self.check_files_apart(owner, visitor)
                own = {self.template(u) for u in [*self.visited.get(visitor, {}), *self.linked.get(visitor, set())]}
                for url, page in list(self.visited[owner].items()):
                    if url in public or url in self.linked.get(visitor, set()) or url in self.visited.get(visitor, {}):
                        continue
                    for addr, seen in [(url, page["text"]), *[(u, "") for u in page["api"]]]:
                        if (visitor, self.template(addr)) in asked or len(asked) > 40:
                            continue
                        got = self.call({"cmd": "fetch_as_user", "url": addr})
                        if not got.get("ok") or got["status"] != 200 or urlsplit(got["url"]).path != urlsplit(addr).path or len(got["text"]) < 20:
                            continue
                        if seen and not _alike(fold(seen), fold(got["text"])):
                            continue
                        text = got["text"]
                        if seen and len(set(fold(text).split())) < 0.6 * len(set(fold(seen).split())):
                            # Less than the owner saw: an application that fills its page later, or says "no access" there. Look at it.
                            shown, _ = self.go(Place(addr))
                            text = shown["text"]
                            if urlsplit(shown["url"]).path != urlsplit(addr).path or not _covers(fold(seen), fold(text)):
                                continue
                        asked.add((visitor, self.template(addr)))
                        if self.for_anyone(visitor, addr):
                            continue
                        ans = self.private_to(owner, visitor, addr, text) or self.listed_apart(owner, visitor, addr) or self.hidden_from(visitor, addr) or self.not_offered(owner, visitor, addr) or self.recall("access", owner, visitor, self.template(addr), text=text)
                        if ans is None and self.template(addr) in own:
                            continue  # both use this kind of page: only the other's own data, found by calculation, is a leak
                        if ans is None:
                            ans = self.think("review", brain.access(page["title"], addr, text, owner, visitor or "a visitor who is not signed in"), brain.ACCESS, max_tokens=160)
                            if ans:
                                self.memory.keep("access", ans, owner, visitor, self.template(addr), text=text)
                        if not ans or ans["decision"] != "must_be_blocked":
                            continue
                        kind = "agent_idor" if self.template(addr) in own else "agent_access"
                        if kind == "agent_idor" and self.template(addr) in proven:  # the same hole, seen from the other account
                            continue
                        proven.add(self.template(addr))
                        path = checks.path_of(addr)
                        self.role = visitor
                        idx = self.meter.steps + 1
                        self.do("goto", value=addr, label=addr)
                        obs = self.look()
                        self.log_step(idx, "access", f"open {path} as {visitor or 'a visitor'}", ans["reason"], obs, {"ok": True}, 1, time.time())
                        self.report(suspect(kind, "high", {"visitor": visitor or "visitor", "owner": owner, "path": path},
                                            "The site answers 403 or asks to sign in.", f"HTTP 200 with the page's content. {ans['reason']}"),
                                    {"place": Place(addr), "type": "visit", "label": path}, idx, obs, "reproduced")
                        self.save_usage()


def _grouped(found: list[dict]) -> list[dict]:
    """Ten pictures without a description on one kind of page are one problem to fix, not ten."""
    out, first = [], {}
    for f in found:
        if f["kind"] == "js_error":  # one faulty script on ten product pages
            out.append({**f, "fingerprint": checks.fingerprint("js_error", f["detail"])})
        elif f["kind"] == "http_5xx":  # one address failing with many values
            out.append({**f, "fingerprint": checks.fingerprint("http_5xx", urlsplit(template(f.get("url") or "")).path)})
        elif f["kind"] == "content_leak":  # one text that is missing, on every quiz
            out.append({**f, "fingerprint": checks.fingerprint(f["kind"], f["params"].get("text"))})
        elif f["kind"] == "form_no_csrf":  # one setting of the framework
            out.append({**f, "fingerprint": checks.fingerprint(f["kind"], f["severity"])})
        elif not f["kind"].startswith("a11y_"):
            out.append(f)
        elif f["kind"] in ("a11y_rule", "a11y_focus_hidden", "a11y_keyboard_trap", "a11y_mouse_only"):
            out.append(f)  # one for the whole site or page already
        elif (k := (f["kind"], "") if f["kind"] == "a11y_img_alt" else (f["kind"], f"{f['params']['fg']} {f['params']['bg']}" if "fg" in f["params"] else re.sub(r"\d+", "#", f["detail"]))) in first:
            first[k]["evidence"].setdefault("more", []).append(str(f["evidence"].get("selector") or f["detail"])[:160])
        else:
            first[k] = {**f, "evidence": dict(f["evidence"]), "fingerprint": checks.fingerprint(*k)}
            out.append(first[k])
    return out


def once(url: str) -> bool:
    """The address names one time, seat or room."""
    return bool(oracles.SLOT.search(url) or TAKEN_ONCE.search(urlsplit(url).query))


def asks_for_a_page(act: dict) -> bool:
    """The form only opened a page with its choices in the address, as filters do: nothing was to be saved."""
    sent = act.get("requests", [])
    return any(r.get("type") == "document" for r in sent) and all(r["method"] in ("GET", "HEAD", "OPTIONS") for r in sent)


def _portless(text: str, origin: str) -> str:
    return text.replace(origin, "")


def _slim(e: dict) -> dict:
    return {k: e[k] for k in ("selector", "role", "name")}


def _posted(act: dict) -> bool:
    """The page shown is the answer to something that was sent, not to a visit."""
    return any(r["method"] not in ("GET", "HEAD") and r.get("type") == "document" for r in act.get("requests", []))


def _word(corpus: list[str]) -> str:
    ws = [w for t in corpus for w in re.findall(r"[^\W\d_]{4,}", t)]
    return ws[0] if ws else "test"


def _covers(seen: str, now: str) -> bool:
    """The page as it is shown has most of what the other account saw, not only the same menu."""
    x = set(seen.split())
    return len(x & set(now.split())) >= 0.6 * max(1, len(x))


def _alike(a: str, b: str) -> bool:
    x, y = set(a.split()), set(b.split())
    return len(x & y) >= 0.6 * max(1, min(len(x), len(y)))
