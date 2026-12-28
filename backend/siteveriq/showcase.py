"""Public live demo for the landing page: the seeded synthetic demo run, read-only.

Ported from the alternative IronEye branches (PR #14, then PR #16) and reconciled with the committed landing
snapshot: the response has the same shape as ``web/public/demo/snapshot.json`` (see ``siteveriq.demo_snapshot``), so
the landing page shows either one with the same code.

Guarantees, each covered by ``tests/test_showcase.py``:
- **Off by default.** Only ``SITEVERIQ_SHOWCASE=true`` turns it on (the preview start script sets it, for the
  preview and local demo containers; ``preflight`` refuses it on a public deployment). When off, both routes
  answer 404.
- **Synthetic only.** It serves exactly the run and monitor that ``siteveriq.demo_seed`` recorded in
  ``<data dir>/demo-seeded.json``, and only if that run's origin is an allowed private target (the built-in demo
  shop). A marker pointing at any other run, such as a customer's real site, answers 404.
- **Nothing private.** No e-mail addresses, names, organization or user ids, run ids, tokens, submitted form
  values or full URLs (paths only). Evidence keeps a short allow-list of comparison fields.
- **Verified screenshots only.** A screenshot is listed and served only if it belongs to a step of that run and
  its SHA-256 still matches the hash recorded when the step was taken.

Every figure is read from the stored run at request time; nothing is estimated.
"""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import billing as bl
from . import monitoring as mon
from .demo_snapshot import match
from .score import run_score

ARTIFACT_NAME = re.compile(r"^step-\d{3}\.jpg$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
USAGE_KEYS = ("steps", "pages_observed", "links_checked", "browser_seconds", "elapsed_seconds", "blocked_requests",
              "ai_calls", "ai_input_tokens", "ai_output_tokens", "ai_cost_usd", "artifact_bytes")
# Evidence fields safe to show publicly (comparisons and statuses, never submitted form values).
EVIDENCE_KEYS = ("expected", "actual", "status", "status_code", "missing", "field", "selector", "layer")


def _path_only(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _without_origin(value, origin: str):
    """Text and evidence can quote full URLs (``post http://host:port/checkout``) or the bare host; keep the path."""
    if not isinstance(value, str):
        return value
    o = origin.rstrip("/")
    return value.replace(o, "").replace(urlsplit(o).netloc, "demo-shop")


def _strip_origin(text: dict, origin: str) -> dict:
    return {lang: {k: _without_origin(v, origin) for k, v in t.items()}
            for lang, t in text.items() if isinstance(t, dict)}


def _seeded_defects() -> dict:
    try:
        from demo_shop.app import SEEDED_DEFECTS
    except ImportError:  # an installation without the demo shop: report no defect list rather than invent one
        return {}
    return dict(SEEDED_DEFECTS)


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
        run = db.get_run(run_id) if HEX32.match(run_id) else None
        if not run or urlsplit(run["origin"]).netloc.lower() not in settings.allowed_private_targets:
            raise HTTPException(404, "The live demo has not been recorded yet.")
        return {"run": run, "monitor_id": str(data.get("monitor_id") or "")}

    def intact(run_id: str, step: dict) -> bool:
        name = step.get("screenshot")
        if not name or not ARTIFACT_NAME.match(name):
            return False
        p = art_root / run_id / name
        return p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == step.get("screenshot_sha256")

    @app.get("/api/showcase")
    def showcase():
        s = seeded()
        run = s["run"]
        steps = db.steps(run["id"])
        ok = {st["idx"] for st in steps if intact(run["id"], st)}
        raw_findings = db.findings(run["id"])
        shots_by_idx = {st["idx"]: st["screenshot"] for st in steps if st["idx"] in ok}
        findings = []
        for f in raw_findings:
            ev = f.get("evidence") or {}
            safe = {k: _without_origin(ev[k], run["origin"]) for k in EVIDENCE_KEYS
                    if isinstance(ev.get(k), (str, int, float))}
            if f.get("step_idx") in shots_by_idx:
                safe["screenshot"] = shots_by_idx[f["step_idx"]]
            findings.append({
                "fingerprint": f["fingerprint"], "kind": f["kind"], "severity": f["severity"],
                "url": _path_only(f.get("url")), "step_idx": f.get("step_idx"), "occurrences": f["occurrences"],
                "text": _strip_origin(f.get("text") or {"en": {"title": f["title"], "detail": f["detail"]}},
                                      run["origin"]),
                "evidence": safe,
            })
        usage = {k: v for k, v in (run.get("usage") or {}).items() if k in USAGE_KEYS and isinstance(v, (int, float))}
        monitor = None
        m = db.get_monitor(run["org_id"], s["monitor_id"]) if HEX32.match(s["monitor_id"]) else None
        if m:
            recs = []
            for r in db.recommendations(run["org_id"], m["id"]):
                spec = mon.RECOMMENDATIONS.get(r["key"])
                recs.append({"key": r["key"], "status": r["status"],
                             "proposal": {"change": spec["change"], "rollback": spec["rollback"]} if spec else None})
            monitor = {"status": m["status"], "recommendations": recs}
        return {
            "live": True,
            "provenance": {
                "planner": run["planner"], "created_at": run["created_at"], "finished_at": run["finished_at"],
                "target": "synthetic demo shop with seeded defects (no real site was tested)",
            },
            "score": run_score(run, (f["severity"] for f in raw_findings)),
            "run": {"status": run["status"], "stop_reason": run["stop_reason"], "max_steps": run["max_steps"],
                    "max_seconds": run["max_seconds"], "usage": usage},
            "cost": {"run_usd": bl.run_cost(usage, billing.rates), "ai_usd": usage.get("ai_cost_usd", 0.0)},
            "steps": [{
                "idx": st["idx"], "kind": (st.get("outcome") or {}).get("kind"), "url": _path_only(st.get("url")),
                "status_code": st.get("status_code"), "duration_ms": st.get("duration_ms"),
                "new_findings": (st.get("outcome") or {}).get("new_findings", 0),
                "screenshot": st["screenshot"] if st["idx"] in ok else None,
                "screenshot_sha256": st.get("screenshot_sha256") if st["idx"] in ok else None,
            } for st in steps],
            "findings": findings,
            # Matched against the full stored findings (the hints can sit in fields not returned above).
            "defects": match(_seeded_defects(), raw_findings),
            "evidence": {"screenshots": sum(1 for st in steps if st.get("screenshot")), "intact": len(ok)},
            "monitor": monitor,
        }

    @app.get("/api/showcase/artifacts/{name}")
    def showcase_artifact(name: str):
        s = seeded()
        if not ARTIFACT_NAME.match(name):
            raise HTTPException(404, "Not found.")
        step = next((st for st in db.steps(s["run"]["id"]) if st.get("screenshot") == name), None)
        if step is None or not intact(s["run"]["id"], step):
            raise HTTPException(404, "Not found.")
        return FileResponse(art_root / s["run"]["id"] / name, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=300"})
