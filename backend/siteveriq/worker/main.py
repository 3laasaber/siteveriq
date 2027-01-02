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
import queue
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from siteveriq.worker import keyboard
from siteveriq.worker.agent_ops import MAX_TABS, AgentOps

OBSERVE_JS = (Path(__file__).parent / "observe.js").read_text(encoding="utf-8")
AXE_JS = Path(__file__).parent / "axe.min.js"  # axe-core, MPL 2.0, unchanged
AUDIT_JS = (Path(__file__).parent / "audit.js").read_text(encoding="utf-8")
AXE_RUN = """Promise.race([
  axe.run(document, {runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"], resultTypes: ["violations"], iframes: false}).then((r) => ({
    version: axe.version,
    violations: r.violations.slice(0, 40).map((v) => ({rule: v.id, impact: v.impact, count: v.nodes.length,
      nodes: v.nodes.slice(0, 5).map((n) => ({selector: String([].concat(n.target[0]).pop()).slice(0, 300), html: n.html.slice(0, 200), why: (n.failureSummary || "").slice(0, 300)}))}))})),
  new Promise((_, no) => setTimeout(() => no(new Error("axe took longer than 7 s")), 7000)),
])"""
SECURITY_OBSERVE_JS = (Path(__file__).parent / "security_observe.js").read_text(encoding="utf-8")
PERFORMANCE_OBSERVE_JS = (Path(__file__).parent / "performance_observe.js").read_text(encoding="utf-8")
PHONE = {"width": 390, "height": 844}
TABLET = {"width": 820, "height": 1180}
MAX_LAYOUT_SHOTS = 3  # per page; texts over each other or cut off, at any of the three widths
MAX_FOCUS_SHOTS_PER_STEP = 4
MAX_FOCUS_SHOTS = 120

# Where each target is inside the current viewport, as fractions of it. An element without a size (a picture that
# failed to load) is represented by its nearest ancestor that has one.
LOCATE_JS = """(targets) => {
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const fold = (s) => (s || "").toLowerCase().replace(/[^\\p{L}\\p{N}]+/gu, "");
  // The smallest elements that show the text. Shown twice: the one beside `near`, or no honest answer.
  const showing = (text, near) => {
    const q = fold(text), out = [];
    if (q.length < 3) return null;
    const has = (e) => e.getClientRects().length > 0 && fold(e.innerText).includes(q);
    const down = (e) => {
      const kids = [...e.children].filter(has);
      if (kids.length) kids.forEach(down);
      else if (e !== document.body) out.push(e);
    };
    if (document.body && fold(document.body.innerText).includes(q)) down(document.body);
    if (out.length < 2) return out[0] || null;
    const n = fold(near);
    for (let up = out.slice(), i = 0; n && i < 4; i++) {
      const beside = out.filter((_, j) => up[j] && up[j] !== document.body && fold(up[j].innerText).includes(n));
      if (beside.length) return beside.length === 1 ? beside[0] : null;
      up = up.map((e) => e && e.parentElement);
    }
    return null;
  };
  return targets.map((t) => {
    let el = null;
    try {
      el = t.text ? showing(t.text, t.near) : t.form !== undefined ? document.forms[t.form] : t.selector ? document.querySelector(t.selector)
        : [...document.querySelectorAll("img,script,source")].find((e) => e.src === t.src || e.currentSrc === t.src);
    } catch (e) { return null; }
    let r = el && el.getBoundingClientRect();
    while (el && (r.width < 2 || r.height < 2) && el.parentElement && el.parentElement !== document.body) {
      el = el.parentElement;
      r = el.getBoundingClientRect();
    }
    if (!el || r.width < 2 || r.height < 2 || el === document.body || el === document.documentElement) return null;
    const x0 = Math.max(0, r.left), y0 = Math.max(0, r.top), x1 = Math.min(vw, r.right), y1 = Math.min(vh, r.bottom);
    const shown = Math.max(0, x1 - x0) * Math.max(0, y1 - y0);
    const most = Math.min(r.width, vw) * Math.min(r.height, vh);
    return { inView: shown >= 0.9 * most, top: r.top + scrollY, height: r.height,
             box: { x: x0 / vw, y: y0 / vh, w: Math.max(0, x1 - x0) / vw, h: Math.max(0, y1 - y0) / vh } };
  });
}"""

