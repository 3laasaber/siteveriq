"""Cross-platform local preview launcher (mirrors deploy/preview/start.sh without Docker).

Starts the synthetic demo shop, seeds demo data once through the real API, then serves the API with sign-up
closed and the web app on http://127.0.0.1:3000. Fixture-only, no AI key, no Stripe/SMTP credentials.
Data lives in ./.local-preview (git-ignored). For a private machine only: there is no password gate.

    python scripts/local_preview.py            # next start (run `npm run build` in web/ first)
    python scripts/local_preview.py --dev      # next dev
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
WEB = ROOT / "web"
PY = BACKEND / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def wait_http(url: str, seconds: float = 90) -> dict | None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                body = r.read()
                try:
                    return json.loads(body)
                except ValueError:
                    return {}
        except OSError:
            time.sleep(0.5)
    raise SystemExit(f"timed out waiting for {url}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true")
    ap.add_argument("--port", type=int, default=3000)
    ap.add_argument("--data-dir", default=str(ROOT / ".local-preview"))
    args = ap.parse_args()

    data = Path(args.data_dir)
    data.mkdir(parents=True, exist_ok=True)
    public = f"http://127.0.0.1:{args.port}"
    env = {k: v for k, v in os.environ.items() if k not in {
        "ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
        "SITEVERIQ_SMTP_PASSWORD"}}
    env.update({
        "PYTHONUTF8": "1",
        "SITEVERIQ_DATA_DIR": str(data),
        "SITEVERIQ_PUBLIC_URL": public,
        "SITEVERIQ_CORS_ORIGINS": f"{public},http://localhost:{args.port}",
        "SITEVERIQ_ALLOWED_PRIVATE_TARGETS": "127.0.0.1:8100",
        "SITEVERIQ_FIXTURE_ONLY": "true",
        "SITEVERIQ_SHOWCASE": "true",
        "SITEVERIQ_MAIL_BACKEND": "outbox",
        "SITEVERIQ_DEV_OUTBOX": "true",
        "SITEVERIQ_DEV_OUTBOX_DOMAINS": "demo.siteveriq.app",
        "SITEVERIQ_AI_PROVIDER": "none",
    })
    if os.name == "nt":
        # Private dev machine only: the worker runs without Linux rlimits (see worker_client.py).
        env["SITEVERIQ_DEV_WINDOWS_WORKER"] = "1"
    procs: list[subprocess.Popen] = []

    def spawn(cmd, cwd, extra=None):
        e = dict(env, **(extra or {}))
        p = subprocess.Popen(cmd, cwd=cwd, env=e)
        procs.append(p)
        return p

    try:
        spawn([str(PY), "-m", "uvicorn", "demo_shop.app:create_app", "--factory", "--host", "127.0.0.1",
               "--port", "8100", "--log-level", "critical"], BACKEND)
        wait_http("http://127.0.0.1:8100/")
        seed_api = spawn([str(PY), "-m", "uvicorn", "siteveriq.api:app_factory", "--factory", "--host",
                          "127.0.0.1", "--port", "8001", "--log-level", "warning"], BACKEND,
                         {"SITEVERIQ_ALLOW_SIGNUP": "true", "SITEVERIQ_MONITOR_SCHEDULER": "false"})
        wait_http("http://127.0.0.1:8001/api/health")
        subprocess.run([str(PY), "-m", "siteveriq.demo_seed", "--api", "http://127.0.0.1:8001", "--shop",
                        "http://127.0.0.1:8100", "--data-dir", str(data)], cwd=BACKEND, env=env, check=True)
        seed_api.terminate()
        seed_api.wait(timeout=15)
        procs.remove(seed_api)

        spawn([str(PY), "-m", "uvicorn", "siteveriq.api:app_factory", "--factory", "--host", "127.0.0.1",
               "--port", "8000", "--log-level", "warning"], BACKEND, {"SITEVERIQ_ALLOW_SIGNUP": "false"})
        h = wait_http("http://127.0.0.1:8000/api/health")
        assert h and h["fixture_only"] and not h["signup"] and not h["ai"] and h["showcase"], h
        print("API healthy:", h, flush=True)

        node = shutil.which("node") or "node"
        nextbin = str(WEB / "node_modules" / "next" / "dist" / "bin" / "next")
        mode = ["dev"] if args.dev else ["start"]
        spawn([node, nextbin, *mode, "-H", "127.0.0.1", "-p", str(args.port)], WEB)
        wait_http(f"{public}/welcome", 180)
        print(f"IronEye local preview on {public}  (demo credentials: {data / 'demo-credentials.txt'})", flush=True)
        while all(p.poll() is None for p in procs):
            time.sleep(1)
        return 1
    finally:
        for p in procs:
            if p.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
                else:
                    p.terminate()


if __name__ == "__main__":
    sys.exit(main())
