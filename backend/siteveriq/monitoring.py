"""Passive, authorized monitoring of verified domains.

What a check does, and nothing more:

* one GET of ``/`` (no redirects followed, body capped, no forms, no payloads), through the same SSRF
  rules as runs and pinned to the validated address; it records the status, the response time, the
  response headers and, over HTTPS, the certificate's expiry;
* ordinary DNS lookups of the domain's public records (A, AAAA, NS, MX, SPF, DMARC).

No ports are scanned, no paths are guessed and nothing is sent that a normal visitor would not send.
Findings become alerts. Some also become *recommendations* in shadow mode: SiteVeriq proposes an exact
change and its rollback, records who approved or rolled it back, and later checks confirm whether the
site now behaves as proposed. SiteVeriq never changes a customer's site or DNS itself.
"""

from __future__ import annotations

import http.client
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlsplit

from .config import Settings
from .domains import fixture_port
from .scope import ScopeError, validate_target

USER_AGENT = "SiteVeriq-Monitor/1 (passive check of an owner-verified domain)"
MAX_BODY = 64 * 1024
TIMEOUT_S = 10.0  # per network operation
HTTP_DEADLINE_S = 15.0  # whole HTTP probe: connect, TLS, headers and body, even if a server drips bytes
DNS_DEADLINE_S = 10.0  # all DNS lookups of one check together
SLOW_MS = 3000
TLS_WARN_DAYS = 14
TLS_CRITICAL_DAYS = 7
INTERVALS_MIN = (15, 30, 60, 360, 1440)
SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}


# ---------- observation ----------
def probe_url(domain: str, settings: Settings) -> str:
    port = fixture_port(domain, settings)
    return f"http://{domain}:{port}/" if port else f"https://{domain}/"


