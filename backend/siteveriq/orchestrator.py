"""Run loop: observe -> derive candidates -> plan -> act -> check, under hard limits.

Limits enforced here (never in a prompt): max steps, wall-clock deadline
(every worker command gets at most the remaining time and the worker process
is killed when it is exceeded), metered AI spend, cancellation between and
during steps, scope and destructive-action filtering.
"""

from __future__ import annotations

import re
import shutil
import time
import traceback
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from . import checks, checks_audit, ledger, not_run, performance_checks, search_checks, security_checks, security_probes
from .budget import BudgetLimits, BudgetMeter
from .config import Settings
from .db import Database
from .live import LiveRun, PauseTooLong
from .machine import held_by
from .messages import localized
from .planner import AnthropicPlanner, HeuristicPlanner, PlanState, build_candidates
from .scope import Target, looks_destructive, normalize_url, same_origin
from .sources import contract_result
from .worker_client import WorkerError, WorkerProcess, WorkerTimeout

INIT_TIMEOUT_S = 60.0
MAX_LOOKED = 300  # pages whose checks are listed one by one
FILE_LINK = re.compile(r"\.(?:pdf|zip|docx?|xlsx?|pptx?|csv|png|jpe?g|gif|webp|svg|mp[34]|webm|ico|css|js|json|xml|txt)$", re.I)
KEYBOARD_PAGES = 8


def form_name(form: dict) -> str:
    return ((form.get("submit") or {}).get("text") or "").strip() or ", ".join(f.get("label") or f.get("name") or "" for f in form.get("fields", [])[:3])


def tidy(spot: dict) -> dict:
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in spot.items()}


def seen_on(obs: dict) -> dict:
    """What stands on a page, for the description of the site and to know which checks had anything to look at."""
    fields = [f for form in obs.get("forms", []) for f in form.get("fields", []) if f.get("visible", True)]
    kinds = []
    for form in obs.get("forms", []):
        types = {f["type"] for f in form.get("fields", []) if f.get("visible", True)}
        words = " ".join([form.get("text", ""), form.get("action") or "", (form.get("submit") or {}).get("text", "")])
        kinds.append("sign_in" if "password" in types else "search" if "search" in types or re.search(r"search|بحث|ابحث", words, re.I)
                     else "cart" if re.search(r"cart|basket|سلة|عربة", words, re.I) else "checkout" if re.search(r"checkout|order|payment|طلب|الدفع", words, re.I)
                     else "contact" if "textarea" in {f["tag"] for f in form.get("fields", [])} else "form")
    return {"fields": len(fields), "no_alt": len(obs.get("imagesMissingAlt", [])), "forms": sorted(set(kinds)), "tables": len(obs.get("tables", [])),
            "title": obs.get("title", "")[:200], "lang": obs.get("lang", ""), "dir": obs.get("dir", ""), "headings": [h["text"] for h in obs.get("headings", [])[:4]]}


class Revoked(Exception):
    """The organization no longer holds a valid ownership proof for the target."""


class Cancelled(Exception):
    pass


