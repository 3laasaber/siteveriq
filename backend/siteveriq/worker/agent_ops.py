"""Worker commands for the autonomous agent and the live view: real mouse and keyboard, sessions, screencast.

Everything here runs behind the same egress rules as the rest of the worker (see main.py).
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

AGENT_OBSERVE_JS = (Path(__file__).parent / "agent_observe.js").read_text(encoding="utf-8")
PAIRS_JS = (Path(__file__).parent / "pairs.js").read_text(encoding="utf-8").split("\n", 1)[1]  # without its comment, so that it can stand in an expression
MAX_TABS = 5
FRAME_GAP_S = 0.1  # at most 10 pictures a second
KEYS = {"Enter", "Escape", "Tab", "Backspace", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home",
        "End", "PageUp", "PageDown", "Space"}
# The one file that is ever put into a form: a grey picture of 64 by 48 points, made for this purpose.
PHOTO = base64.b64decode(
    "/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYwLjMxLjEwMgD/2wBDAAgoKC8oLzc3Nzc3N0E8QUNDQ0FBQUFDQ0NISEhVVVVISEhDQ0hIUFBVVVxfXFdXVVdfX2RkZHh4c3OMjJGsrM//xABMAA"
    "EBAAAAAAAAAAAAAAAAAAAABQEBAQAAAAAAAAAAAAAAAAAAAAQQAQAAAAAAAAAAAAAAAAAAAAARAQAAAAAAAAAAAAAAAAAAAAD/wAARCAAwAEADASIAAhEAAxEA/9oADAMBAAIRAxEAPwCsArSgAAAA"
    "AAAAAAAAAAAAAAAAAP/Z")


def page_state(page) -> tuple:
    try:
        return page.url, page.evaluate("() => performance.timeOrigin")
    except PlaywrightError:
        return page.url, None


class AgentOps:
    """Mixed into Worker. `emit` sends an out-of-band protocol line to the parent process."""

    emit = staticmethod(lambda event: None)

    # tabs
    # The browser reports new and closed tabs in the middle of other work. Those reports only change the list; `arrange_tabs`
    # is the one place that talks to the browser about it.
    front = None  # the tab whose picture is shown

    def add_tab(self, page) -> None:
        self._wire(page)
        page.on("close", self._drop_tab)
        page._iye_new = True
        self.tabs.insert(self.tabs.index(self.page) + 1, page)
        self.page = page

    def _drop_tab(self, page) -> None:
        """Closed by the page itself, by "back", or by a person: go on in the tab before it."""
        for tabs in [self.tabs, *(t for _, _, t in getattr(self, "sessions", {}).values())]:
            if page in tabs:
                at = tabs.index(page)
                tabs.remove(page)
                if page is self.page:
                    self.page = tabs[max(at - 1, 0)]
                return

    def close_tab(self, page) -> None:
        self._drop_tab(page)
        page.close()

    def one_tab(self) -> None:
        """Somebody who types an address starts anew: tabs that a test left open do not pile up."""
        for page in self.tabs[1:]:
            self.close_tab(page)
        self.arrange_tabs()

    def arrange_tabs(self) -> None:
        for page in [p for p in self.tabs if getattr(p, "_iye_new", False)]:
            page._iye_new = False
            try:
                page.set_viewport_size(self.tabs[0].viewport_size or {"width": 1280, "height": 800})  # a small window is shown like any other tab
                status = page.evaluate("() => { const n = performance.getEntriesByType('navigation')[0]; return n && n.responseStatus; }")
            except PlaywrightError:
                status = None
            if status and page is self.page:  # the answer came before anybody could listen to this tab
                self.signals["main_status"] = status
        if self.front is not self.page:
            self.front = self.page
            try:
                self.page.bring_to_front()
                self._cast()
                self._show_now()
            except PlaywrightError:  # it closed at this moment
                pass

    def tell_tabs(self) -> None:
        if not getattr(self, "live", False):
            return
        tabs = []
        for page in list(self.tabs):
            try:
                title = page.title()[:80]
            except PlaywrightError:  # it is loading or closing
                title = ""
            tabs.append({"title": title, "url": page.url.split("?")[0].split("#")[0][:200]})
        now = {"tabs": tabs, "active": self.tabs.index(self.page)}
        if now != getattr(self, "_tabs_told", None):
            self._tabs_told = now
            self.emit({"event": "tabs", **now})

    def go_back(self, timeout: int) -> None:
        """Back. In a tab that was opened by a link and has nothing before it, that means closing it."""
        here, page = page_state(self.page), self.page
        self.page.go_back(wait_until="load", timeout=timeout)
        if page is not self.tabs[0] and page is self.page and page_state(page) == here:
            self.close_tab(page)

    # live view
    def live_start(self) -> dict:
        self.live = True
        self._last_frame_at, self._held = 0.0, None
        self._mouse, self.front = (0.5, 0.5), self.page
        self._cast()
        return {"ok": True}

    def _cast(self) -> None:
        """(Re)start the screencast on the current page. Chromium sends a picture whenever the page is repainted."""
        if not getattr(self, "live", False):
            return
        try:
            if getattr(self, "cdp", None):
                self.cdp.detach()  # only the tab in front is shown
        except PlaywrightError:
            pass
        self._held = None  # a picture of the tab before
        self.cdp = cdp = self.context.new_cdp_session(self.page)
        cdp.on("Page.screencastFrame", lambda params: self._on_frame(cdp, params))
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 55, "maxWidth": 1280, "maxHeight": 800})

    def _show_now(self) -> None:
        """The first picture of a tab that came to the front. The screencast sends one only when the page is painted again, and on a page
        that stands still a viewer would go on looking at the tab that is gone."""
        if getattr(self, "live", False):
            self._held, self._last_frame_at = self.cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 55})["data"], 0.0
            self.flush_frame()

    @contextmanager
    def closeups(self):
        """A check photographs parts of the page. Chromium enlarges them for that, and the screencast would show a viewer the part in place
        of the page, sometimes well after it was taken. So the screencast rests, and what this yields sends the whole page instead."""
        live = getattr(self, "live", False)
        if live:
            self._resting = True
            self.cdp.send("Page.stopScreencast")
        try:
            yield self._show_now
        finally:
            if live:
                try:
                    self.page.evaluate("() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
                    self._cast()  # a new session: late pictures of the old one are not shown
                    self._show_now()
                except PlaywrightError:
                    pass  # the browser is gone, and the next command says so
                self._resting = False

    def _on_frame(self, cdp, params: dict) -> None:
        if cdp is not self.cdp:  # sent before its tab left the front
            return
        try:
            cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
        except PlaywrightError:
            return
        if getattr(self, "_resting", False):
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
            self.arrange_tabs()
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
        self.sessions = getattr(self, "sessions", {"": (self.context, self.page, self.tabs)})
        self._keep_tab()
        if name in self.sessions and name:
            self.sessions.pop(name)[0].close()
        old = self.sessions.get(name)
        self._open_context()
        self.sessions[name] = (self.context, self.page, self.tabs)
        if old and not name:
            old[0].close()
        self.arrange_tabs()
        self.tell_tabs()
        return {"ok": True}

    def _keep_tab(self) -> None:
        """Remember which tab this session was using."""
        for name, (context, _, tabs) in self.sessions.items():
            if context is self.context:
                self.sessions[name] = (context, self.page, tabs)

    def use_session(self, name: str) -> dict:
        self.sessions = getattr(self, "sessions", {"": (self.context, self.page, self.tabs)})
        self._keep_tab()
        if name not in self.sessions:
            return {"ok": False, "error": "no_session"}
        self.context, page, self.tabs = self.sessions[name]
        self.page = page if page in self.tabs else self.tabs[-1]
        self.arrange_tabs()
        self.tell_tabs()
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
        error, tab = None, self.page
        loc = self.page.locator(selector).first if selector else None
        try:
            if op == "goto":
                if not self._in_scope(value or ""):
                    return {"ok": False, "error": "out_of_scope"}
                self.one_tab()
                tab = self.page
                resp = self.page.goto(value, wait_until="load", timeout=self.nav_timeout)
                if resp is not None:
                    self.signals["main_status"] = resp.status
            elif op in ("click", "double", "type", "select", "check"):
                loc.scroll_into_view_if_needed(timeout=4000)
                box = loc.bounding_box(timeout=4000)
                if not box:
                    raise PlaywrightError("the element has no size")
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                v = self._view()
                self.emit({"event": "target", "box": {"x": box["x"] / v["width"], "y": box["y"] / v["height"],
                                                      "w": box["width"] / v["width"], "h": box["height"] / v["height"]}})
                if op == "double":  # as an impatient person does
                    loc.click(trial=True, timeout=3000)
                    self._glide(x, y)
                    self.page.mouse.dblclick(x, y, delay=30)
                elif op == "click":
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
            elif op == "paste":  # all at once, as from the clipboard
                loc.scroll_into_view_if_needed(timeout=4000)
                loc.fill(value or "", timeout=3000)
            elif op == "file":  # only the name is chosen by the caller, never a file of this computer
                loc.set_input_files({"name": "".join(c for c in value or "" if c.isalnum() or c in "._-")[:60] or "photo.jpg", "mimeType": "image/jpeg", "buffer": PHOTO}, timeout=4000)
            elif op == "key":
                if value not in KEYS:
                    return {"ok": False, "error": "key_not_allowed"}
                self.page.keyboard.press(value)
            elif op == "scroll":
                self.page.mouse.wheel(0, int(value or 600))
            elif op == "back":
                self.go_back(self.nav_timeout)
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
        self._settle_fast({"goto": 0.2, "click": 0.35, "double": 0.6}.get(op, 0.5))  # a page that waits for a pause in typing needs longer
        self.arrange_tabs()
        self.tell_tabs()
        return {"ok": error is None, "error": error, "url": self.page.url, "tab": None if self.page is tab else "new" if tab in self.tabs else "closed",
                "status": self.signals["main_status"], "requests": self.signals["requests"], "dialogs": self.signals["dialogs"]}

    def _settle_fast(self, quiet: float = 0.5) -> None:
        """Wait for the page to load and for its own requests to end, but not for long polls.
        `quiet`: how long nothing may be under way before the page counts as finished."""
        try:
            self.page.wait_for_load_state("load", timeout=self.nav_timeout)
            end, still = time.monotonic() + 2.8, time.monotonic()
            while time.monotonic() - still < quiet and time.monotonic() < end:
                self.page.wait_for_timeout(50)
                self.arrange_tabs()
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
                out.size = parts.reduce((n, p) => n + p.length, 0);
                if (/text|csv|json/.test(out.type)) out.text = await new Blob(parts).text();
                return out;
            } catch (e) { return {ok: false, error: String(e).slice(0, 200)}; } finally { clearTimeout(t); }
        }""", url)

    def hidden_acts(self, row: str) -> dict:
        """What can be done with an entry appears when the mouse is over it. Does it also appear for somebody who uses the Tab key?"""
        hidden = "(r) => [...r.querySelectorAll('button,a[href],[role=button]')].filter((e) => !e.checkVisibility({visibilityProperty: true, opacityProperty: true})).length"
        line = self.page.locator(row).first
        try:
            line.scroll_into_view_if_needed(timeout=3000)
            self.page.mouse.move(1, 1)
            self.page.wait_for_timeout(250)
            away = line.evaluate(hidden)
            box = line.bounding_box(timeout=3000)
            self._glide(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            self.page.wait_for_timeout(350)
            over = line.evaluate(hidden)
            self.page.mouse.move(1, 1)
            self.page.wait_for_timeout(250)
            # Everything in the entry that takes the focus gets it once, in order, as with the Tab key.
            least = line.evaluate("""async (r) => {
                const hidden = %s; let least = hidden(r);
                for (const e of [r, ...r.querySelectorAll('a[href],button,input,select,summary,[tabindex]')]) {
                    if (e.tabIndex < 0) continue;
                    e.focus();
                    if (document.activeElement !== e) continue;
                    await new Promise((done) => setTimeout(done, 200));
                    least = Math.min(least, hidden(r));
                    if (!least) break;
                }
                if (document.activeElement) document.activeElement.blur();
                return least;
            }""" % hidden)
        except (PlaywrightError, TypeError) as exc:
            return {"ok": False, "error": str(exc).splitlines()[0][:200]}
        return {"ok": True, "by_mouse": over < away, "by_keyboard": least < away}

    def has(self, selector: str) -> dict:
        return {"ok": True, "count": self.page.locator(selector).count()}

    # a person takes over
    def user_input(self, kind: str, x: float = 0, y: float = 0, text: str = "", key: str = "", dy: float = 0, tab: int = 0) -> dict:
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
                self.go_back(5000)
            elif kind == "tab" and 0 <= tab < len(self.tabs):
                self.page = self.tabs[tab]
            elif kind == "close_tab" and 0 < tab < len(self.tabs):  # the first one stays
                self.close_tab(self.tabs[tab])
            else:
                return {"ok": False, "error": "bad_input"}
        except PlaywrightError as exc:
            return {"ok": False, "error": str(exc).splitlines()[0][:200]}
        self.arrange_tabs()
        self.tell_tabs()
        return {"ok": True, "url": self.page.url}
