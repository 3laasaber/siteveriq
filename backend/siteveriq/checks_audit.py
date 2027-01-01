"""Page-quality checks: readability, phone layout, speed, content, search basics and transport.

The browser worker reports facts (worker/audit.js); the rules and thresholds live here. Thresholds for speed
are the published "poor" limits of Core Web Vitals, applied to ONE load from our own machine: a lab reading,
not what visitors measured. Suggestions that break nothing (search description, main heading) are `info`.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

from .a11y_rules import OWN, RULES
from .checks import _finding, path_of

LCP_POOR_MS = 4000
CLS_POOR = 0.25
HEAVY_PAGE_BYTES = 5_000_000


def _local(host: str) -> bool:
    if host == "localhost" or host.endswith((".localhost", ".test")):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def analyze_audit(audit: dict, obs: dict, step_idx: int) -> list[dict]:
    url, shot = obs.get("url", ""), obs.get("screenshot")
    parts = urlsplit(url)
    p = path_of(url)
    out: list[dict] = []

    def add(kind, severity, params, evidence, *fp):
        out.append(_finding(kind, severity, kind, params, url, step_idx, {**evidence, "screenshot": shot}, *fp))

    for c in audit.get("contrast", []):
        add("a11y_contrast", "medium" if c["ratio"] < 3 else "low",
            {"text": c["text"], "ratio": c["ratio"], "need": c["need"], "fg": c["fg"], "bg": c["bg"], "count": c["count"]},
            c, c["fg"], c["bg"])  # one finding per colour pair: the same style repeats on every page
    for v in (audit.get("axe") or {}).get("violations", []):
        if v["rule"] in OWN or v["rule"] not in RULES or not v["nodes"]:
            continue
        wcag, en, ar = RULES[v["rule"]]
        first = v["nodes"][0]
        add("a11y_rule", "medium" if v["impact"] in ("critical", "serious") else "low",
            {"rule": v["rule"], "wcag": wcag, "name": {"en": en, "ar": ar}, "count": v["count"], "selector": first["selector"]},
            {"selector": first["selector"], "html": first["html"], "why": first["why"], "tool": f"axe-core {audit['axe']['version']}",
             "more": [n["selector"] for n in v["nodes"][1:]]}, v["rule"])  # one finding for a rule: the same template repeats it
    for x in audit.get("leaks", []):
        add("content_leak", "medium", {"text": x["text"]}, x, p, x["selector"])
    for x in audit.get("placeholders", []):
        add("content_placeholder", "low", {"text": x["text"]}, x, p, x["selector"])

    reported = {r["url"] for k in ("bad_responses", "failed_requests", "blocked_requests")
                for r in (obs.get("signals") or {}).get(k, [])}
    for x in audit.get("brokenImages", []):
        if urlsplit(x["src"]).netloc == parts.netloc and x["src"] not in reported:
            add("image_unreadable", "medium", {"src": path_of(x["src"])}, x, path_of(x["src"]))
    for x in audit.get("heavyImages", []):
        add("image_oversized", "low", {"src": path_of(x["src"]), "kb": x["bytes"] // 1000, "natural": x["natural"],
                                       "shown": x["shown"]}, x, path_of(x["src"]))
    for x in audit.get("deadAnchors", []):
        add("dead_anchor", "low", {"target": x["target"]}, x, p, x["target"])

    viewport = audit.get("viewport")
    if viewport is None:
        add("mobile_viewport", "medium", {}, {}, "viewport")
    elif _zoom_blocked(viewport):
        add("mobile_zoom_blocked", "medium", {"value": viewport}, {"viewport": viewport}, "zoom")

    for x in audit.get("insecureForms", []):
        add("insecure_form", "high", {"action": x["action"]}, x, p, x["action"])
    if parts.scheme == "http" and audit.get("passwordFields") and not _local(parts.hostname or ""):
        add("insecure_password", "high", {"path": p}, {"selector": audit["passwordFields"][0]}, p)

    s = audit.get("speed") or {}
    if (s.get("lcp_ms") or 0) > LCP_POOR_MS:
        add("slow_lcp", "medium", {"seconds": f"{s['lcp_ms'] / 1000:.1f}", "limit": "4.0"}, {"speed": s}, p)
    if (s.get("cls") or 0) > CLS_POOR:
        add("layout_shift", "medium", {"cls": s["cls"], "limit": CLS_POOR}, {"speed": s}, p)
    if (s.get("bytes") or 0) > HEAVY_PAGE_BYTES:
        add("heavy_page", "low", {"mb": f"{s['bytes'] / 1e6:.1f}", "requests": s.get("requests")}, {"speed": s}, p)

    if "noindex" in audit.get("robots", "") and parts.path in ("", "/"):
        add("seo_noindex", "medium", {}, {"robots": audit["robots"]}, p)
    # One note per site, counted once per page (see `occurrences`), instead of the same line for every page.
    if not audit.get("description"):
        add("seo_description", "info", {"path": p}, {}, "description")
    if not audit.get("h1"):
        add("seo_h1", "info", {"path": p}, {}, "h1")
    return out


def analyze_keyboard(k: dict, obs: dict, step_idx: int) -> list[dict]:
    url, p, out = obs.get("url", ""), path_of(obs.get("url", "")), []
    template = re.sub(r"\d+", "#", p)

    def add(kind, severity, params, first, more, *fp):
        out.append(_finding(kind, severity, kind, {"name": first["name"] or first["selector"], **params}, url, step_idx,
                            {"selector": first["selector"], "more": [x["selector"] for x in more[:10]], "screenshot": obs.get("screenshot")}, *fp))

    if hidden := k["hidden"]:
        add("a11y_focus_hidden", "medium", {"count": len(hidden), "checked": k["checked"]}, hidden[0], hidden[1:], "focus")
    if trap := k["trap"]:
        add("a11y_keyboard_trap", "high", {"left": trap["left"], "next": trap["next"]}, trap, [], template)
    if mouse := k["mouse_only"]:
        add("a11y_mouse_only", "medium", {"count": len(mouse)}, mouse[0], mouse[1:], template)
    return out


def _zoom_blocked(viewport: str) -> bool:
    v = viewport.lower().replace(" ", "")
    if re.search(r"user-scalable=(no|0)(?![\d.])", v):
        return True
    m = re.search(r"maximum-scale=([\d.]+)", v)
    try:
        return bool(m) and float(m.group(1)) < 2
    except ValueError:
        return False


def analyze_mobile(mobile: dict, obs: dict, step_idx: int) -> list[dict]:
    """The page at phone and tablet width, and what cannot be read at any width. Without a picture that shows it, nothing is said."""
    url, out = obs.get("url", ""), []
    wide = [("phone", "mobile_overflow", mobile), ("tablet", "tablet_overflow", mobile.get("tablet") or {})]
    for device, kind, m in wide:
        w = m.get("widest")
        if not w or m.get("overflow", 0) <= 2 or not m.get("screenshot"):
            continue
        out.append(_finding(kind, "medium", kind, {"px": m["overflow"], "width": m["width"], "tag": w["tag"]}, url, step_idx,
                            {"selector": w["selector"], "element_width": w["width"], "viewport": m["width"], "screenshot": obs.get("screenshot"),
                             "spot": {"shot": m["screenshot"], "sha256": m["screenshot_sha256"], "device": device, **w["box"]}}, path_of(url)))
        break  # too wide for both: one fault
    for x in mobile.get("layout", []):
        params = {"text": x["text"], "widths": len(x["devices"]), "width": x["width"]}
        ev = {"selector": x["selector"], "devices": x["devices"], "viewport": x["width"], "screenshot": obs.get("screenshot")}
        if x.get("shot"):
            ev["spot"] = {"shot": x["shot"], "sha256": x["sha256"], "device": x["device"], **x["box"]}
        if x["kind"] == "overlaps":
            kind, params["other"], ev["other"] = "text_overlap", x["other_text"], x["other"]
        elif x["kind"] == "edges":
            kind, params["px"], params["of"] = "control_cut", x["px"], x["of"]
        else:
            kind, params["px"], ev["way"] = "text_cut", x["px"], x["way"]
        words = [re.sub(r"\d+", "#", params[k]) for k in ("text", "other") if k in params]
        out.append(_finding(kind, "low" if kind == "text_cut" else "medium", kind, params, url, step_idx, ev, *words))  # one header on ten pages: one fault
    return out
