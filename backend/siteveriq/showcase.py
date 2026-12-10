"""Public live demo for the landing page: the seeded synthetic demo run, read-only.

Enabled only when SITEVERIQ_SHOWCASE=true (the preview container and the local stack set it; production does not).
It exposes exactly one run and one monitor: the ones `siteveriq.demo_seed` created against the synthetic demo shop
and recorded in <data dir>/demo-seeded.json. Nothing here is typed by hand or estimated: every figure is read from
the stored run, its findings, its steps and the monitor's checks at request time.

What is never returned: account e-mails, names, ids of organizations or users, tokens, raw evidence JSON (it can hold
form values), or any other organization's data. Screenshots are served only if they belong to a step of that run,
and their SHA-256 is checked against the hash recorded when the step was taken.
"""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import monitoring as mon

ARTIFACT_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}\.(?:jpg|jpeg|png)$")
USAGE_KEYS = ("steps", "pages_observed", "links_checked", "browser_seconds", "blocked_requests", "ai_calls",
              "ai_input_tokens", "ai_output_tokens", "ai_cost_usd", "artifact_bytes")
# Evidence fields safe to show publicly (comparisons, not submitted form values).
EVIDENCE_KEYS = ("expected", "actual", "status", "status_code", "missing", "field", "selector", "layer")


def _path_only(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def register_showcase_routes(app: FastAPI, db, settings, billing) -> None:
    marker = settings.data_dir / "demo-seeded.json"
    art_root = settings.data_dir / "artifacts"

    def seeded() -> dict:
        if not settings.showcase:
            raise HTTPException(404, "Not found.")
        try:
            data = json.loads(marker.read_text())
        except (OSError, ValueError):
            raise HTTPException(404, "The live demo has not been recorded yet.") from None
        run_id = str(data.get("run_id") or "")
        run = db.get_run(run_id) if re.fullmatch(r"[0-9a-f]{32}", run_id) else None
        if not run:
            raise HTTPException(404, "The live demo has not been recorded yet.")
        return {"run": run, "monitor_id": str(data.get("monitor_id") or "")}

    @app.get("/api/showcase")
    def showcase():
        s = seeded()
        run = s["run"]
        steps = db.steps(run["id"])
        art_dir = art_root / run["id"]
        intact = 0
        out_steps = []
        for st in steps:
            shot = st.get("screenshot")
            ok = False
            if shot:
                p = art_dir / shot
                ok = p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == st.get("screenshot_sha256")
                intact += ok
            out_steps.append({
                "idx": st["idx"], "kind": st["outcome"].get("kind"), "title": st["outcome"].get("title"),
                "ok": st["outcome"].get("ok"), "new_findings": st["outcome"].get("new_findings", 0),
                "passed_checks": len(st["outcome"].get("passed_checks") or []),
                "path": _path_only(st.get("url")), "status_code": st.get("status_code"),
                "duration_ms": st.get("duration_ms"), "planner": st.get("planner"),
                "screenshot": shot if ok else None, "sha256": st.get("screenshot_sha256") if ok else None,
            })
        findings = []
        for f in db.findings(run["id"]):
            ev = f.get("evidence") or {}
            findings.append({
                "severity": f["severity"], "kind": f["kind"], "occurrences": f["occurrences"],
                "step_idx": f.get("step_idx"), "path": _path_only(f.get("url")),
                "text": f.get("text") or {"en": {"title": f["title"], "detail": f["detail"]}},
                "evidence": {k: ev[k] for k in EVIDENCE_KEYS if k in ev and isinstance(ev[k], (str, int, float))},
            })
        usage = run.get("usage") or {}
        monitor = None
        m = db.get_monitor(run["org_id"], s["monitor_id"]) if re.fullmatch(r"[0-9a-f]{32}", s["monitor_id"]) else None
        if m:
            checks = db.monitor_checks(run["org_id"], m["id"], 12)
            monitor = {
                "status": m["status"], "last_check_at": m["last_check_at"], "interval_min": m["interval_min"],
                "checks": [{"at": c["at"], "status": c["status"], "response_ms": c["response_ms"]} for c in checks],
                "recommendations": [
                    {"key": r["key"], "status": r["status"],
                     "change": mon.RECOMMENDATIONS.get(r["key"], {}).get("change"),
                     "rollback": mon.RECOMMENDATIONS.get(r["key"], {}).get("rollback")}
                    for r in db.recommendations(run["org_id"], m["id"])
                ],
            }
        return {
            "source": "synthetic-demo-shop",
            "run": {
                "target": "demo-shop", "status": run["status"], "stop_reason": run["stop_reason"],
                "planner": run["planner"], "created_at": run["created_at"], "started_at": run["started_at"],
                "finished_at": run["finished_at"], "max_steps": run["max_steps"], "max_seconds": run["max_seconds"],
                "max_ai_cost_usd": run["max_ai_cost_usd"],
                "usage": {k: usage[k] for k in USAGE_KEYS if isinstance(usage.get(k), (int, float))},
            },
            "steps": out_steps,
            "findings": findings,
            "evidence": {"screenshots": sum(1 for st in steps if st.get("screenshot")), "intact": intact},
            "monitor": monitor,
            "trial": {"runs": billing.rates.trial_runs, "days": billing.rates.trial_days},
        }

    @app.get("/api/showcase/artifacts/{name}")
    def showcase_artifact(name: str):
        s = seeded()
        if not ARTIFACT_NAME.match(name):
            raise HTTPException(404, "Not found.")
        step = next((st for st in db.steps(s["run"]["id"]) if st.get("screenshot") == name), None)
        base = (art_root / s["run"]["id"]).resolve()
        path = (base / name).resolve()
        if step is None or path.parent != base or not path.is_file():
            raise HTTPException(404, "Not found.")
        if hashlib.sha256(path.read_bytes()).hexdigest() != step.get("screenshot_sha256"):
            raise HTTPException(404, "Not found.")
        media = "image/png" if name.endswith(".png") else "image/jpeg"
        return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=300"})

