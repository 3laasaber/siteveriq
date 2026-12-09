"""Isolated browser worker.

Runs as a separate OS process (see worker_client.py) with a stripped
environment, its own temporary HOME and its own process group. It speaks a
JSON-lines protocol on stdin/stdout and never sees API keys or the database.

Egress controls (defence in depth, all outside any AI prompt):
1. Chromium DNS is pinned: only the validated target host resolves, to the
   validated address; every other hostname fails to resolve.
2. Every request/websocket from the browser context is routed through a
   handler that aborts anything not on the target origin.
3. Service workers are blocked so they cannot bypass routing; downloads are
   refused.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

OBSERVE_JS = (Path(__file__).parent / "observe.js").read_text(encoding="utf-8")

CHROMIUM_ARGS = [
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-domain-reliability",
    "--disable-client-side-phishing-detection",
    "--no-pings",
    "--no-first-run",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-features=InterestFeedContentSuggestions,Translate,OptimizationHints,MediaRouter",
]


def _origin_tuple(url: str) -> tuple[str, str, int]:
    p = urlsplit(url)
    scheme = p.scheme.lower()
    port = p.port if p.port is not None else (443 if scheme == "https" else 80 if scheme == "http" else 0)
    return scheme, (p.hostname or "").lower().rstrip("."), port


class Worker:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.origin = _origin_tuple(cfg["origin"])
        self.ws_origin = ("wss" if self.origin[0] == "https" else "ws", self.origin[1], self.origin[2])
        self.artifact_dir = Path(cfg["artifact_dir"])
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        self.nav_timeout = int(cfg.get("nav_timeout_ms", 15000))
        self.shot_seq = 0
        self._reset_signals()
        self.pw = sync_playwright().start()
        args = CHROMIUM_ARGS + [f"--host-resolver-rules={cfg['host_resolver_rules']}"]
        self.browser = self.pw.chromium.launch(headless=True, args=args)
        self.context = self.browser.new_context(
            viewport={"width": int(cfg.get("viewport_w", 1280)), "height": int(cfg.get("viewport_h", 800))},
            service_workers="block",
            accept_downloads=False,
            locale=cfg.get("locale", "en-US"),
            java_script_enabled=True,
            bypass_csp=False,
            ignore_https_errors=False,
        )
        self.context.route("**/*", self._route)
        self.context.route_web_socket(lambda u: True, self._route_ws)
        self.page = self.context.new_page()
        self.page.set_default_timeout(self.nav_timeout)
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda err: self.signals["page_errors"].append(str(err)[:500]))
        self.page.on("response", self._on_response)
        self.page.on("requestfailed", self._on_failed)
        self.page.on("dialog", lambda d: d.dismiss())
        self.page.on("popup", lambda p: p.close())

    # signals
    def _reset_signals(self) -> None:
        self.signals = {
            "console_errors": [],
            "page_errors": [],
            "bad_responses": [],
            "failed_requests": [],
            "blocked_requests": [],
            "main_status": None,
        }

    def _in_scope(self, url: str) -> bool:
        return _origin_tuple(url) == self.origin

    def _route(self, route) -> None:
        url = route.request.url
        if self._in_scope(url):
            route.continue_()
        else:
            if len(self.signals["blocked_requests"]) < 100:
                self.signals["blocked_requests"].append(
                    {"url": url[:500], "resource_type": route.request.resource_type, "layer": "route"}
                )
            route.abort("blockedbyclient")

    def _route_ws(self, ws) -> None:
        if _origin_tuple(ws.url) == self.ws_origin:
            ws.connect_to_server()
        else:
            self.signals["blocked_requests"].append({"url": ws.url[:500], "resource_type": "websocket", "layer": "route"})
            ws.close()

    def _on_console(self, msg) -> None:
        if msg.type == "error" and len(self.signals["console_errors"]) < 50:
            text = msg.text[:500]
            # Our own egress blocks surface as console noise; they are reported separately.
            if "ERR_BLOCKED_BY_CLIENT" in text or "ERR_NAME_NOT_RESOLVED" in text:
                return
            self.signals["console_errors"].append(text)

    def _on_response(self, resp) -> None:
        req = resp.request
        if req.is_navigation_request() and req.frame == self.page.main_frame:
            self.signals["main_status"] = resp.status
        elif resp.status >= 400 and len(self.signals["bad_responses"]) < 50:
            self.signals["bad_responses"].append(
                {"url": resp.url[:500], "status": resp.status, "resource_type": req.resource_type}
            )

    def _on_failed(self, req) -> None:
        failure = req.failure or ""
        if "ERR_BLOCKED_BY_CLIENT" in failure:
            return
        if not self._in_scope(req.url):
            # Redirect follow-ups bypass route handlers; the pinned resolver stops them.
            if len(self.signals["blocked_requests"]) < 100:
                self.signals["blocked_requests"].append(
                    {"url": req.url[:500], "resource_type": req.resource_type, "layer": "dns_pin"}
                )
            return
        if len(self.signals["failed_requests"]) < 50:
            self.signals["failed_requests"].append(
                {"url": req.url[:500], "failure": failure[:200], "resource_type": req.resource_type}
            )

    # helpers
    def _settle(self) -> None:
        try:
            self.page.wait_for_load_state("load", timeout=self.nav_timeout)
        except PlaywrightTimeout:
            pass
        try:
            self.page.wait_for_load_state("networkidle", timeout=3000)
        except PlaywrightTimeout:
            pass

    def _screenshot(self) -> dict:
        self.shot_seq += 1
        name = f"step-{self.shot_seq:03d}.jpg"
        path = self.artifact_dir / name
        try:
            data = self.page.screenshot(type="jpeg", quality=60, full_page=False, animations="disabled")
        except PlaywrightError as exc:
            return {"screenshot": None, "screenshot_error": str(exc)[:200]}
        path.write_bytes(data)
        return {"screenshot": name, "screenshot_sha256": hashlib.sha256(data).hexdigest(), "screenshot_bytes": len(data)}

    def _observation(self) -> dict:
        try:
            obs = self.page.evaluate(OBSERVE_JS)
        except PlaywrightError as exc:
            obs = {"url": self.page.url, "observe_error": str(exc)[:300]}
        obs.update(self._screenshot())
        obs["signals"] = self.signals
        return obs

    # commands
    def goto(self, url: str) -> dict:
        self._reset_signals()
        error = None
        if not self._in_scope(url):
            return {"ok": False, "error": "out_of_scope", "observation": None}
        try:
            resp = self.page.goto(url, wait_until="load", timeout=self.nav_timeout)
            if resp is not None:
                self.signals["main_status"] = resp.status
        except PlaywrightError as exc:
            error = str(exc).splitlines()[0][:300]
        self._settle()
        return {"ok": error is None, "error": error, "observation": self._observation()}

    def click(self, selector: str) -> dict:
        self._reset_signals()
        error = None
        try:
            self.page.locator(selector).first.click(timeout=5000)
        except PlaywrightError as exc:
            error = str(exc).splitlines()[0][:300]
        self._settle()
        return {"ok": error is None, "error": error, "observation": self._observation()}

    def fill_submit(self, form_selector: str, values: dict, submit_selector: str | None) -> dict:
        """Fill fields (value None = leave empty) and submit. Reports native validation."""
        self._reset_signals()
        url_before = self.page.url
        form = self.page.locator(form_selector).first
        fill_errors = []
        for sel, value in values.items():
            loc = self.page.locator(sel).first
            try:
                kind = loc.evaluate("e => e.tagName.toLowerCase() + ':' + (e.type || '').toLowerCase()")
                if kind.startswith("select"):
                    if value is not None:
                        loc.select_option(str(value), timeout=3000)
                elif kind.endswith(":checkbox") or kind.endswith(":radio"):
                    if value:
                        loc.check(timeout=3000)
                else:
                    loc.fill("" if value is None else str(value), timeout=3000)
            except PlaywrightError as exc:
                fill_errors.append({"selector": sel, "error": str(exc).splitlines()[0][:200]})
        try:
            validity = form.evaluate(
                "f => ({valid: f.checkValidity(), novalidate: f.noValidate, invalid: [...f.elements].filter(e => e.willValidate && !e.validity.valid)"
                ".map(e => ({name: e.name, message: e.validationMessage})).slice(0, 10)})"
            )
        except PlaywrightError as exc:
            validity = {"valid": None, "invalid": [], "error": str(exc)[:200]}
        submitted = False
        error = None
        # A form with novalidate submits regardless of constraints, exactly as for a real user.
        if validity.get("valid") is not False or validity.get("novalidate"):
            try:
                if submit_selector:
                    self.page.locator(submit_selector).first.click(timeout=5000)
                else:
                    form.evaluate("f => f.requestSubmit ? f.requestSubmit() : f.submit()")
                submitted = True
            except PlaywrightError as exc:
                error = str(exc).splitlines()[0][:300]
        self._settle()
        obs = self._observation()
        return {
            "ok": error is None,
            "error": error,
            "submitted": submitted,
            "native_validation": validity,
            "fill_errors": fill_errors,
            "navigated": self.page.url != url_before or self.signals["main_status"] is not None,
            "observation": obs,
        }

    def check_links(self, urls: list[str]) -> dict:
        """Fetch in-scope URLs from inside the page so the same egress routing applies."""
        urls = [u for u in urls if self._in_scope(u)][:100]
        results = self.page.evaluate(
            """async (urls) => {
                const out = [];
                for (const u of urls) {
                  try {
                    const ctl = new AbortController();
                    const t = setTimeout(() => ctl.abort(), 8000);
                    const r = await fetch(u, {method: 'GET', redirect: 'manual', credentials: 'omit', cache: 'no-store', signal: ctl.signal});
                    clearTimeout(t);
                    out.push({url: u, status: r.status, type: r.type});
                  } catch (e) { out.push({url: u, status: null, error: String(e).slice(0, 200)}); }
                }
                return out;
            }""",
            urls,
        )
        return {"ok": True, "results": results}

    def close(self) -> None:
        try:
            self.context.close()
            self.browser.close()
        finally:
            self.pw.stop()


def main() -> int:
    proto = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1, encoding="utf-8")
    sys.stdout = sys.stderr  # nothing but protocol lines may reach the real stdout

    def send(obj: dict) -> None:
        proto.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proto.flush()

    worker: Worker | None = None
    started = time.monotonic()
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            send({"ok": False, "error": "bad_json"})
            continue
        cmd = msg.get("cmd")
        try:
            if cmd == "init":
                worker = Worker(msg["config"])
                send({"ok": True, "pid": os.getpid()})
            elif worker is None:
                send({"ok": False, "error": "not_initialized"})
            elif cmd == "goto":
                send(worker.goto(msg["url"]))
            elif cmd == "click":
                send(worker.click(msg["selector"]))
            elif cmd == "fill_submit":
                send(worker.fill_submit(msg["form"], msg.get("values", {}), msg.get("submit")))
            elif cmd == "check_links":
                send(worker.check_links(msg.get("urls", [])))
            elif cmd == "close":
                worker.close()
                worker = None
                send({"ok": True, "wall_seconds": round(time.monotonic() - started, 3), "rss_kb": _rss_kb()})
                return 0
            else:
                send({"ok": False, "error": f"unknown_command:{cmd}"})
        except Exception as exc:  # report, never crash silently
            send({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
    if worker is not None:
        worker.close()
    return 0


def _rss_kb() -> int | None:
    try:
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