def http_probe(url: str, settings: Settings, timeout: float = TIMEOUT_S, cafile: str | None = None,
               deadline_s: float = HTTP_DEADLINE_S) -> dict:
    """One pinned GET. Never raises for network problems: they are part of the observation.

    Bounded in total: a watchdog shuts the socket down at the deadline, so a server that sends one byte at a
    time cannot hold a check open (per-operation timeouts alone would reset with every byte).
    """
    obs: dict = {"url": url, "ok": False, "status": None, "response_ms": None, "headers": {}, "error": None,
                 "tls": None}
    try:
        target = validate_target(url, settings)
    except ScopeError as exc:
        obs["error"] = f"refused: {exc}"
        return obs
    start = time.monotonic()
    sock = None
    expired = threading.Event()
    holder: dict = {}

    def watchdog() -> None:
        expired.set()
        live = holder.get("sock")
        if live is not None:
            try:
                live.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    timer = threading.Timer(deadline_s, watchdog)
    timer.daemon = True
    timer.start()
    try:
        sock = socket.create_connection((target.addresses[0], target.port), timeout=min(timeout, deadline_s))
        holder["sock"] = sock
        if expired.is_set():
            raise TimeoutError("deadline")
        if target.scheme == "https":
            ctx = ssl.create_default_context(cafile=cafile)  # cafile: tests with a local CA only
            try:
                sock = ctx.wrap_socket(sock, server_hostname=target.host)
                holder["sock"] = sock
            except ssl.SSLCertVerificationError as exc:
                obs["tls"] = {"error": exc.verify_message or "certificate not trusted"}
                obs["error"] = "tls"
                return obs
            cert = sock.getpeercert() or {}
            not_after = ssl.cert_time_to_seconds(cert["notAfter"]) if cert.get("notAfter") else None
            issuer = dict(x[0] for x in cert.get("issuer", ()) if x)
            obs["tls"] = {"not_after": not_after, "issuer": issuer.get("organizationName") or issuer.get("commonName"),
                          "version": sock.version()}
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(target.host, target.port, timeout=timeout)
        else:
            conn = http.client.HTTPConnection(target.host, target.port, timeout=timeout)
        conn.sock = sock
        conn.request("GET", urlsplit(target.url).path or "/",
                     headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5"})
        resp = conn.getresponse()
        resp.read(MAX_BODY)
        obs["status"] = resp.status
        obs["headers"] = {k.lower(): v[:1000] for k, v in resp.getheaders()}
        obs["response_ms"] = round((time.monotonic() - start) * 1000)
        obs["ok"] = resp.status < 500
    except (OSError, http.client.HTTPException, ValueError) as exc:
        obs["error"] = "deadline" if expired.is_set() else f"connect: {exc.__class__.__name__}"
        obs["status"] = None if expired.is_set() else obs["status"]
    finally:
        timer.cancel()
        if sock is not None:
            sock.close()
    if expired.is_set():  # whatever was read before the cut-off is incomplete, not an observation
        obs.update(ok=False, status=None, headers={}, error="deadline",
                   response_ms=round((time.monotonic() - start) * 1000))
    return obs


def dns_observe(domain: str, settings: Settings, deadline_s: float = DNS_DEADLINE_S) -> dict:
    """Public DNS records relevant to availability and email spoofing. Local fixtures: addresses only.

    All lookups share one deadline; lookups that would start after it are skipped and marked as such.
    """
    if fixture_port(domain, settings) is not None:
        return {"a": [domain]}
    import dns.exception
    import dns.resolver

    end = time.monotonic() + deadline_s

    def records(name: str, rtype: str) -> list[str]:
        left = end - time.monotonic()
        if left <= 0.05:
            return ["<lookup skipped: deadline>"]
        try:
            return sorted({r.to_text().strip('"') if rtype != "TXT" else b"".join(r.strings).decode("utf-8", "replace")
                           for r in dns.resolver.resolve(name, rtype, lifetime=min(5.0, left))})
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            return []
        except dns.exception.DNSException:
            return ["<lookup failed>"]

    txt = records(domain, "TXT")
    dmarc = records(f"_dmarc.{domain}", "TXT")
    return {
        "a": records(domain, "A"), "aaaa": records(domain, "AAAA"), "ns": records(domain, "NS"),
        "mx": records(domain, "MX"),
        "spf": [t for t in txt if t.lower().startswith("v=spf1")],
        "dmarc": [t for t in dmarc if t.lower().startswith("v=dmarc1")],
    }


# ---------- evaluation ----------
@dataclass(frozen=True)
class Issue:
    key: str
    severity: str  # info | warning | critical
    params: dict = field(default_factory=dict)


# Recommendations: an exact proposed change, how to undo it, and what a later check must see.
RECOMMENDATIONS: dict[str, dict] = {
    "header:hsts": {
        "change": "Strict-Transport-Security: max-age=86400",
        "rollback": "Strict-Transport-Security: max-age=0",
        "note": "Start with one day. Raise max-age (for example to 31536000) only after every subdomain serves HTTPS.",
    },
    "header:csp": {
        "change": "Content-Security-Policy-Report-Only: default-src 'self'; frame-ancestors 'self'",
        "rollback": "Remove the Content-Security-Policy-Report-Only header.",
        "note": "Report-only first: browsers report violations but block nothing. Enforce only after reviewing reports.",
    },
    "header:nosniff": {
        "change": "X-Content-Type-Options: nosniff",
        "rollback": "Remove the X-Content-Type-Options header.",
        "note": "Stops browsers from guessing content types.",
    },
    "header:frame": {
        "change": "X-Frame-Options: SAMEORIGIN",
        "rollback": "Remove the X-Frame-Options header.",
        "note": "Prevents other sites from framing your pages (clickjacking). Use DENY if you never frame them yourself.",
    },
    "header:referrer": {
        "change": "Referrer-Policy: strict-origin-when-cross-origin",
        "rollback": "Remove the Referrer-Policy header.",
        "note": "Stops full URLs, which may contain private data, from leaking to other sites.",
    },
    "disclosure:server": {
        "change": "Remove version numbers from the Server and X-Powered-By headers.",
        "rollback": "Restore the previous Server / X-Powered-By configuration.",
        "note": "Version strings tell attackers which known vulnerabilities to try.",
    },
    "dns:spf": {
        "change": "TXT @ \"v=spf1 -all\" (or list the services that send your mail, e.g. \"v=spf1 include:<provider> -all\")",
        "rollback": "Delete the SPF TXT record.",
        "note": "Without SPF anyone can send mail that claims to come from this domain. Check with your mail provider first.",
    },
    "dns:dmarc": {
        "change": "TXT _dmarc \"v=DMARC1; p=none; rua=mailto:<your address>\"",
        "rollback": "Delete the _dmarc TXT record.",
        "note": "p=none only monitors. Move to quarantine or reject after the reports look clean.",
    },
}


def _has_version(value: str) -> bool:
    return any(ch.isdigit() for ch in value)


def evaluate(http: dict, dns: dict | None, baseline: dict | None, now: float | None = None) -> list[Issue]:
    now = now or time.time()
    issues: list[Issue] = []
    https = http["url"].startswith("https://")
    tls = http.get("tls") or {}
    if http.get("error") == "tls":
        issues.append(Issue("tls_error", "critical", {"detail": tls.get("error", "")}))
    elif not http.get("ok"):
        issues.append(Issue("down", "critical", {"status": http.get("status"), "error": http.get("error")}))
    if http.get("status") is not None:
        if http["response_ms"] is not None and http["response_ms"] > SLOW_MS:
            issues.append(Issue("slow", "warning", {"ms": http["response_ms"], "limit": SLOW_MS}))
        if https and tls.get("not_after"):
            days = int((tls["not_after"] - now) // 86400)
            if days < TLS_WARN_DAYS:
                issues.append(Issue("tls_expiry", "critical" if days < TLS_CRITICAL_DAYS else "warning", {"days": days}))
        if http["ok"]:
            h = http["headers"]
            csp = h.get("content-security-policy", "") + h.get("content-security-policy-report-only", "")
            if https and "strict-transport-security" not in h:
                issues.append(Issue("header:hsts", "warning"))
            if not csp:
                issues.append(Issue("header:csp", "warning"))
            if h.get("x-content-type-options", "").lower() != "nosniff":
                issues.append(Issue("header:nosniff", "info"))
            if "x-frame-options" not in h and "frame-ancestors" not in h.get("content-security-policy", ""):
                issues.append(Issue("header:frame", "warning"))
            if "referrer-policy" not in h:
                issues.append(Issue("header:referrer", "info"))
            leaked = {k: h[k] for k in ("server", "x-powered-by") if k in h and _has_version(h[k])}
            if leaked:
                issues.append(Issue("disclosure:server", "info", {"headers": leaked}))
    if dns is not None and "spf" in dns:
        if not dns["spf"]:
            issues.append(Issue("dns:spf", "warning"))
        if not dns["dmarc"]:
            issues.append(Issue("dns:dmarc", "warning"))
    if dns is not None and baseline is not None:
        changed = {k: {"was": baseline.get(k, []), "now": dns.get(k, [])}
                   for k in ("a", "aaaa", "ns", "mx") if k in dns and k in baseline and dns[k] != baseline[k]
                   and "<lookup failed>" not in dns[k]}
        if changed:
            issues.append(Issue("dns_drift", "warning", {"changed": changed}))
    if baseline is not None and http.get("ok"):
        h = http["headers"]
        SECURITY_HEADERS = ("strict-transport-security", "content-security-policy", "x-frame-options",
                            "x-content-type-options", "referrer-policy", "permissions-policy")
        old_sec = baseline.get("security_headers", {})
        if old_sec:
            header_changes = {}
            for hdr in SECURITY_HEADERS:
                old_val = old_sec.get(hdr)
                new_val = h.get(hdr)
                if old_val is not None and new_val is None:
                    header_changes[hdr] = {"was": old_val, "now": None}
                elif old_val is not None and new_val is not None and old_val != new_val:
                    header_changes[hdr] = {"was": old_val, "now": new_val}
            if header_changes:
                issues.append(Issue("header_drift", "warning", {"changed": header_changes}))
        avg_ms = baseline.get("avg_response_ms")
        if avg_ms and http.get("response_ms") is not None:
            if http["response_ms"] > avg_ms * 2.5 and http["response_ms"] > SLOW_MS * 0.5:
                issues.append(Issue("perf_regression", "warning",
                                    {"current_ms": http["response_ms"], "avg_ms": avg_ms,
                                     "ratio": round(http["response_ms"] / avg_ms, 1)}))
    return issues


def overall_status(issues: list[Issue]) -> str:
    keys = {i.key for i in issues}
    if keys & {"down", "tls_error"}:
        return "down"
    if any(i.severity in ("warning", "critical") for i in issues):
        return "degraded"
    return "up"


@dataclass
class Probes:
    """Replaceable in tests: real DNS and TLS are not available in CI."""
    http: Callable[[str, Settings], dict] = http_probe
    dns: Callable[[str, Settings], dict] = dns_observe
