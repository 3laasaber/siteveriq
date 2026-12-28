"""Run loop: observe -> derive candidates -> plan -> act -> check, under hard limits.

Limits enforced here (never in a prompt): max steps, wall-clock deadline
(every worker command gets at most the remaining time and the worker process
is killed when it is exceeded), metered AI spend, cancellation between and
during steps, scope and destructive-action filtering.
"""

from __future__ import annotations

import shutil
import time
import traceback
from pathlib import Path
from typing import Callable

from . import checks, checks_audit, performance_checks, security_checks
from .budget import BudgetLimits, BudgetMeter
from .config import Settings
from .db import Database
from .live import LiveRun, PauseTooLong
from .messages import localized
from .planner import AnthropicPlanner, HeuristicPlanner, PlanState, build_candidates
from .scope import Target, looks_destructive, normalize_url, same_origin
from .worker_client import WorkerError, WorkerProcess, WorkerTimeout

INIT_TIMEOUT_S = 60.0


class Revoked(Exception):
    """The organization no longer holds a valid ownership proof for the target."""


class Cancelled(Exception):
    pass


class RunContext:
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
        self.artifact_dir = settings.data_dir / "artifacts" / run_id
        # Returns None while the run is still authorized, else the reason it is not (set by the API).
        self.authorize: Callable[[], str | None] | None = None
        self.revoked_reason: str | None = None
        self.org_id: str | None = None
        self.usage = {
            "steps": 0, "pages_observed": 0, "links_checked": 0, "browser_seconds": 0.0,
            "ai_calls": 0, "ai_input_tokens": 0, "ai_output_tokens": 0, "ai_cost_usd": 0.0,
            "ai_fallbacks": 0, "artifact_bytes": 0, "blocked_requests": 0, "worker_rss_kb": None,
            "pages_audited": 0,
        }
        self.links: dict[str, str] = {}  # safe in-scope link -> page where first found
        self.checked_links: dict[str, int | None] = {}
        self.recent: list[dict] = []
        self.audited: set[str] = set()  # paths whose quality was already checked in this run
        self.security_audited: set[str] = set()  # paths whose security was already checked
        self.paths_probed_origins: set[str] = set()  # origins where sensitive paths were probed
        self.tls_checked_hosts: set[str] = set()  # hostnames where TLS was analyzed
        self.performance_audited: set[str] = set()  # paths whose performance was checked
        self.worker: WorkerProcess | None = None
        self.live = LiveRun(run_id, self.artifact_dir, settings.max_pause_s)
        self.person_used_browser = False  # set when someone took over: the page may not be what was last seen

    # helpers
    def event(self, level: str, message: str, **data) -> None:
        self.db.add_event(self.run_id, level, message, data)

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
        if self.live.held():
            held, used = self.live.hold(self._person_input, self.check_cancel)
            self.meter.held_s += held
            self.person_used_browser |= used
            self.event("info", "Scan continued after a pause.", seconds=round(held, 1), person_used_browser=used)

    def _person_input(self, e: dict) -> None:
        assert self.worker
        if e["kind"] != "tick":  # an idle worker keeps painting by itself
            self.worker.call({"cmd": "user_input", **e}, 15.0)

    def remaining(self, cap: float) -> float:
        return max(0.5, min(cap, self.meter.remaining_seconds))

    def call(self, msg: dict, cap: float | None = None) -> dict:
        assert self.worker
        return self.worker.call(msg, self.remaining(cap or self.settings.command_timeout_s))

    def record_findings(self, items: list[dict]) -> int:
        new = 0
        for f in items:
            if self.db.upsert_finding(self.run_id, checks.with_fingerprint(f)):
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
            if "spot" in ev or not (sel or src):
                continue
            todo.append(f)
            targets.append({"selector": sel} if sel else {"src": src})
        if not targets:
            return
        res = self.call({"cmd": "locate", "targets": targets, "shot": (self.last_obs or {}).get("screenshot")})
        for f, spot in zip(todo, res.get("spots", [])):
            if spot:
                f["evidence"]["spot"] = {k: round(v, 4) if isinstance(v, float) else v for k, v in spot.items()}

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
        return checks_audit.analyze_audit(res["audit"], obs, idx), res["audit"].get("speed")

    def audit_security(self, obs: dict, idx: int) -> list[dict]:
        """Security checks, once per unique path."""
        status = (obs.get("signals") or {}).get("main_status")
        path = checks.path_of(obs.get("url", ""))
        if "observe_error" in obs or not obs.get("url", "").startswith("http") or (status or 200) >= 400 \
                or path in self.security_audited or self.meter.remaining_seconds < 5:
            return []
        self.security_audited.add(path)
        res = self.call({"cmd": "security_scan"})
        if not res.get("ok"):
            self.event("warning", "Security scan did not run on this page.", url=obs.get("url"), error=res.get("error"))
            return []
        sec = res["security"]
        findings: list[dict] = []
        # Analyze response headers captured during navigation
        resp_headers = (obs.get("signals") or {}).get("response_headers") or {}
        findings += security_checks.analyze_security_headers(resp_headers, obs.get("url", ""))
        # CSP directive-level analysis
        csp_value = resp_headers.get("content-security-policy", resp_headers.get("Content-Security-Policy", ""))
        if csp_value:
            findings += security_checks.analyze_csp_directives(csp_value, obs.get("url", ""))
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
        findings += security_checks.analyze_form_security(sec.get("forms", []), obs.get("url", ""))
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
        if parsed.scheme == "https" and parsed.hostname and parsed.hostname not in self.tls_checked_hosts:
            self.tls_checked_hosts.add(parsed.hostname)
            findings += security_checks.analyze_tls(parsed.hostname)
        # Sensitive path probing (once per origin)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self.paths_probed_origins and self.meter.remaining_seconds > 10:
            self.paths_probed_origins.add(origin)
            paths_to_probe = [p for p, _desc in security_checks.SENSITIVE_PATHS]
            try:
                # Many sites answer 200 to every address. An address that cannot exist tells them apart.
                control = self.call({"cmd": "probe_paths", "base_url": origin,
                                     "paths": [f"ironeye-missing-{self.run_id[:8]}"]})
                answers_everything = any((r.get("status") or 500) < 400 for r in control.get("results", []))
                probe_res = {"ok": False} if answers_everything else \
                    self.call({"cmd": "probe_paths", "base_url": origin, "paths": paths_to_probe})
                if probe_res.get("ok"):
                    accessible = []
                    for r in probe_res.get("results", []):
                        if r.get("status") and r["status"] < 400:
                            rel_path = r["url"].replace(origin + "/", "", 1)
                            accessible.append({"path": rel_path, "status": r["status"], "content_type": r.get("content_type", "")})
                    if accessible:
                        findings += security_checks.analyze_exposed_paths(accessible)
            except Exception:
                pass  # non-critical — don't fail the scan
            # robots.txt + sitemap analysis (once per origin)
            try:
                robots_res = self.call({"cmd": "fetch_text", "url": origin + "/robots.txt"})
                if robots_res.get("ok") and robots_res.get("body"):
                    robots_findings, sitemap_urls = security_checks.analyze_robots_txt(
                        robots_res["body"], origin
                    )
                    findings += robots_findings
                    for smap_url in sitemap_urls[:3]:
                        try:
                            sm_res = self.call({"cmd": "fetch_text", "url": smap_url})
                            if sm_res.get("ok") and sm_res.get("body"):
                                findings += security_checks.analyze_sitemap(
                                    sm_res["body"], smap_url, origin
                                )
                        except Exception:
                            pass
                else:
                    findings += security_checks.analyze_robots_txt("", origin)[0]
            except Exception:
                pass
        # Tag each finding with step index
        for f in findings:
            f["step_idx"] = idx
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
        self.usage.setdefault("pages_performance_audited", 0)
        self.usage["pages_performance_audited"] += 1
        return findings

    def audit_phone(self, obs: dict, idx: int) -> list[dict]:
        res = self.call({"cmd": "mobile"})
        if not res.get("ok"):
            self.event("warning", "The phone layout check did not run on this page.", url=obs.get("url"), error=res.get("error"))
            return []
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
            self.worker = WorkerProcess(self.settings.worker_memory_mb)
            self.worker.on_event = self.live.worker_event
            worker_started = time.monotonic()
            self.event("info", "Isolated browser worker started", pid=self.worker.pid,
                       host_resolver_rules=self.target.host_resolver_rules())
            init = self.call({"cmd": "init", "config": {
                **self.worker_config(),
                "origin": self.target.origin,
                "host_resolver_rules": self.target.host_resolver_rules(),
                "artifact_dir": str(self.artifact_dir),
                "nav_timeout_ms": 15000,
            }}, INIT_TIMEOUT_S)
            if not init.get("ok"):
                raise WorkerError(f"worker init failed: {init.get('error')}")

            self.call({"cmd": "live_start"})
            stop_reason = self.drive()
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

    def prepare(self) -> None:
        """Set up the planner before a browser is started, so that a missing key fails early."""
        self.planner = HeuristicPlanner()
        if self.planner_name == "ai":
            self.planner = AnthropicPlanner(self.settings.ai, self.meter, client=self.ai_client)

    def worker_config(self) -> dict:
        return {}

    def drive(self) -> str:
        """The step loop. Returns why it stopped."""
        action = {"type": "goto", "url": self.target.url}
        meta = {"planner": "seed", "rationale": "Open the target URL.", "candidate_id": f"visit:{self.target.url}", "kind": "visit"}
        while True:
            self.checkpoint()
            if reason := self.meter.exhausted_reason():
                return reason
            self.live.publish("action", step=self.meter.steps + 1, phase="start", kind=meta["kind"],
                              label=action.get("url") or meta["candidate_id"], reason=meta["rationale"])
            self.execute_step(action, meta)
            self.save_usage()
            self.checkpoint()
            if reason := self.meter.exhausted_reason():
                return reason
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
            result = self.call({"cmd": "fill_submit", "form": action["form"], "values": action["values"],
                                "submit": action.get("submit")})
            if result.get("submitted"):
                self.state.state_version += 1
        else:
            raise ValueError(f"unsupported action {action['type']}")
        self.meter.record_step()
        obs = result.get("observation") or {}
        if obs:
            self.usage["pages_observed"] += 1
            self.usage["blocked_requests"] += len((obs.get("signals") or {}).get("blocked_requests", []))
            self.last_obs = obs
            self.absorb_links(obs)
            # Observed landing URL counts as a visit too (redirects after submit).
            landed = normalize_url(obs.get("url", ""))
            posted_back = action["type"] == "fill_submit" and landed == normalize_url(self.last_action_url or "")
            if landed and same_origin(landed, self.target) and not posted_back:
                self.state.visit_version[landed] = self.state.state_version
        is_submit = action["type"] == "fill_submit"
        found, passed = checks.analyze_page(obs, idx, is_form_submit=is_submit)
        if is_submit:
            f2, p2 = checks.analyze_form_submit(action, result, idx)
            found += f2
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
