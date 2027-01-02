"""Turns single looks at a site into few, reliable messages: a problem is told when it lasts, once, and again when it is over."""

from __future__ import annotations

import json
from dataclasses import dataclass

WATCHED = ("strict-transport-security", "content-security-policy", "x-frame-options", "x-content-type-options", "referrer-policy", "permissions-policy")
TLS_DAYS = 14
ERROR_SHARE = 0.05
MIN_REQUESTS = 50  # fewer say nothing about a rate


@dataclass(frozen=True)
class Settings:
    """What IronEye may tune, each within limits that it cannot move."""
    interval_s: int = 60
    fail_after: int = 3
    recover_after: int = 2
    cooldown_s: int = 900

    LIMITS = {"interval_s": (30, 3600), "fail_after": (2, 20), "recover_after": (1, 20), "cooldown_s": (0, 86400)}

    @classmethod
    def read(cls, raw: object) -> "Settings":
        if not isinstance(raw, dict) or set(raw) - set(cls.LIMITS):
            raise ValueError("unknown settings")
        for k, v in raw.items():
            low, high = cls.LIMITS[k]
            if type(v) is not int or not low <= v <= high:
                raise ValueError(f"{k} is out of range")
        return cls(**raw)


def counters(body: bytes) -> tuple[int, int] | None:
    """`{"requests": 1200, "errors": 3}` of a health page: totals since the application started. Nothing else of it is used."""
    try:
        d = json.loads(body)
        r, e = d["requests"], d["errors"]
    except (ValueError, KeyError, TypeError):
        return None
    return (r, e) if type(r) is int and type(e) is int and 0 <= e <= r else None


def judge(site: dict, health: dict | None, memory: dict, covered: dict[str, str]) -> dict[str, tuple[bool | None, dict]]:
    """For every thing that is watched: well (True), not well (False), or not known (None), and the numbers behind it."""
    out: dict[str, tuple[bool | None, dict]] = {"site": (site["ok"], {"status": site["status"], "error": site["error"], "ms": site["ms"]})}
    days = site["tls_days"]
    out["certificate"] = (None if days is None else days >= TLS_DAYS, {"days": days})
    if (site["error"] or "").startswith("certificate"):
        out["certificate"] = (False, {"error": site["error"]})
    if health is None:
        out["health"] = (None, {"why": "not configured"})
        out["errors"] = (None, {"why": "not configured"})
    else:
        out["health"] = (health["status"] == 200, {"status": health["status"], "error": health["error"], "ms": health["ms"]})
        out["errors"] = error_rate(counters(health["body"]) if health["status"] == 200 else None, memory)
    if site["ok"] and site["status"] < 400:
        now = {h: site["headers"][h] for h in WATCHED if h in site["headers"]}
        if memory.get("baseline") is None:
            memory["baseline"] = now
        for h, was in memory["baseline"].items():
            if h in covered and now.get(h) == covered[h]:
                out[f"header:{h}"] = (True, {"covered": True})
            else:  # a content policy can carry a new number on every page, so only its presence is compared
                same = h in now and (h == "content-security-policy" or now[h] == was)
                out[f"header:{h}"] = (same, {"was": was[:200], "now": (now.get(h) or "")[:200] or None})
    return out


def error_rate(got: tuple[int, int] | None, memory: dict) -> tuple[bool | None, dict]:
    if got is None:
        return None, {"why": "no numbers"}
    start = memory.get("counted")
    if not start or got[0] < start[0] or got[1] < start[1]:  # the first look, or the application was started again
        memory["counted"] = list(got)
        return None, {"why": "collecting"}
    requests, errors = got[0] - start[0], got[1] - start[1]
    if requests < MIN_REQUESTS:
        return None, {"why": "too few requests", "requests": requests}
    memory["counted"] = list(got)
    share = errors / requests
    return share <= ERROR_SHARE, {"requests": requests, "errors": errors, "percent": round(share * 100, 1)}


def follow(seen: dict[str, tuple[bool | None, dict]], memory: dict, s: Settings, now: float) -> list[tuple[str, str, dict]]:
    """Counts what lasts. Returns the news: ("opened" or "recovered", key, numbers)."""
    news, all_ = [], memory.setdefault("keys", {})
    for key, (well, numbers) in seen.items():
        k = all_.setdefault(key, {"bad": 0, "good": 0, "open": False, "closed_at": None, "since": None})
        k["well"], k["numbers"], k["at"] = well, numbers, now
        if well is None:
            continue
        k["bad"], k["good"] = (0, k["good"] + 1) if well else (k["bad"] + 1, 0)
        if not well and k["bad"] == 1:
            k["since"] = now
        if not k["open"] and k["bad"] >= s.fail_after and (k["closed_at"] is None or now - k["closed_at"] >= s.cooldown_s):
            k["open"] = True
            news.append(("opened", key, numbers | {"since": k["since"], "looks": k["bad"]}))
        elif k["open"] and k["good"] >= s.recover_after:
            k["open"], k["closed_at"] = False, now
            news.append(("recovered", key, numbers))
    for key in [k for k in all_ if k.startswith("header:") and k[7:] not in (memory.get("baseline") or {})]:
        if all_.pop(key)["open"]:  # the operator said that this header is no longer expected
            news.append(("recovered", key, {"accepted": True}))
    return news
