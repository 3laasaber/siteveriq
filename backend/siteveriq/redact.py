"""A copy of a report that can be shown to others. It is built from what is known to be ours: results, numbers and our own sentences.

Nothing that the site wrote, that was typed into it or that names a person, an address or a page is copied, so nothing has to be
found and taken out. Whatever a later version adds to the report stays out of this copy until it is listed here.
"""

from __future__ import annotations

from .messages import MESSAGES, localized, render

NOTE = "Only results, numbers and IronEye's own sentences. Addresses, page texts, entered data, pictures and names are not in this copy."
USED = ("steps", "pages_audited", "links_checked", "tests_run", "tests_unclear", "ai_calls", "ai_cost_usd")
CHECK = ("id", "weight", "text", "result", "pages", "of", "why", "worst")
AREA = ("id", "weight", "name", "state", "state_text", "score", "limited_to", "coverage", "counts", "reasons", "limit")
SAFE_WORDS = ("header",)  # the name of a header of the web's standards, never the site's


def _some(d: dict, keys: tuple) -> dict:
    return {k: d[k] for k in keys if k in d}


def _finding(f: dict, n: int) -> dict:
    """Our sentences about this kind of problem. What was seen on the page is left out."""
    texts = localized(f)
    given = f.get("params") if isinstance(f.get("params"), dict) else {}
    params = {k: v if isinstance(v, (int, float, dict)) or k in SAFE_WORDS else "…" for k, v in given.items()}
    msg = f["msg"] if f.get("msg") in MESSAGES else f.get("kind")
    out = {"n": n, **_some(f, ("kind", "engine", "severity", "standing", "occurrences"))}
    return out | {lang: {"title": render(msg, params, lang)[0], **_some(own, ("why", "fix"))} for lang, own in texts.items()}


def redacted(report: dict) -> dict:
    run, areas = report.get("run") or {}, report.get("areas") or {}
    number = {f["fingerprint"]: n for n, f in enumerate(report.get("findings") or [], 1)}
    started, finished = run.get("started_at"), run.get("finished_at")
    return {
        "schema": "siteveriq.report-for-others.v1", "generator": report.get("generator"), "redacted": NOTE,
        "run": {**_some(run, ("planner", "status", "stop_reason")), "seconds": round(finished - started) if started and finished else None,
                "used": _some(run.get("usage") or {}, USED), "with_model": bool((run.get("usage") or {}).get("ai_calls"))},
        "overall": _some(areas.get("overall") or {}, ("score", "withheld", "areas", "weights", "coverage")),
        "rules": areas.get("rules"), "method": areas.get("method"), "counts": areas.get("counts"),
        "areas": [{**_some(a, AREA), "checks": [{**_some(c, CHECK), "problems": sorted(number[x] for x in c.get("findings") or [] if x in number)} for c in a["checks"]]}
                  for a in areas.get("areas") or [] if isinstance(a, dict)],
        "found_and_used": [_some(r, ("group", "name", "total", "results")) for r in (areas.get("tried") or {}).get("rows") or []],
        "problems": [_finding(f, n) for n, f in enumerate(report.get("findings") or [], 1)],
        "notes": report.get("notes"),
    }
