"""Requests the security engine makes beyond the open page, sent through the isolated worker."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import security_checks

if TYPE_CHECKING:
    from .orchestrator import RunContext


def probe_paths(ctx: RunContext, origin: str) -> list[dict]:
    """Ask for well-known sensitive addresses and judge the ones that answer by what they return."""
    def head(paths: list[str]) -> list[dict]:
        return ctx.call({"cmd": "probe_paths", "base_url": origin, "paths": paths}).get("results", [])

    # Many sites answer 200 to every address. An address that cannot exist tells them apart.
    if any((r.get("status") or 500) < 400 for r in head([f"ironeye-missing-{ctx.run_id[:8]}"])):
        return []
    accessible = []
    for r in head([p for p, _desc in security_checks.SENSITIVE_PATHS]):
        if r.get("status") and r["status"] < 400:
            page = look(ctx, r["url"])
            if page:
                accessible.append({"path": r["url"].removeprefix(origin + "/"), "status": r["status"],
                                   "content_type": r.get("content_type", ""), **page})
    return security_checks.analyze_exposed_paths(accessible)


def look(ctx: RunContext, url: str) -> dict | None:
    """Whether the address redirects, and the text it finally returns. None when a normal GET is refused."""
    hop = ctx.call({"cmd": "check_links", "urls": [url]}).get("results", [])
    res = ctx.call({"cmd": "fetch_text", "url": url})
    if (res.get("status") or 0) >= 400:
        return None
    return {"redirected": any(h.get("type") == "opaqueredirect" for h in hop), "body": res.get("body")}
