"""Using a page without a mouse: real presses of the Tab key, and pictures with and without the focus.

Only the focus moves; nothing is activated or sent. Three things are reported, each only when it was seen:
a control that looks the same with and without the focus, a place the Tab key does not leave, and something that answers a click
but cannot be reached with the keyboard.
"""
from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError, Page

KEYBOARD_JS = (Path(__file__).parent / "keyboard.js").read_text(encoding="utf-8")
PRESSES, PICTURES, MARGIN = 80, 12, 14
INSIDE = 9  # a field for a date or a time has a stop for the day, the month, the year, the clock and its calendar
HERE = """(stops) => { const a = document.activeElement; if (!a || a === document.body || a === document.documentElement) return -1;
  const i = stops.findIndex((s) => { try { return document.querySelector(s) === a; } catch (e) { return false; } }); return i < 0 ? -2 : i; }"""


def walk(page: Page, closeup=nullcontext) -> dict:
    scroll = page.evaluate("() => [scrollX, scrollY]")
    page.evaluate("() => { document.activeElement?.blur?.(); }")
    seen = page.evaluate(KEYBOARD_JS)
    stops = [s["selector"] for s in seen["stops"]]
    out = {"stops": len(stops), "checked": 0, "hidden": [], "trap": None, "mouse_only": _clickable(page, seen["mouse"])}
    try:
        visited: list[int] = []
        presses, stayed = len(stops) + 3, 0
        while presses > 0 and len(visited) < PRESSES:
            presses -= 1
            page.keyboard.press("Tab")
            at = page.evaluate(HERE, stops)
            if at < 0:  # between the last and the first one, inside a frame, or on something that appeared
                visited.append(at)
                continue
            if visited and at == visited[-1] and stayed < INSIDE:
                stayed, presses = stayed + 1, presses + 1
                continue
            if at in visited:
                break
            stayed = 0
            visited.append(at)
            if out["checked"] < PICTURES and seen["stops"][at]["tag"] in ("a", "button", "summary"):
                with closeup():
                    same = _looks_the_same(page, stops[at])
                out["checked"] += same is not None
                if same:
                    out["hidden"].append(seen["stops"][at])
        out["trap"] = _trap(page, seen, stops, visited)
    finally:
        page.evaluate("([x, y]) => { document.activeElement?.blur?.(); scrollTo({left: x, top: y, behavior: 'instant'}); }", scroll)
    return {"ok": True, "keyboard": out}


def _looks_the_same(page: Page, selector: str) -> bool | None:
    """Two pictures of the control and what is around it: focused, and not. None: there was nothing to compare."""
    clip = page.evaluate("""([sel, m]) => { const r = document.querySelector(sel).getBoundingClientRect();
      const x = Math.max(0, r.left - m), y = Math.max(0, r.top - m);
      return {x, y, width: Math.min(innerWidth, r.right + m) - x, height: Math.min(innerHeight, r.bottom + m) - y}; }""", [selector, MARGIN])
    if clip["width"] < 4 or clip["height"] < 4:
        return None
    shot = lambda: page.screenshot(type="png", clip=clip, animations="disabled")  # noqa: E731
    try:
        focused = shot()
        page.evaluate("(sel) => document.querySelector(sel).blur()", selector)
        same = shot() == focused
        # Put it back: the next press of Tab must start from this control, also for the page's own handler.
        page.evaluate("(sel) => document.querySelector(sel).focus({preventScroll: true})", selector)
        return same
    except PlaywrightError:
        return None


def _trap(page: Page, seen: dict, stops: list[str], visited: list[int]) -> dict | None:
    """The focus went round in a part of the page while more controls come after it. An open dialog is meant to do that."""
    if seen["dialog"] or seen["ordered"] or seen["more"] or not visited or min(visited) < 0 or len(visited) >= PRESSES:
        return None
    ahead = [i for i in range(max(visited) + 1, len(stops))]
    if not ahead:
        return None
    # The way out may be another key.
    for key in ("Escape", "Tab", "Tab"):
        page.keyboard.press(key)
        if (at := page.evaluate(HERE, stops)) not in visited:
            return None
    if not page.evaluate("(sel) => { const e = document.querySelector(sel); return !!e && e.checkVisibility() && e.tabIndex >= 0; }", stops[ahead[0]]):
        return None
    return {**seen["stops"][at], "left": len(ahead), "next": seen["stops"][ahead[0]]["name"]}


def _clickable(page: Page, candidates: list[dict]) -> list[dict]:
    """Those that say they are controls, or that really listen for a click (asked from the browser, not guessed)."""
    if not candidates:
        return []
    out, cdp = [], page.context.new_cdp_session(page)
    try:
        for c in candidates:
            got = cdp.send("Runtime.evaluate", {"expression": "document.querySelector(%s)" % json.dumps(c["selector"])})["result"]
            if "objectId" not in got:
                continue
            kinds = {x["type"] for x in cdp.send("DOMDebugger.getEventListeners", {"objectId": got["objectId"]})["listeners"]}
            if c.pop("role") or kinds & {"click", "mousedown", "pointerdown", "mouseup", "pointerup"}:
                out.append(c)
    finally:
        cdp.detach()
    return out

