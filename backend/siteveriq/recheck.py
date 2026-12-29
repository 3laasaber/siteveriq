"""Is one problem really gone? The page it was seen on is opened again and the check that found it runs again.

The answer is "closed", "still" or "unclear". "Closed" is a promise to the customer, so it is given only when the same check
ran on the same page, twice, and found nothing; everything else that is not a clear "still" is "unclear", with the reason.
Problems that only a test can show (a wrong total, another customer's order) need a new scan: `page_of` returns None for them.
"""

from __future__ import annotations

import time
from urllib.parse import urlsplit

from . import checks
from .messages import engine_of
from .not_run import PLAIN_EVENTS
from .orchestrator import RunContext
from .scope import normalize_url

PLANNER = "recheck"
STEPS, SECONDS = 2, 120
# Answers of the server that do not depend on what a visitor did before.
OF_THE_SERVER = {"headers", "csp", "cors", "tls"}
# Which failed check leaves which kind of problem open.
CONCERNS = {"tls": "security", "paths": "security", "robots": "security", "sitemap": "security", "security_page": "security",
            "quality_page": "functional", "axe_page": "functional", "keyboard_page": "functional", "phone_page": "functional", "performance_page": "performance"}


def _plain_visit(step: dict) -> bool:
    """The page was only opened: nothing clicked, nothing sent, nobody signed in."""
    a = step["action"]
    if step["planner"] == "agent":
        return a.get("type") == "visit" and a.get("clicks") == 0 and not a.get("role")
    return a.get("type") == "goto"


def page_of(finding: dict, steps: list[dict], lab: bool) -> str | None:
    """The page to open again, or None when opening a page cannot answer the question."""
    kind, ev = finding["kind"], finding["evidence"]
    if kind.startswith(("agent_", "business_logic_", "form_submit", "form_required")):
        return None
    step = next((s for s in steps if s["idx"] == finding["step_idx"]), None)
    if ev.get("category") not in OF_THE_SERVER:
        before = [s for s in steps if finding["step_idx"] is None or s["idx"] <= finding["step_idx"]]
        # On a live site a scan only reads. On a local copy, what it did before (a full basket) can be what showed the problem.
        if step is not None and not _plain_visit(step) or lab and not all(_plain_visit(s) for s in before):
            return None
    if kind == "broken_link":
        return ev.get("found_on")
    return step["url"] if step else None


class Recheck(RunContext):
    """Opens one page twice and compares what the checks find with one earlier finding. Records no findings of its own."""

    def __init__(self, *args, finding: dict, **kw):
        super().__init__(*args, **kw)
        self.finding = finding
        self.failed: set[str] = set()
        self.cookies: set[str] = set()

    def event(self, level: str, message: str, **data) -> None:
        if check := data.get("check") or PLAIN_EVENTS.get(message):
            self.failed.add(CONCERNS.get(check, check))
        super().event(level, message, **data)

    def call(self, msg: dict, cap: float | None = None) -> dict:
        res = super().call(msg, cap)
        if msg["cmd"] == "security_scan" and res.get("ok"):
            self.cookies |= {c.get("name", "") for c in res["security"].get("cookies", [])}
        return res

    def prepare(self) -> None:
        pass  # nothing is planned

    def drive(self) -> str:
        verdict, reason = "unclear", "time"
        for _ in range(STEPS):
            self.checkpoint()
            if self.meter.exhausted_reason():
                verdict, reason = "unclear", "time"
                break
            verdict, reason = self.link() if self.finding["kind"] == "broken_link" else self.page()
            self.save_usage()
            if verdict != "closed":
                break
        self.usage["recheck"] = {"verdict": verdict, "reason": reason}
        return "tested_what_was_planned"

    def open(self) -> tuple[dict, str | None]:
        """The page, and why it is not the page that was asked for."""
        began, idx = time.time(), self.meter.steps + 1
        obs = self.call({"cmd": "goto", "url": self.target.url}).get("observation") or {}
        self.meter.record_step()
        self.usage["pages_observed"] += bool(obs)
        sig = obs.get("signals") or {}
        self.last_obs = obs
        self.db.add_step(self.run_id, {
            "idx": idx, "action": {"type": "goto", "url": self.target.url}, "planner": PLANNER, "rationale": "Open the page again.",
            "outcome": {"ok": bool(obs), "error": obs.get("observe_error")}, "url": obs.get("url"), "status_code": sig.get("main_status"),
            "screenshot": obs.get("screenshot"), "screenshot_sha256": obs.get("screenshot_sha256"),
            "started_at": began, "duration_ms": int((time.time() - began) * 1000)})
        if not obs or "observe_error" in obs or not sig.get("main_status"):
            return obs, "not_opened"
        if urlsplit(obs["url"]).path != urlsplit(self.target.url).path:
            return obs, "other_page"
        return obs, "page_error" if sig["main_status"] >= 400 else None

    def link(self) -> tuple[str, str]:
        url = self.finding["url"]
        obs, wrong = self.open()
        results = self.call({"cmd": "check_links", "urls": [url]}).get("results") or [{}]
        status = results[0].get("status")
        if status and status < 400:
            return "closed", "link_works"
        if wrong:
            return "unclear", wrong
        if url not in {normalize_url(a["href"]) for a in obs.get("links", [])}:
            return "closed", "link_removed"
        return ("still", "seen_again") if status else ("unclear", "no_answer")

    def page(self) -> tuple[str, str]:
        from .agent.runner import _grouped  # an autonomous scan names some problems once for the whole site
        f, idx = self.finding, self.meter.steps + 1
        # Every opening is a measurement of its own.
        for seen in (self.audited, self.security_audited, self.performance_audited, self.paths_probed_origins, self.tls_checked_hosts):
            seen.clear()
        obs, wrong = self.open()
        found, _passed = checks.analyze_page(obs, idx, is_form_submit=False) if obs else ([], [])
        audited, speed = self.audit_page(obs, idx)
        found += audited + self.audit_security(obs, idx) + self.audit_performance(obs, idx)
        if speed is not None:
            found += self.audit_phone(obs, idx)
        names = {g["fingerprint"] for g in _grouped([dict(x, params=x.get("params") or {}) for x in found]) if "fingerprint" in g}
        names |= {checks.with_fingerprint(x)["fingerprint"] for x in found}
        if f["fingerprint"] in names:
            return "still", "seen_again"
        if wrong and not (wrong == "other_page" and f["kind"].startswith("http_") and obs["signals"]["main_status"] < 400):
            return "unclear", wrong
        rule = lambda x: (x["kind"], (x.get("params") or {}).get("rule"))  # noqa: E731
        if any(rule(x) == rule(f) for x in found):
            return "unclear", "similar"
        if engine_of(f["kind"]) in self.failed or not wrong and self.usage["pages_audited"] < self.meter.steps:
            return "unclear", "check_failed"
        if f["evidence"].get("category") == "cookies" and f["evidence"].get("cookie") not in self.cookies:
            return "unclear", "no_cookie"
        return "closed", "not_seen"
