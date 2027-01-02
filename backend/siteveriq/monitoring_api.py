"""Monitoring routes, the check pipeline and the background scheduler.

Lifecycles:

* **Alerts** (availability, TLS, response time, DNS drift) open when a check sees the problem and resolve when a
  later check no longer does. Owners and admins with a confirmed email are mailed when a critical alert or a
  DNS change opens, and when the site recovers.
* **Recommendations** (hardening headers, version disclosure, SPF/DMARC) are shadow-mode proposals: a person
  approves, dismisses or rolls them back, every change is recorded with who and when, and only a later check
  can mark one *verified*. SiteVeriq never applies a change to the customer's site.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import monitoring as mon
from .config import Settings
from .domains import covers
from .mailer import Mail
from .brand import BRAND, SYSTEM_ACTOR

log = logging.getLogger("siteveriq.monitoring")

ALERT_KEYS = {"down", "tls_error", "tls_expiry", "slow", "dns_drift", "header_drift", "perf_regression"}
MAX_MONITORS_PER_ORG = 50

# user action -> allowed (from, to) transitions
USER_ACTIONS: dict[str, dict[str, str]] = {
    "approve": {"proposed": "approved", "rolled_back": "approved"},
    "dismiss": {"proposed": "dismissed"},
    "reopen": {"dismissed": "proposed"},
    "rollback": {"approved": "rolled_back", "verified": "rolled_back"},
}


def monitor_mail(to: str, domain: str, kind: str, link: str, detail: str = "") -> Mail:
    subjects = {
        "down": (f"{domain} is not responding", f"{domain} لا يستجيب"),
        "tls_error": (f"{domain}: certificate problem", f"{domain}: مشكلة في الشهادة"),
        "tls_expiry": (f"{domain}: certificate expires soon", f"{domain}: الشهادة تنتهي قريبًا"),
        "dns_drift": (f"{domain}: DNS records changed", f"{domain}: تغيّرت سجلات DNS"),
        "header_drift": (f"{domain}: security headers changed", f"{domain}: تغيّرت رؤوس الأمان"),
        "perf_regression": (f"{domain}: performance degradation", f"{domain}: تراجع في الأداء"),
        "recovered": (f"{domain} is back", f"{domain} عاد للعمل"),
    }
    en, ar = subjects.get(kind, (f"{domain}: monitoring alert", f"{domain}: تنبيه مراقبة"))
    body = (f"{en}.\n{detail}\nDetails: {link}\n\n{BRAND} only observes this site; it changes nothing.\n\n"
            f"{ar}.\nالتفاصيل: {link}\n\n{BRAND} يراقب الموقع فقط ولا يغيّر فيه شيئًا.\n")
    return Mail(to, f"{en} · {ar}", body, "monitor")


class Monitoring:
    def __init__(self, db, settings: Settings, billing, mailer, probes: mon.Probes | None = None):
        self.db, self.settings, self.billing, self.mailer = db, settings, billing, mailer
        self.probes = probes or mon.Probes()
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._slots = threading.BoundedSemaphore(settings.monitor_max_concurrent)
        self._org_running: dict[str, int] = {}

    def try_slot(self, org_id: str) -> bool:
        """Take a check slot if the process-wide and per-organization caps allow; never blocks."""
        if not self._slots.acquire(blocking=False):
            return False
        with self._locks_guard:
            if self._org_running.get(org_id, 0) >= self.settings.monitor_max_concurrent_per_org:
                self._slots.release()
                return False
            self._org_running[org_id] = self._org_running.get(org_id, 0) + 1
        return True

    def release_slot(self, org_id: str) -> None:
        with self._locks_guard:
            self._org_running[org_id] -= 1
        self._slots.release()

    def _lock_for(self, mid: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(mid, threading.Lock())

    def allowed(self, org_id: str) -> int:
        return int(self.billing.entitlement(org_id)["monitoring_domains"])

    def within_plan(self, m: dict) -> bool:
        ids = [x["id"] for x in self.db.list_monitors(m["org_id"])]
        return m["id"] in ids[: self.allowed(m["org_id"])]

    # ---------- one check ----------
    def check(self, m: dict, trigger: str, now: float | None = None) -> dict:
        """Observe, evaluate, update alerts and recommendations. Serialized per monitor."""
        with self._lock_for(m["id"]):
            now = now or time.time()
            org_id, mid = m["org_id"], m["id"]
            nxt = now + m["interval_min"] * 60
            # Authorization is re-read here, immediately before any request: an expired, failed or removed
            # proof means no request at all, whatever was true when the check was scheduled or claimed.
            if not covers(self.db.verified_hostnames(org_id), m["domain"]):
                self.db.update_monitor(org_id, mid, status="unverified", next_check_at=nxt)
                return {"status": "unverified"}
            if not self.within_plan(m):
                self.db.update_monitor(org_id, mid, status="over_limit", next_check_at=nxt)
                return {"status": "over_limit"}
            http = self.probes.http(mon.probe_url(m["domain"], self.settings), self.settings)
            try:
                dns = self.probes.dns(m["domain"], self.settings)
            except Exception as exc:  # DNS problems are observations, never crashes
                log.warning("dns observation failed for %s: %s", m["domain"], exc)
                dns = None
            baseline = m["baseline"]
            issues = mon.evaluate(http, dns, baseline, now)
            alerts = [i for i in issues if i.key in ALERT_KEYS]
            status = mon.overall_status(alerts)
            observation = {"at": now, "http": http, "dns": dns,
                           "issues": [{"key": i.key, "severity": i.severity, "params": i.params} for i in issues]}
            self.db.add_monitor_check(org_id, mid, status, observation, trigger)
            fields: dict = {"status": status, "last_check_at": now, "next_check_at": nxt}
            if baseline is None:
                new_baseline: dict = {}
                if dns:
                    new_baseline.update({k: v for k, v in dns.items() if k in ("a", "aaaa", "ns", "mx")})
                if http.get("ok"):
                    sec_hdrs = {}
                    for hdr in ("strict-transport-security", "content-security-policy", "x-frame-options",
                                "x-content-type-options", "referrer-policy", "permissions-policy"):
                        if hdr in http.get("headers", {}):
                            sec_hdrs[hdr] = http["headers"][hdr]
                    if sec_hdrs:
                        new_baseline["security_headers"] = sec_hdrs
                    if http.get("response_ms") is not None:
                        new_baseline["avg_response_ms"] = http["response_ms"]
                if new_baseline:
                    fields["baseline"] = new_baseline
            elif http.get("ok") and http.get("response_ms") is not None and baseline:
                old_avg = baseline.get("avg_response_ms")
                if old_avg:
                    new_avg = round(old_avg * 0.8 + http["response_ms"] * 0.2, 1)
                    baseline["avg_response_ms"] = new_avg
                    fields["baseline"] = baseline
            self.db.update_monitor(org_id, mid, **fields)
            self._sync_alerts(m, alerts, now)
            self._sync_recommendations(m, [i for i in issues if i.key in mon.RECOMMENDATIONS], now)
            return {"status": status, "issues": observation["issues"]}

    def _sync_alerts(self, m: dict, alerts: list[mon.Issue], now: float) -> None:
        org_id, mid = m["org_id"], m["id"]
        open_by_key = {a["key"]: a for a in self.db.open_alerts(org_id, mid)}
        seen = {i.key: i for i in alerts}
        for key, issue in seen.items():
            if key in open_by_key:
                self.db.touch_alert(open_by_key[key]["id"], issue.severity, issue.params, now)
            else:
                self.db.open_alert(org_id, mid, key, issue.severity, issue.params, now)
                if issue.severity == "critical" or key == "dns_drift":
                    self._notify(m, key, _describe(issue))
        for key, alert in open_by_key.items():
            if key not in seen:
                self.db.resolve_alert(alert["id"], now)
                if key in ("down", "tls_error"):
                    self._notify(m, "recovered")

    def _sync_recommendations(self, m: dict, recs: list[mon.Issue], now: float) -> None:
        org_id, mid = m["org_id"], m["id"]
        existing = {r["key"]: r for r in self.db.recommendations(org_id, mid)}
        present = {i.key for i in recs}
        for key in present - existing.keys():
            self.db.add_recommendation(org_id, mid, key, now)
        for key, rec in existing.items():
            st = rec["status"]
            if key not in present and st in ("proposed", "approved"):
                note = "A check no longer sees the problem." if st == "approved" else \
                    "A check no longer sees the problem (changed outside {BRAND})."
                self.db.transition_recommendation(org_id, rec["id"], st, "verified", "verified", None, SYSTEM_ACTOR,
                                                  note, now)
            elif key in present and st == "verified":
                self.db.transition_recommendation(org_id, rec["id"], "verified", "proposed", "regressed", None,
                                                  SYSTEM_ACTOR, "A check sees the problem again.", now)

    def _notify(self, m: dict, kind: str, detail: str = "") -> None:
        link = f"{self.settings.public_url}/monitoring/{m['id']}"
        for to in self.db.alert_recipients(m["org_id"]):
            try:
                self.mailer.send(monitor_mail(to, m["domain"], kind, link, detail))
            except Exception as exc:  # mail problems never stop monitoring
                log.warning("alert mail to a member failed: %s", exc.__class__.__name__)

    # ---------- scheduler ----------
    def tick(self, now: float | None = None, limit: int = 20) -> int:
        """One scheduler pass: at most `limit` checks, at most `monitor_per_org_per_tick` per organization
        (so one large organization cannot starve the others), each claimed before it runs."""
        now = now or time.time()
        done, per_org = 0, {}
        for m in self.db.due_monitors(now, limit * 5):
            if done >= limit:
                break
            org_id = m["org_id"]
            if per_org.get(org_id, 0) >= self.settings.monitor_per_org_per_tick:
                continue  # stays due; the next pass picks it up
            if not self.try_slot(org_id):
                continue
            try:
                if not self.db.claim_monitor(m["id"], m["next_check_at"], now, self.settings.monitor_claim_lease_s):
                    continue  # another scheduler took it
                per_org[org_id] = per_org.get(org_id, 0) + 1
                done += 1
                try:
                    self.check(m, "schedule", now)
                except Exception:
                    log.exception("monitor check failed")
                    self.db.update_monitor(org_id, m["id"], next_check_at=now + m["interval_min"] * 60)
            finally:
                self.release_slot(org_id)
        return done


class MonitorScheduler(threading.Thread):
    def __init__(self, service: Monitoring, every_s: float = 30.0):
        super().__init__(name="siteveriq-monitor", daemon=True)
        self.service, self.every_s, self.stop_event = service, every_s, threading.Event()
        service.db.on_close.append(self.stop_event)

    def run(self) -> None:
        while not self.stop_event.wait(self.every_s):
            try:
                self.service.tick()
            except Exception:
                if self.service.db.closed.is_set():
                    return
                log.exception("monitor tick failed")


def _describe(issue: mon.Issue) -> str:
    p = issue.params
    if issue.key == "down":
        return f"HTTP status: {p.get('status')}, error: {p.get('error')}"
    if issue.key == "tls_expiry":
        return f"Days left: {p.get('days')}"
    if issue.key == "dns_drift":
        return "Changed records: " + ", ".join(sorted(p.get("changed", {})))
    return ""


# ---------- routes ----------
class MonitorCreate(BaseModel):
    domain: str = Field(max_length=300)
    interval_min: int = 60


class MonitorUpdate(BaseModel):
    enabled: bool | None = None
    interval_min: int | None = None


class RecAction(BaseModel):
    note: str | None = Field(default=None, max_length=500)


@dataclass
class MonitoringDeps:
    db: object
    settings: Settings
    current: Callable
    admin: Callable
    verified_admin: Callable


def register_monitoring_routes(app: FastAPI, d: MonitoringDeps, service: Monitoring) -> None:
    db = d.db

    def interval(value: int) -> int:
        if value not in mon.INTERVALS_MIN:
            raise HTTPException(422, f"Interval must be one of {', '.join(map(str, mon.INTERVALS_MIN))} minutes.")
        return value

    def own(mid: str, p) -> dict:
        m = db.get_monitor(p.org_id, mid)
        if not m:
            raise HTTPException(404, "Monitor not found.")
        return m

    def summary(m: dict) -> dict:
        alerts = db.open_alerts(m["org_id"], m["id"])
        recs = db.recommendations(m["org_id"], m["id"])
        last = db.monitor_checks(m["org_id"], m["id"], 1)
        http = last[0]["observation"]["http"] if last else {}
        return {
            "id": m["id"], "domain": m["domain"], "interval_min": m["interval_min"], "enabled": m["enabled"],
            "status": m["status"], "created_at": m["created_at"], "last_check_at": m["last_check_at"],
            "next_check_at": m["next_check_at"], "open_alerts": len(alerts),
            "worst": max((a["severity"] for a in alerts), key=lambda s: mon.SEVERITY_ORDER[s], default=None),
            "open_recommendations": sum(1 for r in recs if r["status"] in ("proposed", "approved")),
            "response_ms": http.get("response_ms"), "http_status": http.get("status"),
            "tls_not_after": (http.get("tls") or {}).get("not_after"),
        }

    def detail(m: dict) -> dict:
        checks = db.monitor_checks(m["org_id"], m["id"], 50)
        return {
            "monitor": summary(m) | {"baseline": m["baseline"]},
            "checks": [{"at": c["at"], "status": c["status"], "http_status": c["http_status"],
                        "response_ms": c["response_ms"], "trigger": c["trigger"]} for c in checks],
            "latest": checks[0]["observation"] if checks else None,
            "alerts": db.recent_alerts(m["org_id"], m["id"], 50),
            "recommendations": [r | {"proposal": mon.RECOMMENDATIONS.get(r["key"], {})}
                                for r in db.recommendations(m["org_id"], m["id"])],
            "actions": {k: sorted(v) for k, v in USER_ACTIONS.items()},
        }

    @app.get("/api/monitors")
    def list_monitors(p=Depends(d.current)):
        ms = db.list_monitors(p.org_id)
        return {"monitors": [summary(m) for m in ms], "allowed": service.allowed(p.org_id), "used": len(ms),
                "intervals": list(mon.INTERVALS_MIN), "verified_domains": db.verified_hostnames(p.org_id)}

    @app.post("/api/monitors", status_code=201)
    def create_monitor(body: MonitorCreate, p=Depends(d.verified_admin)):
        domain = body.domain.strip().lower().rstrip(".")
        if not covers(db.verified_hostnames(p.org_id), domain):
            raise HTTPException(403, {"message": "Verify this domain first. Monitoring only covers verified domains.",
                                      "code": "domain_not_verified"})
        existing = db.list_monitors(p.org_id)
        if len(existing) >= min(service.allowed(p.org_id), MAX_MONITORS_PER_ORG):
            raise HTTPException(402, {"message": "Your plan's monitored-domain limit is reached.",
                                      "code": "monitor_limit"})
        try:
            m = db.add_monitor(p.org_id, domain, interval(body.interval_min), p.user_id)
        except ValueError:
            raise HTTPException(409, "This domain is already monitored.") from None
        service.check(m, "created")
        return detail(db.get_monitor(p.org_id, m["id"]))

    @app.get("/api/monitors/{mid}")
    def get_monitor(mid: str, p=Depends(d.current)):
        return detail(own(mid, p))

    @app.put("/api/monitors/{mid}")
    def update_monitor(mid: str, body: MonitorUpdate, p=Depends(d.admin)):
        m = own(mid, p)
        fields: dict = {}
        if body.interval_min is not None:
            fields["interval_min"] = interval(body.interval_min)
            fields["next_check_at"] = (m["last_check_at"] or time.time()) + body.interval_min * 60
        if body.enabled is not None:
            fields["enabled"] = body.enabled
            fields["status"] = m["status"] if body.enabled else "paused"
        if fields:
            db.update_monitor(p.org_id, mid, **fields)
        return detail(own(mid, p))

    @app.delete("/api/monitors/{mid}", status_code=204)
    def delete_monitor(mid: str, p=Depends(d.admin)):
        own(mid, p)
        db.delete_monitor(p.org_id, mid)

    @app.post("/api/monitors/{mid}/check")
    def check_now(mid: str, p=Depends(d.admin)):
        m = own(mid, p)
        cooldown = d.settings.monitor_cooldown_s
        if m["last_check_at"] and time.time() - m["last_check_at"] < cooldown:
            raise HTTPException(429, f"Checked less than {cooldown:g} s ago. Try again shortly.")
        if not m["enabled"]:
            raise HTTPException(409, "Resume the monitor first.")
        if not service.try_slot(p.org_id):
            raise HTTPException(429, "Too many checks are running right now. Try again shortly.")
        try:
            service.check(m, "manual")
        finally:
            service.release_slot(p.org_id)
        return detail(own(mid, p))

    @app.post("/api/monitors/{mid}/baseline")
    def accept_baseline(mid: str, p=Depends(d.admin)):
        """Accept the DNS records seen by the latest check as expected (for example after a planned migration)."""
        m = own(mid, p)
        last = db.monitor_checks(p.org_id, mid, 1)
        dns = last[0]["observation"].get("dns") if last else None
        if not dns:
            raise HTTPException(409, "No DNS observation yet.")
        db.update_monitor(p.org_id, mid, baseline={k: v for k, v in dns.items() if k in ("a", "aaaa", "ns", "mx")})
        now = time.time()
        for a in db.open_alerts(p.org_id, mid):
            if a["key"] == "dns_drift":
                db.resolve_alert(a["id"], now)
        return detail(own(mid, p))

    @app.post("/api/recommendations/{rec_id}/{action}")
    def act(rec_id: str, action: str, body: RecAction, p=Depends(d.admin)):
        if action not in USER_ACTIONS:
            raise HTTPException(404, "Unknown action.")
        rec = db.get_recommendation(p.org_id, rec_id)
        if not rec:
            raise HTTPException(404, "Recommendation not found.")
        to = USER_ACTIONS[action].get(rec["status"])
        if not to or not db.transition_recommendation(p.org_id, rec_id, rec["status"], to, action, p.user_id,
                                                      p.display_name or p.email, (body.note or "").strip() or None,
                                                      time.time()):
            raise HTTPException(409, f"Cannot {action} a recommendation that is {rec['status']}.")
        return detail(own(rec["monitor_id"], p))

    @app.get("/api/monitors/{mid}/timeline")
    def incident_timeline(mid: str, limit: int = 50, p=Depends(d.current)):
        m = own(mid, p)
        alerts = db.recent_alerts(m["org_id"], mid, limit)
        checks = db.monitor_checks(m["org_id"], mid, limit)
        recs = db.recommendations(m["org_id"], mid)

        events: list[dict] = []

        for a in alerts:
            events.append({
                "type": "alert_opened",
                "at": a.get("opened_at"),
                "key": a.get("key"),
                "severity": a.get("severity"),
                "params": a.get("params", {}),
            })
            if a.get("resolved_at"):
                events.append({
                    "type": "alert_resolved",
                    "at": a.get("resolved_at"),
                    "key": a.get("key"),
                })

        for r in recs:
            for entry in r.get("log", []):
                events.append({
                    "type": f"rec_{entry.get('action', 'unknown')}",
                    "at": entry.get("at"),
                    "key": r.get("key"),
                    "by": entry.get("by"),
                    "note": entry.get("note"),
                })

        for c in checks:
            if c.get("status") in ("critical", "degraded"):
                events.append({
                    "type": "check_problem",
                    "at": c.get("at"),
                    "status": c.get("status"),
                    "trigger": c.get("trigger"),
                    "response_ms": c.get("response_ms"),
                    "http_status": c.get("http_status"),
                })

        events.sort(key=lambda e: e.get("at") or 0, reverse=True)
        return {
            "monitor_id": mid,
            "domain": m["domain"],
            "events": events[:limit],
            "total_alerts": len(alerts),
            "open_alerts": sum(1 for a in alerts if not a.get("resolved_at")),
        }
