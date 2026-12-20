"""Server-side validation for user preferences and organization branding.

Mirrors web/lib/contrast.ts and web/lib/themes.ts: a custom colour is stored only if it
reaches WCAG AA (4.5:1) both as text on the surfaces it will sit on and against its own
on-colour (button text). The browser re-checks before applying.
"""

from __future__ import annotations

import re

HEX = re.compile(r"^#[0-9a-f]{6}$")
PALETTES = ("owl", "ironeye", "forest", "standard", "enterprise")
APPEARANCES = ("system", "light", "dark", "oled")
SURFACES = {
    "owl": {"light": "#fffaf0", "dark": "#2a170c", "oled": "#0a0a0a"},
    "ironeye": {"light": "#ffffff", "dark": "#0f1724", "oled": "#0a0a0a"},
    "forest": {"light": "#fffdf8", "dark": "#13271e", "oled": "#0a0a0a"},
    "standard": {"light": "#ffffff", "dark": "#171a20", "oled": "#0a0a0a"},
    "enterprise": {"light": "#ffffff", "dark": "#111a2b", "oled": "#0a0a0a"},
}
DEFAULT_PREFS = {"lang": "en", "palette": "owl", "appearance": "system",
                 "accentLight": None, "accentDark": None, "motion": "system"}


class PrefsError(ValueError):
    pass


def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def accent_ok(accent: str, surface: str) -> bool:
    # Same on-colour rule as web/lib/contrast.ts onColor(): white unless near-black reads better.
    on = "#ffffff" if contrast(accent, "#ffffff") >= contrast(accent, "#0b0d10") else "#0b0d10"
    return contrast(accent, surface) >= 4.5 and contrast(accent, on) >= 4.5


def _hex(v: object, field: str) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str) or not HEX.match(v.lower()):
        raise PrefsError(f"{field} must be a #rrggbb colour or null.")
    return v.lower()


def validate_prefs(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise PrefsError("Preferences must be an object.")
    unknown = set(raw) - set(DEFAULT_PREFS)
    if unknown:
        raise PrefsError(f"Unknown preference(s): {', '.join(sorted(unknown))}.")
    p = {**DEFAULT_PREFS, **raw}
    if p["lang"] not in ("en", "ar"):
        raise PrefsError("lang must be en or ar.")
    if p["palette"] not in PALETTES:
        raise PrefsError("Unknown palette.")
    if p["appearance"] not in APPEARANCES:
        raise PrefsError("Unknown appearance.")
    if p["motion"] not in ("system", "reduce"):
        raise PrefsError("motion must be system or reduce.")
    p["accentLight"] = _hex(p["accentLight"], "accentLight")
    p["accentDark"] = _hex(p["accentDark"], "accentDark")
    s = SURFACES[p["palette"]]
    if p["accentLight"] and not accent_ok(p["accentLight"], s["light"]):
        raise PrefsError("accentLight does not meet WCAG AA contrast on light surfaces.")
    if p["accentDark"] and not all(accent_ok(p["accentDark"], s[k]) for k in ("dark", "oled")):
        raise PrefsError("accentDark does not meet WCAG AA contrast on dark surfaces.")
    return p


def validate_brand_accent(v: object) -> str | None:
    """Brand colour used in reports (white page): must read as text and carry button text."""
    color = _hex(v, "brand_accent")
    if color and not accent_ok(color, "#ffffff"):
        raise PrefsError("brand_accent does not meet WCAG AA contrast on a white report page.")
    return color
