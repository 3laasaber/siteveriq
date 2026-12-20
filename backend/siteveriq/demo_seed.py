"""Seed a preview deployment with demo data, through the real HTTP API (nothing is written to the database directly).

Usage (the API and the synthetic demo shop must be running, and the dev outbox enabled):

    python -m siteveriq.demo_seed --api http://127.0.0.1:8000 --shop http://127.0.0.1:8100

Everything created is real product output: the email confirmations are read from the outbox, the demo shop is
verified over HTTP, the QA run drives a real browser against the demo shop, the purchase is a sandbox payment, and
the monitor's observations come from real checks. Only synthetic people and the synthetic shop are involved.

The password for the demo accounts comes from SITEVERIQ_DEMO_PASSWORD; if unset, a random one is generated and
written (mode 0600) to <data dir>/demo-credentials.txt. The script is idempotent: a marker file stops a second run.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ORG = "Demo Store Co"
DOMAIN_SUFFIX = "demo.siteveriq.app"
PEOPLE = [("owner", "Dana Owner", None), ("admin", "Adam Admin", "admin"), ("member", "Mona Member", "member")]


class Api:
    def __init__(self, base: str, origin: str | None = None):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.origin = origin
        self.headers: dict[str, str] = {}  # e.g. the preview gate's Authorization

    def raw(self, path: str) -> bytes:
        req = urllib.request.Request(self.base + path, headers=self.headers)
        with self.opener.open(req, timeout=60) as r:
            return r.read()

    def call(self, method: str, path: str, body: dict | None = None, ok=(200, 201, 202, 204)) -> dict:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        req.add_header("X-Requested-With", "siteveriq")
        for k, v in self.headers.items():
            req.add_header(k, v)
        try:
            with self.opener.open(req, timeout=60) as r:
                raw = r.read()
                status = r.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
        if status not in ok:
            raise SystemExit(f"{method} {path} -> {status}: {raw[:300]!r}")
        return json.loads(raw) if raw else {}


def mailed_token(api: Api, email: str, kind: str) -> str:
    for _ in range(50):
        msgs = api.call("GET", f"/api/dev/outbox?to={urllib.parse.quote(email)}")["messages"]
        for m in msgs:
            if m["kind"] == kind:
                found = re.search(r"token=([A-Za-z0-9_\-%]+)", m["body"])
                if found:
                    return urllib.parse.unquote(found.group(1))
        time.sleep(0.2)
    raise SystemExit(f"no {kind} mail for {email}")


def wait_healthy(base: str, timeout: float = 90) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(base.rstrip("/") + "/api/health", timeout=3) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"API at {base} did not become healthy")


def password_for(data_dir: Path) -> str:
    pw = os.environ.get("SITEVERIQ_DEMO_PASSWORD", "").strip()
    if pw:
        return pw
    pw = "demo-" + secrets.token_urlsafe(12)
    path = data_dir / "demo-credentials.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write("".join(f"{role}@{DOMAIN_SUFFIX}  {pw}\n" for role, _, _ in PEOPLE))
    return pw


def seed(api_base: str, shop_base: str, data_dir: Path, run_steps: int = 30, log=print) -> dict:
    marker = data_dir / "demo-seeded.json"
    if marker.exists():
        log(f"demo data already present ({marker}); nothing to do")
        return json.loads(marker.read_text())
    wait_healthy(api_base)
    pw = password_for(data_dir)
    owner = Api(api_base)
    email = f"owner@{DOMAIN_SUFFIX}"

    log("1/7 owner account and organization")
    owner.call("POST", "/api/auth/register", {"email": email, "password": pw, "display_name": PEOPLE[0][1],
                                              "org_name": ORG})
    owner.call("POST", "/api/auth/verify-email", {"token": mailed_token(owner, email, "verify")})
    owner.call("PUT", "/api/org", {"name": ORG, "brand_accent": "#1f5c45",
                                   "report_footer": "Demo data: synthetic shop and people only."}, ok=(200,))

    log("2/7 teammates (invited and accepted through emailed links)")
    for role, name, org_role in PEOPLE[1:]:
        addr = f"{role}@{DOMAIN_SUFFIX}"
        owner.call("POST", "/api/org/invitations", {"email": addr, "role": org_role})
        Api(api_base).call("POST", "/api/invitations/accept",
                           {"token": mailed_token(owner, addr, "invite"), "display_name": name, "password": pw})

    log("3/7 domains: the demo shop verified over HTTP, one domain left pending")
    d = owner.call("POST", "/api/domains", {"domain": shop_base})
    urllib.request.urlopen(urllib.request.Request(shop_base.rstrip("/") + "/__fixture/verification",
                                                  data=d["instructions"]["http"]["body"].encode(), method="POST"))
    v = owner.call("POST", f"/api/domains/{d['id']}/verify", {"method": "http"})
    urllib.request.urlopen(urllib.request.Request(shop_base.rstrip("/") + "/__fixture/verification", data=b"",
                                                  method="POST"))
    if v["status"] != "verified":
        raise SystemExit(f"demo shop verification failed: {v.get('last_result')}")
    owner.call("POST", "/api/domains", {"domain": "shop.example.com"})

    log("4/7 a real QA run against the demo shop (deterministic planner)")
    run = owner.call("POST", "/api/runs", {"target_url": shop_base.rstrip("/") + "/", "max_steps": run_steps,
                                           "max_seconds": 240, "planner": "heuristic",
                                           "authorization_confirmed": True})
    end = time.time() + 300
    while time.time() < end:
        r = owner.call("GET", f"/api/runs/{run['id']}")
        if r["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(1)
    log(f"   run {run['id']}: {r['status']}, {len(r.get('findings', []))} findings")

    log("5/7 a sandbox purchase (test mode, no money moves)")
    pay = owner.call("POST", "/api/billing/checkout", {"item": "runs_25"})
    owner.call("POST", f"/api/billing/sandbox/{pay['payment']['id']}/complete", {"outcome": "succeed"})

    log("6/7 passive monitoring of the verified demo shop")
    host = urllib.parse.urlsplit(shop_base).hostname
    mon = owner.call("POST", "/api/monitors", {"domain": host, "interval_min": 60})
    csp = next((x for x in mon["recommendations"] if x["key"] == "header:csp"), None)
    if csp:
        owner.call("POST", f"/api/recommendations/{csp['id']}/approve",
                   {"note": "Demo: start in report-only mode, review reports for a week."})

    log("7/7 done")
    result = {"org": ORG, "accounts": [f"{r}@{DOMAIN_SUFFIX}" for r, _, _ in PEOPLE], "run_id": run["id"],
              "run_status": r["status"], "monitor_id": mon["monitor"]["id"], "seeded_at": time.time(),
              "password_source": "SITEVERIQ_DEMO_PASSWORD" if os.environ.get("SITEVERIQ_DEMO_PASSWORD")
              else str(data_dir / "demo-credentials.txt")}
    marker.write_text(json.dumps(result, indent=2))
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--shop", default="http://127.0.0.1:8100")
    ap.add_argument("--data-dir", default=os.environ.get("SITEVERIQ_DATA_DIR", "./.siteveriq-data"))
    ap.add_argument("--steps", type=int, default=30)
    a = ap.parse_args(argv)
    out = seed(a.api, a.shop, Path(a.data_dir).resolve(), a.steps)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
