"""Export a recorded demo run for the public landing page.

The landing page's demo is never invented: this command signs in to a running instance (normally the local
preview, seeded by ``siteveriq.demo_seed`` against the synthetic demo shop), reads a finished run and the
monitor through the normal API, downloads the screenshots the findings point to, checks each one against the
SHA-256 recorded at capture time, and writes ``snapshot.json`` plus the images. It also reads the demo shop's
list of seeded defects and records, for each one, which finding (if any) caught it. A defect that no finding
matches is exported as missed.

    python -m siteveriq.demo_snapshot --api http://127.0.0.1:3300 --shop http://127.0.0.1:8100 \\
        --email owner@demo.siteveriq.app --password ... --out ../web/public/demo
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from .billing import CostRates, run_cost
from .demo_seed import Api

# Which finding kind demonstrates each seeded defect of the demo shop (demo_shop/app.py SEEDED_DEFECTS).
DEFECT_FINDINGS = {
    "cart_subtotal_ignores_quantity": ("business_logic_subtotal", None),
    "checkout_500_non_ascii_name": ("form_submit_error", None),
    "checkout_email_not_enforced": ("form_required_not_enforced", None),
    "broken_shipping_link": ("broken_link", "/shipping"),
    "missing_image_alt": ("a11y_img_alt", None),
    "phone_field_unlabelled": ("a11y_field_label", None),
    "product_js_error": ("js_error", None),
    "missing_logo_asset": ("broken_resource", "logo.png"),
}
KEEP_STEP_FIELDS = ("idx", "rationale", "url", "status_code", "duration_ms", "screenshot", "screenshot_sha256")


def _get_json(url: str, headers: dict | None = None) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=30) as r:
        return json.load(r)


def match(defects: dict, findings: list[dict]) -> list[dict]:
    out = []
    for key, text in defects.items():
        kind, hint = DEFECT_FINDINGS.get(key, (None, None))
        hit = next((f for f in findings if f["kind"] == kind
                    and (hint is None or hint in json.dumps(f, ensure_ascii=False))), None)
        out.append({"key": key, "description": text, "found": hit is not None,
                    "finding": hit["fingerprint"] if hit else None})
    return out


def export(api: Api, shop: str, out: Path, run_id: str | None, rates: CostRates, log=print) -> dict:
    runs = api.call("GET", "/api/runs")["runs"]
    run_id = run_id or next(r["id"] for r in runs if r["status"] == "completed")
    run = api.call("GET", f"/api/runs/{run_id}")
    monitors = api.call("GET", "/api/monitors")["monitors"]
    monitor = api.call("GET", f"/api/monitors/{monitors[0]['id']}") if monitors else None
    defects = _get_json(shop.rstrip("/") + "/__fixture/defects")

    out.mkdir(parents=True, exist_ok=True)
    wanted = {"step-001.jpg"} | {f["evidence"].get("screenshot") for f in run["findings"]} - {None}
    by_name = {s["screenshot"]: s for s in run["steps"] if s.get("screenshot")}
    recorded = {name: s["screenshot_sha256"] for name, s in by_name.items()}
    for f in run["findings"]:
        spot = f["evidence"].get("spot") or {}
        if spot.get("shot"):
            wanted.add(spot["shot"])
            if spot.get("sha256"):  # close-ups and phone pictures carry their own hash
                recorded[spot["shot"]] = spot["sha256"]
    for name in sorted(wanted):
        data = api.raw(f"/api/runs/{run_id}/artifacts/{name}")
        digest = hashlib.sha256(data).hexdigest()
        if digest != recorded[name]:
            raise SystemExit(f"{name}: hash {digest} does not match the recorded {recorded[name]}")
        (out / name).write_bytes(data)
        log(f"  {name}: sha256 verified")

    findings = [{k: f[k] for k in ("fingerprint", "kind", "severity", "url", "step_idx", "occurrences", "text")}
                | {"evidence": {k: v for k, v in f["evidence"].items() if k != "table"}} for f in run["findings"]]
    snapshot = {
        "provenance": {
            "exported_at": round(time.time()), "run_id": run["id"], "planner": run["planner"],
            "target": "synthetic demo shop with seeded defects (no real site was tested)",
            "created_at": run["created_at"], "finished_at": run["finished_at"],
            "note": "Recorded from a real run of the product; screenshots are verified against their recorded SHA-256.",
        },
        "score": run.get("score"),
        "run": {k: run[k] for k in ("status", "stop_reason", "max_steps", "max_seconds", "usage")},
        "cost": {"run_usd": run_cost(run["usage"], rates), "ai_usd": run["usage"].get("ai_cost_usd", 0.0),
                 "rates": {"browser_second_usd": rates.browser_second_usd, "storage_mb_usd": rates.storage_mb_usd},
                 "basis": "operator cost assumptions applied to the run's measured browser time and storage"},
        "steps": [{k: s.get(k) for k in KEEP_STEP_FIELDS} | {"kind": (s.get("outcome") or {}).get("kind"),
                                                              "new_findings": (s.get("outcome") or {}).get("new_findings", 0)}
                  for s in run["steps"]],
        "findings": findings,
        "defects": match(defects, run["findings"]),
        "monitor": None if monitor is None else {
            "status": monitor["monitor"]["status"],
            "latest": {k: (monitor.get("latest") or {}).get(k) for k in ("at", "issues")},
            "recommendations": [{"key": r["key"], "status": r["status"], "proposal": r.get("proposal"),
                                 "events": [{k: e[k] for k in ("action", "to_status", "note", "at")} for e in r["events"]]}
                                for r in monitor["recommendations"]],
        },
    }
    (out / "snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    found = sum(d["found"] for d in snapshot["defects"])
    log(f"exported run {run_id}: {len(findings)} findings, {found}/{len(defects)} seeded defects found")
    return snapshot


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", required=True, help="base URL of a running instance (the preview's web URL works)")
    ap.add_argument("--shop", default="http://127.0.0.1:8100")
    ap.add_argument("--email", default="owner@demo.siteveriq.app")
    ap.add_argument("--password", default=os.environ.get("SITEVERIQ_DEMO_PASSWORD", ""))
    ap.add_argument("--gate-password", default=os.environ.get("SITEVERIQ_PREVIEW_PASSWORD", ""))
    ap.add_argument("--run-id")
    ap.add_argument("--out", default="../web/public/demo")
    a = ap.parse_args(argv)
    api = Api(a.api, origin=a.api)
    if a.gate_password:
        api.headers["Authorization"] = "Basic " + base64.b64encode(f"preview:{a.gate_password}".encode()).decode()
    api.call("POST", "/api/auth/login", {"email": a.email, "password": a.password})
    export(api, a.shop, Path(a.out), a.run_id, CostRates.from_env())
    return 0


if __name__ == "__main__":
    sys.exit(main())
