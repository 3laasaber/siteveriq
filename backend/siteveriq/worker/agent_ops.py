"""Worker commands for the autonomous agent and the live view: real mouse and keyboard, sessions, screencast.

Everything here runs behind the same egress rules as the rest of the worker (see main.py).
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

AGENT_OBSERVE_JS = (Path(__file__).parent / "agent_observe.js").read_text(encoding="utf-8")
PAIRS_JS = (Path(__file__).parent / "pairs.js").read_text(encoding="utf-8").split("\n", 1)[1]  # without its comment, so that it can stand in an expression
FRAME_GAP_S = 0.1  # at most 10 pictures a second
KEYS = {"Enter", "Escape", "Tab", "Backspace", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home",
        "End", "PageUp", "PageDown", "Space"}


class AgentOps:
    """Mixed into Worker. `emit` sends an out-of-band protocol line to the parent process."""

    emit = staticmethod(lambda event: None)

    # live view
    def live_start(self) -> dict:
        self.live = True
        self._last_frame_at, self._held = 0.0, None
        self._mouse = (0.5, 0.5)
        self._cast()
        return {"ok": True}

    def _cast(self) -> None:
        """(Re)start the screencast on the current page. Chromium sends a picture whenever the page is repainted."""
        if not getattr(self, "live", False):
            return
        self.cdp = self.context.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", self._on_frame)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 55, "maxWidth": 1280, "maxHeight": 800})

    def _on_frame(self, params: dict) -> None:
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
        except PlaywrightError:
            return
        self._held = params["data"]
        self.flush_frame()

    def flush_frame(self) -> None:
        now = time.monotonic()
        if self._held and now - self._last_frame_at >= FRAME_GAP_S:
            self.emit({"event": "frame", "jpeg": self._held, "url": self.page.url[:500]})
            self._held, self._last_frame_at = None, now

    def pump(self) -> None:
        """Let the browser deliver events while no command is running, so the picture stays live."""
        try:
            self.page.wait_for_timeout(40)
        except PlaywrightError:
            pass
        self.flush_frame()

    def _view(self) -> dict:
        return self.page.viewport_size or {"width": 1280, "height": 800}

    def _cursor(self, x: float, y: float, kind: str) -> None:
        v = self._view()
        self._mouse = (x / v["width"], y / v["height"])
        self.emit({"event": "cursor", "kind": kind, "x": round(self._mouse[0], 4), "y": round(self._mouse[1], 4)})

    def _glide(self, x: float, y: float, steps: int = 14) -> None:
        """Move the real mouse in small steps, so hover effects happen and a viewer can follow."""
        v = self._view()
        x0, y0 = self._mouse[0] * v["width"], self._mouse[1] * v["height"]
        steps = steps if getattr(self, "live", False) else 2
        for i in range(1, steps + 1):
            k = i / steps
            k = k * k * (3 - 2 * k)
            nx, ny = x0 + (x - x0) * k, y0 + (y - y0) * k
            self.page.mouse.move(nx, ny)
            self._cursor(nx, ny, "move")
            if getattr(self, "live", False):
                self.page.wait_for_timeout(18)

    def _press(self, x: float, y: float) -> None:
        self._glide(x, y)
        self._cursor(x, y, "down")
        self.page.mouse.click(x, y)
        self._cursor(x, y, "up")

    def point_at(self, loc, press: bool = False) -> None:
        """Show a viewer which field or button a fixed test uses. The test itself does not depend on it."""
        if not getattr(self, "live", False):
            return
        try:
            loc.scroll_into_view_if_needed(timeout=1000)
            box = loc.bounding_box(timeout=1000)
        except PlaywrightError:
            return
        if not box:
            return
        v = self._view()
        self.emit({"event": "target", "box": {"x": box["x"] / v["width"], "y": box["y"] / v["height"],
                                              "w": box["width"] / v["width"], "h": box["height"] / v["height"]}})
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self._glide(x, y, 6)
        if press:
            self._cursor(x, y, "down")
            self._cursor(x, y, "up")

    # sessions
    def new_session(self, name: str = "") -> dict:
        """A clean visitor: new cookies and storage. Several can be kept side by side under different names."""
        self.sessions = getattr(self, "sessions", {"": (self.context, self.page)})
        if name in self.sessions and name:
            self.sessions.pop(name)[0].close()
        old = self.sessions.get(name)
        self._open_context()
        self.sessions[name] = (self.context, self.page)
        if old and not name:
            old[0].close()
        self._cast()
        return {"ok": True}

    def use_session(self, name: str) -> dict:
        self.sessions = getattr(self, "sessions", {"": (self.context, self.page)})
        if name not in self.sessions:
            return {"ok": False, "error": "no_session"}
        self.context, self.page = self.sessions[name]
        self.page.bring_to_front()
        self._cast()
        return {"ok": True}

    # looking
    def agent_observe(self, shot: bool = True, image: bool = False) -> dict:
        for attempt in range(3):
            try:
                obs = self.page.evaluate(AGENT_OBSERVE_JS)
                obs["pairs"] = self.page.evaluate(f"() => ({PAIRS_JS})(document)")
                break
            except PlaywrightError as exc:  # a navigation can swap the page under us
                if attempt == 2:
                    return {"ok": False, "error": str(exc).splitlines()[0][:300]}
                self.page.wait_for_timeout(300)
        state = [obs["url"], obs["text"], [[e["name"], e["value"], e["checked"], e["disabled"], e["expanded"], e["current"]]
                                           for e in obs["elements"]]]
        obs["state"] = hashlib.sha256(json.dumps(state, ensure_ascii=False).encode()).hexdigest()[:16]
        obs["signals"], obs["refused"] = self.signals, self.refused
        if shot:
            obs.update(self._screenshot())
        out = {"ok": True, "observation": obs}
        if image:
            data = self.page.screenshot(type="jpeg", quality=70, full_page=False, animations="disabled", scale="css")
            out["image"] = base64.b64encode(data).decode()
        return out

    def observe_full(self) -> dict:
        """The observation the fixed checks use, of the page as it is now."""
        return {"ok": True, "observation": self._observation()}

    # acting
    def act(self, op: str, selector: str | None = None, value: str | None = None, secret: bool = False) -> dict:
        """One real user action. The caller has already checked that it is allowed."""
        self._reset_signals()
        self.nav_from = self.page.url
        error = None
        loc = self.page.locator(selector).first if selector else None
        try:
            if op == "goto":
                if not self._in_scope(value or ""):
                    return {"ok": False, "error": "out_of_scope"}
                resp = self.page.goto(value, wait_until="load", timeout=self.nav_timeout)
                if resp is not None:
                    self.signals["main_status"] = resp.status
            elif op in ("click", "type", "select", "check"):
                loc.scroll_into_view_if_needed(timeout=4000)
                box = loc.bounding_box(timeout=4000)
                if not box:
                    raise PlaywrightError("the element has no size")
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                v = self._view()
                self.emit({"event": "target", "box": {"x": box["x"] / v["width"], "y": box["y"] / v["height"],
                                                      "w": box["width"] / v["width"], "h": box["height"] / v["height"]}})
                if op == "click":
                    loc.click(trial=True, timeout=3000)  # visible, enabled and not covered by something else
                    self._press(x, y)
                elif op == "type":
                    self._press(x, y)
                    loc.fill("", timeout=3000)
                    kind = loc.evaluate("e => (e.type || '').toLowerCase()")
                    if kind in ("date", "time", "datetime-local", "month", "week", "color", "range"):
                        loc.fill(value or "", timeout=3000)
                    else:
                        loc.press_sequentially(value or "", delay=25 if getattr(self, "live", False) else 0, timeout=15000)
                    loc.dispatch_event("change")
                elif op == "select":
                    self._glide(x, y)
                    loc.select_option(value, timeout=3000)
                else:
                    loc.set_checked(value != "false", timeout=3000)
            elif op == "key":
                if value not in KEYS:
                    return {"ok": False, "error": "key_not_allowed"}
                self.page.keyboard.press(value)
            elif op == "scroll":
                self.page.mouse.wheel(0, int(value or 600))
            elif op == "back":
                self.page.go_back(wait_until="load", timeout=self.nav_timeout)
            elif op == "reload":
                resp = self.page.reload(wait_until="load", timeout=self.nav_timeout)
                if resp is not None:
                    self.signals["main_status"] = resp.status
            else:
                return {"ok": False, "error": f"unknown_op:{op}"}
        except PlaywrightError as exc:
            error = str(exc).splitlines()[0][:300]
            if secret and value:
                error = error.replace(value, "***")
        self._settle_fast({"goto": 0.2, "click": 0.35}.get(op, 0.5))  # a page that waits for a pause in typing needs longer
        return {"ok": error is None, "error": error, "url": self.page.url,
                "status": self.signals["main_status"], "requests": self.signals["requests"], "dialogs": self.signals["dialogs"]}

    def _settle_fast(self, quiet: float = 0.5) -> None:
        """Wait for the page to load and for its own requests to end, but not for long polls.
        `quiet`: how long nothing may be under way before the page counts as finished."""
        try:
            self.page.wait_for_load_state("load", timeout=self.nav_timeout)
            end, still = time.monotonic() + 2.8, time.monotonic()
            while time.monotonic() - still < quiet and time.monotonic() < end:
                self.page.wait_for_timeout(50)
                if getattr(self.page, "_iye_under_way", ()):
                    still = time.monotonic()
            self.page.wait_for_load_state("load", timeout=self.nav_timeout)  # a click may have opened another page meanwhile
        except PlaywrightError:
            pass

    def fetch_as_user(self, url: str) -> dict:
        """GET one address with the session's own cookies, as if its user had typed it. Nothing is changed."""
        if not self._in_scope(url):
            return {"ok": False, "error": "out_of_scope"}
        return self.page.evaluate("async (u) => { const pairs = " + PAIRS_JS.strip() + ";" + """
            const c = new AbortController(); const t = setTimeout(() => c.abort(), 8000);
            try {
                const r = await fetch(u, {credentials: 'same-origin', cache: 'no-store', redirect: 'follow', signal: c.signal});
                const body = await r.text();
                const doc = (r.headers.get('content-type') || '').includes('html') ? new DOMParser().parseFromString(body.replace(/</g, ' <'), 'text/html') : null;
                if (doc) doc.querySelectorAll('script,style,nav,header,footer').forEach((e) => e.remove());
                return {ok: true, status: r.status, url: r.url, type: r.headers.get('content-type') || '', title: doc ? doc.title : '', pairs: doc ? pairs(doc) : [],
                        text: (doc ? doc.body.textContent : body).replace(/\\s+/g, ' ').trim().slice(0, 20000),
                        links: doc ? [...doc.querySelectorAll('a[href]')].slice(0, 400).map((a) => { try { return new URL(a.getAttribute('href'), r.url).href; } catch (e) { return ''; } }) : []};
            } catch (e) { return {ok: false, error: String(e).slice(0, 200)}; } finally { clearTimeout(t); }
        }""", url)

    def fetch_file(self, url: str) -> dict:
        """The beginning of a file as the session's user gets it. At most 300 KB are read, and nothing is saved."""
        if not self._in_scope(url):
            return {"ok": False, "error": "out_of_scope"}
        return self.page.evaluate("""async (u) => {
            const c = new AbortController(); const t = setTimeout(() => c.abort(), 10000);
            try {
                const r = await fetch(u, {credentials: 'same-origin', cache: 'no-store', redirect: 'follow', signal: c.signal});
                const out = {ok: true, status: r.status, url: r.url, type: r.headers.get('content-type') || '', complete: true, text: ''};
                const reader = r.body && r.body.getReader(), parts = [];
                for (let size = 0; reader;) {
                    const {done, value} = await reader.read();
                    if (done) break;
                    parts.push(value); size += value.length;
                    if (size > 300000) { out.complete = false; c.abort(); break; }
                }
                if (/text|csv|json/.test(out.type)) out.text = await new Blob(parts).text();
                return out;
            } catch (e) { return {ok: false, error: String(e).slice(0, 200)}; } finally { clearTimeout(t); }
        }""", url)

    def has(self, selector: str) -> dict:
        return {"ok": True, "count": self.page.locator(selector).count()}

    # a person takes over
    def user_input(self, kind: str, x: float = 0, y: float = 0, text: str = "", key: str = "", dy: float = 0) -> dict:
        v = self._view()
        px, py = min(max(x, 0), 1) * v["width"], min(max(y, 0), 1) * v["height"]
        try:
            if kind == "click":
                self.page.mouse.move(px, py)
                self._cursor(px, py, "down")
                self.page.mouse.click(px, py)
                self._cursor(px, py, "up")
            elif kind == "move":
                self.page.mouse.move(px, py)
                self._cursor(px, py, "move")
            elif kind == "text":
                self.page.keyboard.insert_text(text[:500])
            elif kind == "key" and key in KEYS:
                self.page.keyboard.press(key)
            elif kind == "scroll":
                self.page.mouse.wheel(0, max(-2000, min(2000, dy)))
            elif kind == "back":
                self.page.go_back(timeout=5000)
            else:
                return {"ok": False, "error": "bad_input"}
        except PlaywrightError as exc:
            return {"ok": False, "error": str(exc).splitlines()[0][:200]}
        return {"ok": True, "url": self.page.url}
