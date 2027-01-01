"""The one score of a scan, as areas.py works it out, for lists, mails and the dashboard.

A scan that is over does not change any more, so its score is worked out once and kept with its usage numbers. What people mark later
("no problem") and later second looks change how a finding is shown, never the score of the scan that made it."""

from __future__ import annotations

from . import areas
from .db import TERMINAL
from .not_run import checks_not_run


def _as_found(findings: list[dict]) -> list[dict]:
    return [f | {"standing": "suspected" if (f.get("evidence") or {}).get("proof") == "ai_reviewed" else "confirmed"} for f in findings]


def evaluate(db, run: dict) -> tuple[dict, list[dict], list[dict]]:
    """(report, findings, events) as the scan itself saw it."""
    findings, events = _as_found(db.findings(run["id"])), db.events(run["id"])
    return areas.evaluate(run, findings, db.steps(run["id"]), events, checks_not_run(events), now=run.get("finished_at")), findings, events


def scored(db, run: dict) -> dict:
    """{"value": 0..100 or None, "withheld": why not, "areas": {area: score}}"""
    kept = (run.get("usage") or {}).get("score")
    if kept and kept["method"] == areas.METHOD:
        return kept
    if run["status"] not in TERMINAL:
        return {"method": areas.METHOD, "value": None, "withheld": ["unfinished"], "areas": {}}
    report, _, _ = evaluate(db, run)
    kept = {"method": areas.METHOD, "value": report["overall"]["score"], "withheld": [w["id"] for w in report["overall"]["withheld"]],
            "areas": {a["id"]: a["score"] for a in report["areas"] if a["score"] is not None}}
    run["usage"] = {**(run.get("usage") or {}), "score": kept}
    db.update_run(run["id"], usage=run["usage"])
    return kept


def change(db, old: dict, new: dict) -> dict:
    """Before and after: what the newer scan looked at again, and the scores when both did the same work."""
    (was, before, _), (now, after, events) = evaluate(db, old), evaluate(db, new)
    return areas.compare(was, now, before, after, events)
