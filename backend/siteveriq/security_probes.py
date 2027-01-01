"""Requests the security engine makes beyond the open page: TLS, well-known addresses, robots.txt and sitemaps.

They are not essential, so a failure never stops the scan, but it is always recorded (not_run.py).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from . import search_checks, security_checks
from .not_run import record
from .scope import same_origin

if TYPE_CHECKING:
    from .orchestrator import RunContext

MIN_SECONDS = 10  # no new group of requests is started with less time than this left
GROUP = 5  # addresses per worker command: each may take 5 s, and a command over its time limit kills the worker
MAX_SITEMAPS = 3


def _error(exc: Exception) -> str:
    return f"{exc.__class__.__name__}: {exc}"[:200]


def _refused(status: int | None) -> bool:
    """A clear "not here for you". Too many requests (429) and server errors say nothing about the address."""
    return status is not None and 400 <= status < 500 and status != 429


def check_tls(ctx: RunContext) -> list[dict]:
    try:
        found = security_checks.analyze_tls(ctx.target, ctx.remaining(10.0))
        ctx.site_ran.add("tls")
        return found
    except Exception as exc:
        record(ctx, "tls", "failed", [ctx.target.origin], _error(exc))
        return []


def probe_paths(ctx: RunContext, origin: str) -> list[dict]:
    """Ask for well-known sensitive addresses and judge the ones that answer by what they return."""
    def head(paths: list[str]) -> list[dict]:
        res = ctx.call({"cmd": "probe_paths", "base_url": origin, "paths": paths})
        if not res.get("ok"):
            raise RuntimeError(res.get("error"))
        return res["results"]

    def redirects(url: str) -> bool:
        return any(r.get("type") == "opaqueredirect" for r in ctx.call({"cmd": "check_links", "urls": [url]})["results"])

    paths = [p for p, _desc in security_checks.SENSITIVE_PATHS]
    if ctx.meter.remaining_seconds <= MIN_SECONDS:
        record(ctx, "paths", "time", [f"{origin}/{p}" for p in paths])
        return []
    try:
        # Many sites answer 200 to every address. An address that cannot exist tells them apart.
        if any((r.get("status") or 500) < 400 for r in head([f"ironeye-missing-{ctx.run_id[:8]}"])):
            record(ctx, "paths", "answers_everything", [origin + "/"])
            return []
    except Exception as exc:
        record(ctx, "paths", "failed", [origin + "/"], _error(exc))
        return []

    accessible, failed, late, error = [], [], [], None
    for i in range(0, len(paths), GROUP):
        group = [f"{origin}/{p}" for p in paths[i:i + GROUP]]
        if ctx.meter.remaining_seconds <= MIN_SECONDS:
            late += group
            continue
        try:
            for r in head(paths[i:i + GROUP]):
                url, status = r["url"], r.get("status")
                if status is not None and status < 400:
                    page = ctx.call({"cmd": "fetch_text", "url": url})
                    if "body" in page:
                        accessible.append({"path": url.removeprefix(origin + "/"), "status": status,
                                           "content_type": r.get("content_type", ""), "body": page["body"],
                                           "redirected": redirects(url)})
                    status = page.get("status")
                    answered = "body" in page or _refused(status)
                else:
                    # A redirect to another site cannot be followed here, but it is an answer.
                    answered = _refused(status) or (status is None and redirects(url))
                if not answered:
                    failed.append(url)
                    error = error or r.get("error") or (f"HTTP {status}" if status else None)
                group.remove(url)
        except Exception as exc:
            failed += group  # what was left of it
            error = error or _error(exc)
    if failed:
        record(ctx, "paths", "failed", failed, error)
    if late:
        record(ctx, "paths", "time", late)
    if not failed and not late:
        ctx.site_ran.add("paths")
    return security_checks.analyze_exposed_paths(accessible)


def read_robots(ctx: RunContext, origin: str) -> list[dict]:
    """robots.txt and the first sitemaps it names."""
    def fetch(check: str, url: str) -> str | None:
        """The text, "" when the site says there is none, None when that is not known."""
        if ctx.meter.remaining_seconds <= MIN_SECONDS:
            record(ctx, check, "time", [url])
            return None
        try:
            res = ctx.call({"cmd": "fetch_text", "url": url})
        except Exception as exc:
            res = {"error": _error(exc)}
        if res.get("ok"):
            return res.get("body") or ""
        if check == "robots" and res.get("status") in (404, 410):
            return ""
        record(ctx, check, "failed", [url], res.get("error") or f"HTTP {res.get('status')}")
        return None

    body = fetch("robots", origin + "/robots.txt")
    if body is None:
        return []
    ctx.site_ran.add("robots")
    findings, sitemaps = security_checks.analyze_robots_txt(body, origin)
    if not sitemaps and ctx.meter.remaining_seconds > MIN_SECONDS:  # none is named: it may stand at the usual address
        url = origin + "/sitemap.xml"
        try:
            res = ctx.call({"cmd": "fetch_text", "url": url})
        except Exception as exc:
            res = {"error": _error(exc)}
        if res.get("ok") and "<" in (res.get("body") or "")[:200] and re.search(r"<(?:urlset|sitemapindex)\b", res["body"]):
            sitemaps = [url]
        elif res.get("ok") or res.get("status") in (404, 410):
            ctx.site_ran.add("sitemap")
            findings.append(search_checks.no_sitemap(origin))
        else:
            record(ctx, "sitemap", "failed", [url], res.get("error") or f"HTTP {res.get('status')}")
    inside = [u for u in sitemaps if same_origin(u, ctx.target)]
    outside = [u for u in sitemaps if u not in inside]
    if outside:
        record(ctx, "sitemap", "out_of_scope", outside[:20])
    if inside[MAX_SITEMAPS:]:
        record(ctx, "sitemap", "limit", inside[MAX_SITEMAPS:][:20])
    for url in inside[:MAX_SITEMAPS]:
        text = fetch("sitemap", url)
        if text is not None:
            ctx.site_ran.add("sitemap")
        findings += security_checks.analyze_sitemap(text or "", url, origin)
    return findings