AGENT_COMMANDS = {"observe_full", "live_start", "new_session", "use_session", "agent_observe", "act", "fetch_as_user", "fetch_file", "has", "hidden_acts", "user_input"}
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


class Worker(AgentOps):
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.origin = _origin_tuple(cfg["origin"])
        self.ws_origin = ("wss" if self.origin[0] == "https" else "ws", self.origin[1], self.origin[2])
        self.artifact_dir = Path(cfg["artifact_dir"])
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        self.nav_timeout = int(cfg.get("nav_timeout_ms", 15000))
        self.shot_seq = int(cfg.get("first_shot", 0))
        self.extra_seq = {"focus": 0, "mobile": 0}
        self.layout_shown: set[tuple] = set()
        self._reset_signals()
        self.pw = sync_playwright().start()
        args = CHROMIUM_ARGS + [f"--host-resolver-rules={cfg['host_resolver_rules']}"]
        self.browser = self.pw.chromium.launch(headless=True, args=args)
        self._open_context()

    def _open_context(self) -> None:
        cfg = self.cfg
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
        self.tabs = [self.page]
        self._wire(self.page)

    def _wire(self, page) -> None:
        page.set_default_timeout(self.nav_timeout)
        page.on("console", self._on_console)
        page.on("pageerror", self._on_page_error)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_failed)
        page._iye_under_way = under_way = set()
        # Requests of the page before it may never report an end.
        page.on("framenavigated", lambda f: under_way.clear() if f == page.main_frame else None)
        page.on("request", lambda r: under_way.add(r) if r.resource_type != "eventsource" and not r.is_navigation_request() else None)
        for end in ("requestfinished", "requestfailed"):
            page.on(end, lambda r: under_way.discard(r))
        page.on("dialog", self._on_dialog)
        page.on("popup", self._on_popup)

    # signals
    refused = 0  # requests stopped because this site may only be read

    def _reset_signals(self) -> None:
        self.signals = {
            "console_errors": [],
            "page_errors": [],
            "bad_responses": [],
            "failed_requests": [],
            "blocked_requests": [],
            "main_status": None,
            "requests": [],
            "dialogs": [],
        }

    def _on_dialog(self, d) -> None:
        self.signals["dialogs"].append({"type": d.type, "message": d.message[:300]})
        d.dismiss()  # "cancel" for a confirmation: nothing is deleted by accident

    def _on_popup(self, popup) -> None:
        """The agent goes on in the new tab, like a visitor. The fixed checks stay on their page, and no tab leaves the site."""
        if self.cfg.get("agent") and self._in_scope(popup.url) and len(self.tabs) < MAX_TABS:
            self.add_tab(popup)
        else:
            popup.close()

    def _in_scope(self, url: str) -> bool:
        return _origin_tuple(url) == self.origin

    def _route(self, route) -> None:
        url = route.request.url
        if self._in_scope(url) and self.cfg.get("read_only") and route.request.method not in ("GET", "HEAD", "OPTIONS"):
            # Enforced here, whatever a model, a script or a person asks for: a live site is only looked at.
            self.refuse()
            self.signals["blocked_requests"].append({"url": url[:500], "resource_type": route.request.resource_type,
                                                     "layer": "read_only", "method": route.request.method})
            if route.request.is_navigation_request():
                route.fulfill(status=204)  # the browser stays on the page instead of showing an error page
            else:
                route.abort("blockedbyclient")
        elif self._in_scope(url):
            route.continue_()
        else:
            if len(self.signals["blocked_requests"]) < 100:
                self.signals["blocked_requests"].append(
                    {"url": url[:500], "resource_type": route.request.resource_type, "layer": "route"}
                )
            route.abort("blockedbyclient")

    def refuse(self) -> None:
        self.refused += 1
        if self.refused <= 20:
            self.emit({"event": "note", "text": "live_read_only"})

    def _route_ws(self, ws) -> None:
        if _origin_tuple(ws.url) == self.ws_origin:
            server = ws.connect_to_server()
            if self.cfg.get("read_only"):
                ws.on_message(lambda _: self.refuse())  # the site may speak; the page may not send
                server.on_message(ws.send)
        else:
            self.signals["blocked_requests"].append({"url": ws.url[:500], "resource_type": "websocket", "layer": "route"})
            ws.close()

    def _on_page_error(self, err) -> None:
        self.signals["page_errors"].append(str(err)[:500])
        self.tell({"event": "console", "text": str(err)[:300]})

    def _on_console(self, msg) -> None:
        if msg.type == "error" and len(self.signals["console_errors"]) < 50:
            text = msg.text[:500]
            # Our own egress blocks surface as console noise; they are reported separately.
            if "ERR_BLOCKED_BY_CLIENT" in text or "ERR_NAME_NOT_RESOLVED" in text:
                return
            self.signals["console_errors"].append(text)
            self.tell({"event": "console", "text": text[:300]})

    def tell(self, e: dict) -> None:
        """What a viewer sees of the page's own work. An address is shown without its values, which can be private."""
        now = time.monotonic()
        self._told = [t for t in getattr(self, "_told", []) if now - t < 1]
        if getattr(self, "live", False) and len(self._told) < 20:
            self._told.append(now)
            self.emit(e)

    def _on_response(self, resp) -> None:
        req = resp.request
        if req.resource_type in ("document", "xhr", "fetch") or resp.status >= 400:
            ms = req.timing.get("responseStart", -1)
            self.tell({"event": "net", "method": req.method, "url": resp.url.split("?")[0].split("#")[0][:200], "status": resp.status, "kind": req.resource_type,
                       "ms": round(ms) if ms >= 0 else None})
        if req.resource_type in ("document", "xhr", "fetch") and len(self.signals["requests"]) < 40:
            self.signals["requests"].append({"method": req.method, "url": resp.url[:500], "status": resp.status,
                                             "type": req.resource_type})
        if resp.status == 204 and req.is_navigation_request():
            return  # nothing was opened
        if req.is_navigation_request() and req.frame == self.page.main_frame:
            self.signals["main_status"] = resp.status
            try:
                self.signals["response_headers"] = resp.headers
            except Exception:
                self.signals["response_headers"] = {}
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

    def _screenshot(self, kind: str = "step") -> dict:
        if kind == "step":
            self.shot_seq += 1
            seq = self.shot_seq
        else:
            self.extra_seq[kind] += 1
            seq = self.extra_seq[kind]
        name = f"{kind}-{seq:03d}.jpg"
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
        # Capture page source for security secret scanning (truncated)
        try:
            html = self.page.content()
            obs["signals"]["html"] = html[:200_000]
        except PlaywrightError:
            pass
        return obs

    # commands
    def goto(self, url: str) -> dict:
        self._reset_signals()
        error = None
        if not self._in_scope(url):
            return {"ok": False, "error": "out_of_scope", "observation": None}
        self.one_tab()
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

    def fill_submit(self, form_selector: str, values: dict, submit_selector: str | None, mark: str | None = None) -> dict:
        """Fill fields (value None = leave empty) and submit. Reports native validation.
        `mark`: the field this test is about; its picture is taken before the form is sent and the page is gone."""
        self._reset_signals()
        url_before = self.page.url
        form = self.page.locator(form_selector).first
        fill_errors = []
        for sel, value in values.items():
            loc = self.page.locator(sel).first
            self.point_at(loc)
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
                "f => ({valid: f.checkValidity(), novalidate: f.noValidate, invalid: [...Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'elements').get.call(f)].filter(e => e.willValidate && !e.validity.valid)"
                ".map(e => ({name: e.name, message: e.validationMessage})).slice(0, 10)})"
            )
        except PlaywrightError as exc:
            validity = {"valid": None, "invalid": [], "error": str(exc)[:200]}
        submitted = False
        error = None
        spot = self.locate([{"selector": mark}], None)["spots"][0] if mark else None
        # A form with novalidate submits regardless of constraints, exactly as for a real user.
        if validity.get("valid") is not False or validity.get("novalidate"):
            try:
                if submit_selector:
                    self.point_at(self.page.locator(submit_selector).first, press=True)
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
            "spot": spot,
            "navigated": self.page.url != url_before or self.signals["main_status"] is not None,
            "observation": obs,
        }

    def probe_paths(self, base_url: str, paths: list[str]) -> dict:
        """Check which sensitive paths are accessible via HEAD requests."""
        urls = [f"{base_url.rstrip('/')}/{p}" for p in paths if p]
        urls = [u for u in urls if self._in_scope(u)][:60]
        results = self.page.evaluate(
            """async (urls) => {
                const out = [];
                for (const u of urls) {
                  try {
                    const ctl = new AbortController();
                    const t = setTimeout(() => ctl.abort(), 5000);
                    const r = await fetch(u, {method: 'HEAD', redirect: 'follow', credentials: 'omit', cache: 'no-store', signal: ctl.signal});
                    clearTimeout(t);
                    out.push({url: u, status: r.status, content_type: r.headers.get('content-type') || ''});
                  } catch (e) { out.push({url: u, status: null, error: String(e).slice(0, 200)}); }
                }
                return out;
            }""",
            urls,
        )
        return {"ok": True, "results": results}

    def fetch_text(self, url: str) -> dict:
        """Fetch a URL and return its text body (for robots.txt, sitemap, etc.)."""
        if not self._in_scope(url):
            return {"ok": False, "error": "out of scope"}
        try:
            result = self.page.evaluate(
                """async (url) => {
                    try {
                        const ctl = new AbortController();
                        const t = setTimeout(() => ctl.abort(), 8000);
                        const r = await fetch(url, {redirect: 'follow', credentials: 'omit', cache: 'no-store', signal: ctl.signal});
                        clearTimeout(t);
                        if (!r.ok) return {ok: false, status: r.status};
                        const text = await r.text();
                        return {ok: true, status: r.status, body: text.slice(0, 50000)};
                    } catch (e) { return {ok: false, error: String(e).slice(0, 200)}; }
                }""",
                url,
            )
            return result
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:200]}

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

    def audit(self) -> dict:
        out = self.page.evaluate(AUDIT_JS, {"mobile": False})
        if out.get("brokenImages"):  # a picture can report no size for a moment after loading: only decoding it proves a fault
            bad = set(self.page.evaluate("""async (srcs) => {
                const bad = [];
                await Promise.all([...document.images].map(async (i) => {
                    const src = i.currentSrc || i.src;
                    if (!srcs.includes(src)) return;
                    const late = new Promise((r) => setTimeout(() => r("late"), 3000));
                    const got = await Promise.race([i.decode().then(() => "ok", () => "bad"), late]);
                    if (got === "bad" && !i.naturalWidth) bad.push(src);
                }));
                return bad;
            }""", [x["src"] for x in out["brokenImages"]]))
            out["brokenImages"] = [x for x in out["brokenImages"] if x["src"] in bad]
        out["axe"] = self.axe()
        return {"ok": True, "audit": out}

    def axe(self) -> dict:
        """axe-core on the page as it is now, in a world of its own: the page's scripts cannot see or change it, and its rules
        for scripts (CSP) do not stop it. Frames are left out: the scan tests one website."""
        cdp = None
        try:
            cdp = self.page.context.new_cdp_session(self.page)
            frame = cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
            world = cdp.send("Page.createIsolatedWorld", {"frameId": frame, "worldName": "ironeye-axe"})["executionContextId"]
            cdp.send("Runtime.evaluate", {"contextId": world, "expression": AXE_JS.read_text(encoding="utf-8")})
            got = cdp.send("Runtime.evaluate", {"contextId": world, "awaitPromise": True, "returnByValue": True, "timeout": 8000, "expression": AXE_RUN})
            if "exceptionDetails" in got:
                return {"error": str(got["exceptionDetails"].get("text"))[:200]}
            return got["result"]["value"]
        except PlaywrightError as exc:
            return {"error": str(exc)[:200]}
        finally:
            try:
                if cdp:
                    cdp.detach()
            except PlaywrightError:
                pass

    def security_scan(self) -> dict:
        """Collect security-relevant observations from the current page."""
        sec = self.page.evaluate(SECURITY_OBSERVE_JS)
        # Also collect response headers and cookies from the browser context
        cookies = []
        for c in self.page.context.cookies():
            cookies.append({
                "name": c.get("name", ""),
                "value": "",  # never send the value
                "secure": c.get("secure", False),
                "httpOnly": c.get("httpOnly", False),
                "sameSite": c.get("sameSite", ""),
                "domain": c.get("domain", ""),
                "path": c.get("path", ""),
            })
        sec["cookies"] = cookies
        return {"ok": True, "security": sec}

    def performance_scan(self) -> dict:
        """Collect performance metrics from the current page."""
        perf = self.page.evaluate(PERFORMANCE_OBSERVE_JS)
        return {"ok": True, "performance": perf}

    def mobile(self) -> dict:
        """Lay the same page out at three widths, then put the desktop size and scroll position back. The phone's facts are on top,
        the tablet's under `tablet`, and `layout` has what is unreadable at any width, each with a picture of its own."""
        desktop = self.page.viewport_size
        scroll = self.page.evaluate("() => [scrollX, scrollY]")
        layout: list[dict] = []
        out, tablet = {}, {}
        try:
            for device, size in (("desktop", None), ("tablet", TABLET), ("phone", PHONE)):
                if size:
                    self.page.set_viewport_size(size)
                    self.page.evaluate("() => new Promise((r) => { scrollTo(0, 0); setTimeout(r, 120); })")
                got = self.page.evaluate(AUDIT_JS, {"mobile": True})
                self._unreadable(got, device, layout)
                if device == "phone" or device == "tablet" and got.get("widest"):
                    got = self._widest(got) if got.get("widest") else got
                out, tablet = (got, tablet) if device == "phone" else (out, got if device == "tablet" else tablet)
        finally:
            self.page.set_viewport_size(desktop)
            self.page.evaluate("([x, y]) => scrollTo({left: x, top: y, behavior: 'instant'})", scroll)
        return {"ok": True, "mobile": {**out, "tablet": tablet, "layout": layout}}

    def _widest(self, out: dict) -> dict:
        """Bring the widest element into view so that the picture shows it."""
        if not 0.05 < out["widest"]["box"]["y"] + out["widest"]["box"]["h"] / 2 < 0.95:
            self.page.locator(out["widest"]["selector"]).first.evaluate(
                "e => { e.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'}); scrollTo({left: 0, behavior: 'instant'}); }")
            out = self.page.evaluate(AUDIT_JS, {"mobile": True})
        return {**out, **self._screenshot("mobile")} if out.get("widest") else out

    def _unreadable(self, got: dict, device: str, layout: list[dict]) -> None:
        for kind in ("overlaps", "cut", "edges"):
            for x in got.pop(kind, []):
                old = next((y for y in layout if y["kind"] == kind and (y["text"], y.get("other_text")) == (x["text"], x.get("other_text"))), None)
                if old:
                    if device not in old["devices"]:
                        old["devices"].append(device)
                    continue
                item = {**x, "kind": kind, "devices": [device], "width": got["width"]}
                key = (kind, x["text"], x.get("other_text"))  # the same header on every page: one picture is enough
                if key not in self.layout_shown and sum("shot" in y for y in layout) < MAX_LAYOUT_SHOTS:
                    self.layout_shown.add(key)
                    self.page.locator(x["selector"]).first.evaluate("e => e.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'})")
                    where = self.page.evaluate(LOCATE_JS, [{"selector": x["selector"]}])[0]
                    pic = self._screenshot("mobile") if where else {}
                    if pic.get("screenshot"):
                        item |= {"shot": pic["screenshot"], "sha256": pic["screenshot_sha256"], "device": device, "box": where["box"]}
                    self.page.evaluate("() => scrollTo({left: 0, top: 0, behavior: 'instant'})")
                layout.append(item)

    def locate(self, targets: list[dict], shot: str | None, best: bool = False) -> dict:
        """Find where each target (a selector, the address of a file, or words) is on a screenshot. Targets outside the
        step's screenshot, and all of them when there is none, get their own picture.
        `best`: the targets are ways to find one place, the best first; one picture is enough."""
        spots: list[dict | None] = [None] * len(targets)
        found = self.page.evaluate(LOCATE_JS, targets)
        todo = []
        for i, f in enumerate(found):
            if f and f["inView"] and shot:
                spots[i] = {"shot": shot, **f["box"]}
            elif f:
                todo.append(i)
        scroll = self.page.evaluate("() => [scrollX, scrollY]")
        if not best:
            todo.sort(key=lambda i: found[i]["top"])
        taken = 0
        while todo and taken < (1 if best else MAX_FOCUS_SHOTS_PER_STEP) and self.extra_seq["focus"] < MAX_FOCUS_SHOTS:
            first = found[todo[0]]
            if not first["inView"]:
                self.page.evaluate("(y) => scrollTo({top: y, behavior: 'instant'})", max(0, first["top"] - 160))
            now = self.page.evaluate(LOCATE_JS, targets)
            here = [i for i in todo if now[i] and now[i]["inView"]]
            if not here:
                todo.pop(0)  # e.g. inside a collapsed or inner-scrolling area: no honest position to show
                continue
            pic = self._screenshot("focus")
            taken += 1
            if pic.get("screenshot"):
                for i in here:
                    spots[i] = {"shot": pic["screenshot"], "sha256": pic["screenshot_sha256"], **now[i]["box"]}
            todo = [i for i in todo if i not in here]
        self.page.evaluate("([x, y]) => scrollTo({left: x, top: y, behavior: 'instant'})", scroll)
        return {"ok": True, "spots": spots}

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
    AgentOps.emit = staticmethod(send)
    # Commands arrive on their own thread, so that the browser keeps painting between them (live view).
    inbox: queue.Queue = queue.Queue()

    def read() -> None:
        for line in sys.stdin:
            inbox.put(line)
        inbox.put(None)

    threading.Thread(target=read, daemon=True).start()
    while True:
        try:
            line = inbox.get(timeout=None if worker is None or not getattr(worker, "live", False) else 0.005)
        except queue.Empty:
            worker.pump()
            continue
        if line is None:
            break
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            send({"ok": False, "error": "bad_json"})
            continue
        cmd = msg.get("cmd")
        try:
            if cmd == "init":
                worker = Worker(msg["config"])
                send({"ok": True, "pid": os.getpid(), "browser": f"Chromium {worker.browser.version}", "viewport": worker.page.viewport_size, "phone": PHONE})
            elif worker is None:
                send({"ok": False, "error": "not_initialized"})
            elif cmd == "goto":
                send(worker.goto(msg["url"]))
            elif cmd == "click":
                send(worker.click(msg["selector"]))
            elif cmd == "fill_submit":
                send(worker.fill_submit(msg["form"], msg.get("values", {}), msg.get("submit"), msg.get("mark")))
            elif cmd == "check_links":
                send(worker.check_links(msg.get("urls", [])))
            elif cmd == "audit":
                send(worker.audit())
            elif cmd == "keyboard":
                with worker.closeups() as show:
                    found = keyboard.walk(worker.page, show)
                send(found)
            elif cmd == "mobile":
                send(worker.mobile())
            elif cmd == "security_scan":
                send(worker.security_scan())
            elif cmd == "probe_paths":
                send(worker.probe_paths(msg["base_url"], msg.get("paths", [])))
            elif cmd == "fetch_text":
                send(worker.fetch_text(msg["url"]))
            elif cmd == "performance_scan":
                send(worker.performance_scan())
            elif cmd == "locate":
                send(worker.locate(msg.get("targets", [])[:60], msg.get("shot"), bool(msg.get("best"))))
            elif cmd in AGENT_COMMANDS:
                send(getattr(worker, cmd)(**{k: v for k, v in msg.items() if k != "cmd"}))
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
