"""Where a problem stands, in one word that a report, a page and a program can all use.

confirmed       it was measured, or it happened again in a new browser session
suspected       an AI model says so and nothing measured proves it
unverified      it was seen once and could not be shown again
false_positive  a person, or a second look, decided that it is no problem
fixed           the same check ran again on the same page after a repair and found nothing
regression      it was gone before (a check or a scan showed that) and it is back
"""
from __future__ import annotations

from urllib.parse import urlsplit

STANDINGS = ("confirmed", "suspected", "unverified", "false_positive", "fixed", "regression")
LOOK_BACK = 5  # earlier scans that are compared
UNPROVED = {"opinion": "suspected", "not_sure": "suspected"}  # every other reason: it was not shown twice


def _step(steps: list[dict], finding: dict) -> tuple | None:
    """What was done when the finding was made. None when the scan keeps no step for it."""
    s = next((s for s in steps if s["idx"] == finding.get("step_idx")), None)
    return _did(s) if s else None


def _did(s: dict) -> tuple:
    a = s["action"]
    return a.get("type"), a.get("label") if a.get("type") not in ("goto", "visit") else None, a.get("role"), urlsplit(s.get("url") or "").path


def came_back(finding: dict, steps: list[dict], earlier: list) -> bool:
    """`earlier`: the scans before this one, newest first, as (findings by fingerprint, steps, second looks). A scan that did not
    do the same thing on the same page says nothing about whether the problem was gone."""
    did, gone = _step(steps, finding), False
    for found, their_steps, looks in earlier:
        if finding["fingerprint"] in found:
            return gone or (looks.get(finding["fingerprint"]) or {}).get("verdict") == "closed"
        gone = gone or did is not None and any(_did(s) == did for s in their_steps)
    return False


def of_finding(finding: dict, look: dict | None = None, mark: dict | None = None, back: bool = False) -> str:
    if mark:
        return "false_positive"
    if look and look.get("verdict") == "closed":
        return "fixed"
    if (finding.get("evidence") or {}).get("proof") == "ai_reviewed":
        return "suspected"
    return "regression" if back else "confirmed"


def of_suspect(s: dict) -> str:
    """A suspicion of the agent that did not become a finding."""
    if s["status"] == "rejected":
        return "false_positive"
    return "confirmed" if s["status"] == "confirmed" else UNPROVED.get(s.get("why") or "", "unverified")


def apply(run: dict, findings: list[dict], steps: list[dict], db, org_id: str) -> list[dict]:
    """Adds `standing` (and `mark`, when a person decided) to every finding and suspicion of a run."""
    looks, marks = db.rechecks(run["id"], org_id), db.marks(org_id, run["origin"])
    done = run["status"] not in ("queued", "running")  # a page follows a running scan: the past can wait until the end
    before = [({f["fingerprint"] for f in db.findings(r["id"])}, db.steps(r["id"]), db.rechecks(r["id"], org_id))
              for r in db.runs_before(org_id, run, LOOK_BACK)] if findings and done else []
    for f in findings:
        mark = marks.get(f["fingerprint"])
        f["standing"] = of_finding(f, looks.get(f["fingerprint"]), mark, came_back(f, steps, before))
        if mark:
            f["mark"] = mark
    for s in (run.get("agent") or {}).get("suspects") or []:
        s["standing"] = of_suspect(s)
    return findings