class RunContext:
    seen_with: dict = {}  # the browser and its window, as the worker reports them
    def __init__(self, run_id: str, target: Target, limits: BudgetLimits, planner_name: str,
                 settings: Settings, db: Database, ai_client=None):
        self.run_id = run_id
        self.target = target
        self.settings = settings
        self.db = db
        self.meter = BudgetMeter(limits)
        self.state = PlanState()
        self.planner_name = planner_name
        self.ai_client = ai_client
        self.told_use_at = 0.0
        self.blank = False  # a new browser session that has not opened a page yet
        self.artifact_dir = settings.data_dir / "artifacts" / run_id
        # Returns None while the run is still authorized, else the reason it is not (set by the API).
        self.authorize: Callable[[], str | None] | None = None
        self.revoked_reason: str | None = None
        self.org_id: str | None = None
        self.usage = {
            "steps": 0, "pages_observed": 0, "links_checked": 0, "browser_seconds": 0.0,
            "ai_calls": 0, "ai_input_tokens": 0, "ai_output_tokens": 0, "ai_cost_usd": 0.0,
            "ai_fallbacks": 0, "artifact_bytes": 0, "blocked_requests": 0, "worker_rss_kb": None,
            "pages_audited": 0, "browser_restarts": 0,
        }
        self.links: dict[str, str] = {}  # safe in-scope link -> page where first found
        self.checked_links: dict[str, int | None] = {}
        self.ledger = ledger.Ledger()
        self.recent: list[dict] = []
        self.audited: set[str] = set()  # paths whose quality was already checked in this run
        self.security_audited: set[str] = set()  # paths whose security was already checked
        self.paths_probed_origins: set[str] = set()  # origins where sensitive paths were probed
        self.tls_checked_hosts: set[str] = set()  # hostnames where TLS was analyzed
        self.performance_audited: set[str] = set()  # paths whose performance was checked
        self.worker: WorkerProcess | None = None
        self.live = LiveRun(run_id, self.artifact_dir, settings.max_pause_s)
        self.lab = target.private_allowed  # a local copy approved by the operator; only there may a scan change anything
        self.looked: dict[tuple[str, str], dict] = {}  # (role, path) -> which groups of checks really ran there, and facts about the page
        self.api_calls: list[dict] = []
        self.site_ran: set[str] = set()  # the same for checks of the whole site: tls, paths, robots, sitemap
        self.role = getattr(self, "role", "")  # the test account that is signed in; "" for a visitor
        self.seen_with: dict = {}
        self.sources: dict = {}  # what the customer connected (sources.py), as it was when the scan began
        self.person_used_browser = False  # set when someone took over: the page may not be what was last seen

    # helpers
    def event(self, level: str, message: str, **data) -> None:
        self.db.add_event(self.run_id, level, message, data)

    def did(self, obs: dict, group: str, **facts) -> None:
        """A group of checks ran to its end on this page. Only what is noted here can count as passed in the report."""
        path = checks.path_of(obs.get("url", ""))
        if not obs.get("url", "").startswith("http") or len(self.looked) >= MAX_LOOKED and ((self.role, path) not in self.looked):
            return
        page = self.looked.setdefault((self.role, path), {"url": obs["url"], "role": self.role, "step": self.meter.steps or None, "ran": [], "facts": {}})
        if group not in page["ran"]:
            page["ran"].append(group)
        page["facts"] |= facts

    def kill_worker(self) -> None:
        if self.worker is not None:
            self.worker.kill()

    def revoke(self, reason: str) -> None:
        """Stop now: ownership was removed or expired. Kills the worker even mid-command."""
        self.revoked_reason = reason
        self.kill_worker()

    def check_cancel(self) -> None:
        if self.db.cancel_requested(self.run_id):
            raise Cancelled()
        if self.revoked_reason is None and self.authorize is not None:
            self.revoked_reason = self.authorize()
        if self.revoked_reason is not None:
            raise Revoked(self.revoked_reason)

    def checkpoint(self) -> None:
        """Between actions: stop, or wait while the run is paused or a person controls the browser."""
        self.check_cancel()
        self.tell_use()
        if self.live.held() and not self.blank:  # a new session has no page yet: a person would be handed a white window
            held, used = self.live.hold(self._person_input, self.check_cancel, self._no_time_left)
            self.meter.held_s += held
            self.event("info", "Scan continued after a pause.", seconds=round(held, 1), person_used_browser=used)
            if used:
                self.after_person()

    def tell_use(self) -> None:
        """What the scan uses right now, for whoever is watching."""
        if (now := time.monotonic()) - self.told_use_at < 3:
            return
        self.told_use_at = now
        self.live.publish("use", calls=self.usage["ai_calls"], tokens=self.usage["ai_input_tokens"] + self.usage["ai_output_tokens"], cost_usd=round(self.meter.ai_spent_usd, 6),
                          memory_mb=held_by(self.worker.pid) if self.worker else None)

    def after_person(self) -> None:
        """A person used the browser: what was known about the open page may no longer be true."""
        self.person_used_browser = True

    def back_to_work(self) -> tuple[dict, dict]:
        """The step after a person used the browser: open the page again that the scan was on. Its forms wait there."""
        self.person_used_browser = False
        self.state.state_version += 1  # they may have filled the cart or sent a form
        url = normalize_url((self.last_obs or {}).get("url") or self.target.url)
        self.state.visits[url] = self.state.visits.get(url, 1) - 1  # the same visit, continued
        return ({"type": "goto", "url": url},
                {"planner": "heuristic", "rationale": "A person used the browser. Back to the page that was open before.", "candidate_id": f"return:{url}", "kind": "visit"})

    def skip_unsent(self, blocked: list[dict]) -> None:
        for b in blocked:
            entry = {"url": b["url"][:200], "reason": f"live website: {b.get('method')} request not sent"}
            if b.get("layer") == "read_only" and entry not in self.state.skipped and len(self.state.skipped) < 50:
                self.state.skipped.append(entry)

    def _no_time_left(self, free: float) -> bool:
        return self.meter.elapsed - free >= self.meter.limits.max_seconds

    def _person_input(self, e: dict) -> None:
        assert self.worker
        if e["kind"] != "tick":  # an idle worker keeps painting by itself
            self.worker.call({"cmd": "user_input", **e}, 15.0)

    def remaining(self, cap: float) -> float:
        return max(0.5, min(cap, self.meter.remaining_seconds))

    def call(self, msg: dict, cap: float | None = None) -> dict:
        assert self.worker
        if msg["cmd"] in ("new_session", "use_session", "act"):
            self.blank = msg["cmd"] == "new_session"
        return self.worker.call(msg, self.remaining(cap or self.settings.command_timeout_s))

    def record_findings(self, items: list[dict]) -> int:
        """Every finding says when it was seen, in which browser, and at which window size."""
        new = 0
        for f in items:
            f = checks.with_fingerprint(f)
            phone = (f["evidence"].get("spot") or {}).get("device") == "phone"
            size = self.seen_with.get("phone" if phone else "viewport") or {}
            f["evidence"]["found"] = {"at": round(time.time(), 3), "browser": self.seen_with.get("browser"), "viewport": [size.get("width"), size.get("height")]}
            if self.db.upsert_finding(self.run_id, f):
                new += 1
                self.live.publish("finding", fingerprint=f["fingerprint"], severity=f["severity"], kind=f["kind"],
                                  text=localized(f) or {"en": {"title": f["title"], "detail": f["detail"]}},
                                  step=f.get("step_idx"))
        return new

    def absorb_links(self, obs: dict) -> None:
        page = normalize_url(obs.get("url", ""))
        for link in obs.get("links", []):
            url = normalize_url(link["href"])
            if not same_origin(url, self.target):
                continue
            if looks_destructive(url, link.get("text", "")):
                if url not in self.links and not any(s.get("url") == url for s in self.state.skipped):
                    self.state.skipped.append({"url": url, "reason": "destructive-looking link not followed"})
                continue
            self.links.setdefault(url, page)

    def check_new_links(self) -> None:
        budget = self.settings.max_links_checked - len(self.checked_links)
        todo = [u for u in self.links if u not in self.checked_links][: max(0, budget)]
        if not todo:
            return
        res = self.call({"cmd": "check_links", "urls": todo})
        for r in res.get("results", []):
            self.checked_links[r["url"]] = r.get("status")
        self.usage["links_checked"] = len(self.checked_links)
        found = checks.analyze_links(res.get("results", []), self.links)
        # These links were first seen on the page that is open now, so the step can show where each one is.
        here = {}
        for link in (self.last_obs or {}).get("links", []):
            here.setdefault(normalize_url(link["href"]), link["selector"])
        for f in found:
            if f["url"] in here:
                f["step_idx"] = self.meter.steps or None
                f["evidence"]["selector"] = here[f["url"]]
                f["evidence"]["screenshot"] = (self.last_obs or {}).get("screenshot")
        self.locate(found)
        self.record_findings(found)

    def locate(self, found: list[dict]) -> None:
        """Attach `spot` (which screenshot, and where on it) to findings that point at an element."""
        todo, targets = [], []
        for f in found:
            ev = f["evidence"]
            sel = ev.get("selector") or ev.get("table")
            src = (ev.get("resource") or {}).get("url")
            form = ev.get("form_index")
            if "spot" in ev or not (sel or src or form is not None):
                continue
            todo.append(f)
            targets.append({"selector": sel} if sel else {"src": src} if src else {"form": form})
        if not targets:
            return
        res = self.call({"cmd": "locate", "targets": targets, "shot": (self.last_obs or {}).get("screenshot")})
        for f, spot in zip(todo, res.get("spots", [])):
            if spot:
                f["evidence"]["spot"] = tidy(spot)

    def audit_page(self, obs: dict, idx: int) -> tuple[list[dict], dict | None]:
        """Quality checks, once per page of the site (a page seen again in another state is not re-audited)."""
        status = (obs.get("signals") or {}).get("main_status")
        path = checks.path_of(obs.get("url", ""))
        if "observe_error" in obs or not obs.get("url", "").startswith("http") or (status or 200) >= 400 \
                or path in self.audited or self.meter.remaining_seconds < 5:
            return [], None
        self.audited.add(path)
        res = self.call({"cmd": "audit"})
        if not res.get("ok"):
            self.event("warning", "Page quality checks did not run on this page.", url=obs.get("url"), error=res.get("error"))
            return [], None
        self.usage["pages_audited"] += 1
        self.did(obs, "quality", search=res["audit"].get("search"), description=(res["audit"].get("description") or "")[:400], speed=res["audit"].get("speed"))
        if error := (res["audit"].get("axe") or {}).get("error"):
            self.event("warning", "The accessibility rules of axe-core did not run on this page.", check="axe_page", url=obs.get("url"), error=error)
        else:
            self.did(obs, "axe")
        found = checks_audit.analyze_audit(res["audit"], obs, idx)
        return found + self.audit_keyboard(obs, idx), res["audit"].get("speed")

    def audit_keyboard(self, obs: dict, idx: int) -> list[dict]:
        """The first pages without a mouse. More of them would show the same menu and the same style again."""
        if self.usage["pages_audited"] > KEYBOARD_PAGES or self.meter.remaining_seconds < 20:
            return []
        res = self.call({"cmd": "keyboard"})
        if not res.get("ok"):
            self.event("warning", "The keyboard check did not run on this page.", check="keyboard_page", url=obs.get("url"), error=res.get("error"))
            return []
        self.did(obs, "keyboard")
        return checks_audit.analyze_keyboard(res["keyboard"], obs, idx)

    def audit_security(self, obs: dict, idx: int) -> list[dict]:
        """Security checks, once per unique path."""
        status = (obs.get("signals") or {}).get("main_status")
        path = checks.path_of(obs.get("url", ""))
        if "observe_error" in obs or not obs.get("url", "").startswith("http") or (status or 200) >= 400 \
                or path in self.security_audited:
            return []
        self.security_audited.add(path)
        if self.meter.remaining_seconds < 5:
            not_run.record(self, "security_page", "time", [obs["url"]])
            return []
        res = self.call({"cmd": "security_scan"})
        if not res.get("ok"):
            not_run.record(self, "security_page", "failed", [obs["url"]], res.get("error"))
            return []
        sec = res["security"]
        findings: list[dict] = []
        # Analyze response headers captured during navigation
        resp_headers = (obs.get("signals") or {}).get("response_headers") or {}
        if resp_headers:  # none are known when a script changed the page without a new navigation
            self.did(obs, "headers")
            if not resp_headers.get("content-security-policy") and (in_page := security_checks.policy_in_page((obs.get("signals") or {}).get("html", ""))):
                resp_headers = {**resp_headers, "content-security-policy": in_page}
            findings += security_checks.analyze_security_headers(resp_headers, obs.get("url", ""))
        # CSP directive-level analysis
        csp_value = resp_headers.get("content-security-policy", resp_headers.get("Content-Security-Policy", ""))
        if csp_value:
            findings += [f for f in security_checks.analyze_csp_directives(csp_value, obs.get("url", ""))
                         if f["kind"] != "csp_no_frame_ancestors" or not resp_headers.get("x-frame-options")]  # either of them keeps other sites from framing it
        # CORS misconfiguration analysis
        findings += security_checks.analyze_cors(resp_headers, obs.get("url", ""))
        # Cookie analysis
        findings += security_checks.analyze_cookies(sec.get("cookies", []), obs.get("url", ""))
        # Cookie scope analysis
        findings += security_checks.analyze_cookie_scope(sec.get("cookies", []), obs.get("url", ""))
        # Mixed content
        findings += security_checks.analyze_mixed_content(obs.get("url", ""), sec.get("resources", []))
        # Subresource integrity
        findings += security_checks.analyze_sri(sec.get("resources", []), obs.get("url", ""))
        # Form security
        findings += security_checks.analyze_form_security(sec.get("forms", []), obs.get("url", ""), sec.get("cookies"))
        # Page source secrets (from HTML)
        html = (obs.get("signals") or {}).get("html", "")
        if html:
            findings += security_checks.analyze_page_source_secrets(html, obs.get("url", ""))
            # Error disclosure detection (SQL errors, stack traces)
            findings += security_checks.analyze_error_disclosure(html, obs.get("url", ""))
        # Open redirect risk
        findings += security_checks.analyze_open_redirect_risk(obs.get("url", ""), obs.get("links", []))
        # TLS analysis (once per hostname, HTTPS only)
        from urllib.parse import urlparse
        parsed = urlparse(obs.get("url", ""))
        if self.target.scheme == "https" and same_origin(obs.get("url", ""), self.target) \
                and self.target.host not in self.tls_checked_hosts:
            self.tls_checked_hosts.add(self.target.host)
            findings += security_probes.check_tls(self)
        # Well-known addresses, robots.txt and sitemaps (once per origin)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self.paths_probed_origins:
            self.paths_probed_origins.add(origin)
            findings += security_probes.probe_paths(self, origin)
            findings += security_probes.read_robots(self, origin)
        # Tag each finding with step index
        for f in findings:
            f["step_idx"] = idx
        self.did(obs, "security")
        self.usage.setdefault("pages_security_audited", 0)
        self.usage["pages_security_audited"] += 1
        return findings

    def audit_performance(self, obs: dict, idx: int) -> list[dict]:
        """Performance checks, once per unique path."""
        status = (obs.get("signals") or {}).get("main_status")
        path = checks.path_of(obs.get("url", ""))
        if "observe_error" in obs or not obs.get("url", "").startswith("http") or (status or 200) >= 400 \
                or path in self.performance_audited or self.meter.remaining_seconds < 5:
            return []
        self.performance_audited.add(path)
        res = self.call({"cmd": "performance_scan"})
        if not res.get("ok"):
            self.event("warning", "Performance scan did not run on this page.", url=obs.get("url"), error=res.get("error"))
            return []
        perf = res["performance"]
        url = obs.get("url", "")
        metrics = perf.get("metrics", {})
        timing = perf.get("timing", {})
        resources = perf.get("resources", {})
        findings: list[dict] = []
        findings += performance_checks.analyze_web_vitals(metrics, url)
        findings += performance_checks.analyze_timing(timing, url)
        findings += performance_checks.analyze_resources(resources, url)
        findings += performance_checks.analyze_dom(metrics, url)
        findings += performance_checks.analyze_images(metrics, url)
        for f in findings:
            f["step_idx"] = idx
        self.did(obs, "performance")
        self.usage.setdefault("pages_performance_audited", 0)
        self.usage["pages_performance_audited"] += 1
        return findings

    def audit_phone(self, obs: dict, idx: int) -> list[dict]:
        res = self.call({"cmd": "mobile"})
        if not res.get("ok"):
            self.event("warning", "The phone layout check did not run on this page.", url=obs.get("url"), error=res.get("error"))
            return []
        self.did(obs, "layout")
        return checks_audit.analyze_mobile(res["mobile"], obs, idx)

    def candidate_links(self) -> list[str]:
        return [u for u in self.links if (self.checked_links.get(u) or 0) < 400]

    def save_usage(self) -> None:
        self.usage["steps"] = self.meter.steps
        self.usage["ai_cost_usd"] = round(self.meter.ai_spent_usd, 6)
        self.usage["elapsed_seconds"] = round(self.meter.elapsed, 3)
        self.db.update_run(self.run_id, usage=self.usage)

    # the loop
    def run(self) -> None:
        db = self.db
        db.update_run(self.run_id, status="running", started_at=time.time())
        self.meter.start()
        stop_reason, status, error = "no_more_actions", "completed", None
        worker_started = None
        try:
            self.prepare()
            self.check_cancel()
            worker_started = time.monotonic()
            self.start_worker()
            stop_reason = self.drive()
            self.finish_checks()
        except PauseTooLong:
            status, stop_reason = "cancelled", "paused_too_long"
            self.event("warning", "Run stopped: it was paused for too long.")
        except Cancelled:
            status, stop_reason = "cancelled", "cancelled"
            self.event("warning", "Run cancelled by user; worker terminated.")
        except Exception as exc:  # noqa: BLE001 - surface the real error, never hide it
            if self.revoked_reason is not None:
                # Revocation kills the worker mid-command too; record why the run stopped.
                status, stop_reason = "cancelled", "authorization_revoked"
                self.event("warning", "Run stopped: ownership is no longer verified; worker terminated.",
                           reason=self.revoked_reason)
            elif self.db.cancel_requested(self.run_id):
                # Cancel kills the worker mid-command; the broken pipe is expected.
                status, stop_reason = "cancelled", "cancelled"
                self.event("warning", "Run cancelled by user; worker terminated.")
            elif isinstance(exc, WorkerTimeout) and self.meter.remaining_seconds <= 1:
                stop_reason = "max_seconds"
                self.event("warning", f"Time budget reached during a worker command; worker killed. ({exc})")
            else:
                status, stop_reason, error = "failed", "error", f"{type(exc).__name__}: {exc}"
                self.event("error", "Run failed", error=error, trace=traceback.format_exc()[-2000:])
        finally:
            self.say_looked()
            try:
                self.count_all(stop_reason)
            except Exception as exc:  # noqa: BLE001 - a table that cannot be made costs the table, not the scan; the report says it is missing
                self.event("error", "What was found could not be counted.", error=f"{type(exc).__name__}: {exc}"[:300])
            if self.worker is not None:
                if status == "cancelled":  # user cancel or revoked authorization
                    self.worker.kill()
                    closed = None
                else:
                    closed = self.worker.close()
                if closed:
                    self.usage["worker_rss_kb"] = closed.get("rss_kb")
            if worker_started is not None:
                self.usage["browser_seconds"] = round(time.monotonic() - worker_started, 3)
            self.usage["artifact_bytes"] = _dir_bytes(self.artifact_dir)
            self.usage["skipped"] = self.state.skipped[:50]
            self.save_usage()
            db.update_run(self.run_id, status=status, stop_reason=stop_reason, error=error, finished_at=time.time())
            self.live.finish(status)
            self.event("info", f"Run finished: {status} ({stop_reason})")

    def finish_checks(self) -> None:
        """What only shows when all pages are known: compared with each other, and with what the customer connected."""
        self.record_findings(search_checks.analyze(list(self.looked.values()), self.checked_links))
        endpoints = ((self.sources.get("api") or {}).get("data") or {}).get("endpoints", [])
        if endpoints and self.meter.remaining_seconds > 10:
            # They are asked from inside a page of the site. The page visited last may be none: a link that leads elsewhere was stopped there.
            self.call({"cmd": "goto", "url": self.target.url})
        for e in endpoints:
            self.check_cancel()
            url, began = self.target.origin + e["path"], time.monotonic()
            got = self.call({"cmd": "fetch_text", "url": url}) if self.meter.remaining_seconds > 10 and same_origin(url, self.target) else {}
            self.api_calls.append(contract_result(e, got, round((time.monotonic() - began) * 1000)))

    def say_looked(self) -> None:
        """One entry with every page that was examined and what really ran there. The report counts only on this."""
        pages = {urlsplit(u).path for u in self.links if not FILE_LINK.search(urlsplit(u).path)} | {urlsplit(p["url"]).path for p in self.looked.values()}
        answers = list(self.checked_links.values())
        self.event("info", "Pages examined.", examined={
            "version": 1, "read_only": not self.lab, "pages": list(self.looked.values()), "known": len(pages), "site": sorted(self.site_ran),
            "links": {"known": len(self.links), "answered": sum(a is not None for a in answers), "silent": sum(a is None for a in answers)},
            "browser": self.seen_with, **({"api": self.api_calls} if self.sources.get("api") else {})})

    def page_kind(self, url: str) -> str:
        return urlsplit(url).path

    def count_all(self, reason: str) -> None:
        """Everything that was found, with how it ended (ledger.py)."""
        over = ledger.left_because(reason)
        opened = {urlsplit(p["url"]).path for p in self.looked.values()}
        kinds = {self.page_kind(p["url"]) for p in self.looked.values()}
        no = {urlsplit(s["url"]).path for s in self.state.skipped if "destructive" in s["reason"] and str(s.get("url", "")).startswith("http")}
        faulty = {urlsplit(f["url"] or "").path for f in self.db.findings(self.run_id) if f["severity"] != "info"}
        for p in opened:
            self.ledger.put("pages", p, "problem" if p in faulty else "ok", url=self.target.origin + p)
        for u in self.links:
            p = urlsplit(u).path
            if FILE_LINK.search(p) or self.ledger.has("pages", p):
                continue
            end = ("blocked", "destructive") if p in no else ("left_out", "dead") if (self.checked_links.get(u) or 0) >= 400 else ("unclear", "no_page") if u in self.state.visits else ("left_out", "alike") if self.page_kind(u) in kinds else ("untried", over)
            self.ledger.put("pages", p, *end, url=u)
        for u, answer in self.checked_links.items():
            self.ledger.put("links", u, *(("unclear", "no_answer") if answer is None else ("problem",) if answer >= 400 else ("ok",)), url=u)
        for key, f in self.state.forms_seen.items():
            why = next((s["reason"] for s in self.state.skipped if s.get("form") == key), "")
            if self.ledger.has("forms", key):
                continue
            end = ("blocked", "read_only" if "live" in why else "destructive" if "destructive" in why else "sensitive") if why else ("untried", over)
            self.ledger.put("forms", key, *end, label=form_name(f["form"]), url=f["url"])
        self.event("info", "Everything that was found, and how it ended.", tried=self.ledger.data())

    def start_worker(self) -> None:
        self.worker = WorkerProcess(self.settings.worker_memory_mb)
        self.worker.on_event = self.live.worker_event
        self.event("info", "Isolated browser worker started", pid=self.worker.pid,
                   host_resolver_rules=self.target.host_resolver_rules())
        init = self.call({"cmd": "init", "config": {
            **self.worker_config(),
            "origin": self.target.origin,
            "host_resolver_rules": self.target.host_resolver_rules(),
            "artifact_dir": str(self.artifact_dir),
            "first_shot": self.usage["browser_restarts"] * 10_000,  # a second browser must not write over the first one's pictures
            "nav_timeout_ms": 15000,
        }}, INIT_TIMEOUT_S)
        if not init.get("ok"):
            raise WorkerError(f"worker init failed: {init.get('error')}")
        self.seen_with = {k: init.get(k) for k in ("browser", "viewport", "phone")}
        self.call({"cmd": "live_start"})

    def prepare(self) -> None:
        """Set up the planner before a browser is started, so that a missing key fails early."""
        self.planner = HeuristicPlanner()
        if self.planner_name == "ai":
            self.planner = AnthropicPlanner(self.settings.ai, self.meter, client=self.ai_client)

    def worker_config(self) -> dict:
        # The browser refuses everything but reading on a live site, whoever asks: a planner, a model or a person in control.
        return {"read_only": not self.lab}

    def drive(self) -> str:
        """The step loop. Returns why it stopped."""
        action = {"type": "goto", "url": self.target.url}
        meta = {"planner": "seed", "rationale": "Open the target URL.", "candidate_id": f"visit:{self.target.url}", "kind": "visit"}
        while True:
            self.checkpoint()
            if reason := self.meter.exhausted_reason():
                return reason
            if self.person_used_browser and action["type"] != "goto":
                self.state.done.discard(meta["candidate_id"])  # chosen for a page that is no longer open, and not tried
                action, meta = self.back_to_work()
            self.person_used_browser = False  # opening an address does not depend on the page before it
            self.live.publish("action", step=self.meter.steps + 1, phase="start", kind=meta["kind"],
                              label=action.get("url") or meta["candidate_id"], reason=meta["rationale"])
            self.execute_step(action, meta)
            self.save_usage()
            self.checkpoint()
            if reason := self.meter.exhausted_reason():
                return reason
            if self.person_used_browser:
                action, meta = self.back_to_work()
                continue
            # Plan the next step from what was actually observed.
            last_obs = self.last_obs or {}
            cands = build_candidates(last_obs, self.target, self.state, self.candidate_links())
            context = {
                "page": {"url": last_obs.get("url"), "title": last_obs.get("title"),
                         "headings": [h["text"] for h in last_obs.get("headings", [])][:10]},
                "recent_steps": self.recent,
            }
            decision = self.planner.choose(cands, context)
            for k, v in decision.usage.items():
                if k in self.usage and isinstance(v, (int, float)):
                    self.usage[k] = (self.usage[k] or 0) + v
            if decision.planner != "ai" and self.planner_name == "ai":
                self.usage["ai_fallbacks"] += 1
            if decision.candidate is None:
                self.event("info", decision.rationale)
                return "planner_stop" if decision.planner == "ai" else "no_more_actions"
            c = decision.candidate
            self.state.done.add(c.id)
            action = c.action
            meta = {"planner": decision.planner, "rationale": decision.rationale, "candidate_id": c.id, "kind": c.kind}

    last_obs: dict | None = None
    last_action_url: str | None = None

    def execute_step(self, action: dict, meta: dict) -> None:
        idx = self.meter.steps + 1
        started = time.time()
        t0 = time.monotonic()
        self.last_action_url = action.get("url") or (self.last_obs or {}).get("url")
        if action["type"] == "goto":
            result = self.call({"cmd": "goto", "url": action["url"]})
            url = normalize_url(action["url"])
            self.state.visits[url] = self.state.visits.get(url, 0) + 1
            self.state.visit_version[url] = self.state.state_version
        elif action["type"] == "fill_submit":
            if not self.lab:
                raise PermissionError("Forms are only sent on an approved local copy.")
            result = self.call({"cmd": "fill_submit", "form": action["form"], "values": action["values"],
                                "submit": action.get("submit"), "mark": (action.get("omitted_field") or {}).get("selector")})
            if result.get("submitted"):
                self.state.state_version += 1
        else:
            raise ValueError(f"unsupported action {action['type']}")
        self.meter.record_step()
        obs = result.get("observation") or {}
        if obs:
            self.usage["pages_observed"] += 1
            blocked = (obs.get("signals") or {}).get("blocked_requests", [])
            self.usage["blocked_requests"] += len(blocked)
            self.skip_unsent(blocked)
            self.last_obs = obs
            self.absorb_links(obs)
            # Observed landing URL counts as a visit too (redirects after submit).
            landed = normalize_url(obs.get("url", ""))
            posted_back = action["type"] == "fill_submit" and landed == normalize_url(self.last_action_url or "")
            if landed and same_origin(landed, self.target) and not posted_back:
                self.state.visit_version[landed] = self.state.state_version
        is_submit = action["type"] == "fill_submit"
        found, passed = checks.analyze_page(obs, idx, is_form_submit=is_submit)
        if obs and "observe_error" not in obs:
            self.did(obs, "page", **seen_on(obs))
        if is_submit:
            f2, p2 = checks.analyze_form_submit(action, result, idx)
            found += f2
            self.ledger.put("forms", action["form_key"], *(("problem",) if any(f["severity"] != "info" for f in f2) else ("ok",) if result.get("submitted") else ("unclear", "undecided")),
                           label=form_name(self.state.forms_seen.get(action["form_key"], {}).get("form") or {}), url=self.last_action_url or "")
            passed += p2
        duration_ms = int((time.monotonic() - t0) * 1000)  # the visit itself, without the checks below
        audited, speed = self.audit_page(obs, idx) if not is_submit else ([], None)
        found += audited
        found += self.audit_security(obs, idx)
        found += self.audit_performance(obs, idx)
        self.locate(found)
        if speed is not None:
            found += self.audit_phone(obs, idx)
        new = self.record_findings(found)
        outcome = {
            "ok": result.get("ok"),
            "error": result.get("error"),
            "submitted": result.get("submitted"),
            "native_validation": result.get("native_validation"),
            "fill_errors": result.get("fill_errors"),
            "title": obs.get("title"),
            "lang": obs.get("lang"),
            "dir": obs.get("dir"),
            "alerts": obs.get("alerts"),
            "signals": obs.get("signals"),
            "passed_checks": passed,
            "speed": speed,
            "new_findings": new,
            "candidate_id": meta["candidate_id"],
            "kind": meta["kind"],
        }
        status_code = (obs.get("signals") or {}).get("main_status")
        self.db.add_step(self.run_id, {
            "idx": idx, "action": _public_action(action), "planner": meta["planner"], "rationale": meta["rationale"],
            "outcome": outcome, "url": obs.get("url"), "status_code": status_code,
            "screenshot": obs.get("screenshot"), "screenshot_sha256": obs.get("screenshot_sha256"),
            "started_at": started, "duration_ms": duration_ms,
        })
        self.recent.append({"step": idx, "action": meta["candidate_id"], "status": status_code,
                            "title": obs.get("title"), "new_findings": new})
        self.check_cancel()
        if not self.meter.exhausted_reason():
            self.check_new_links()


def _public_action(action: dict) -> dict:
    return dict(action)


def _dir_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def delete_artifacts(settings: Settings, run_id: str) -> None:
    shutil.rmtree(settings.data_dir / "artifacts" / run_id, ignore_errors=True)
