"""Deterministic checks over real browser observations.

Every finding is derived from data the worker observed (status codes, DOM,
console, network) and carries the evidence that produced it. Same site state
and same actions produce the same findings and fingerprints. Nothing here
calls an AI model.
"""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from .messages import render

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
MONEY_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")
QTY_H = re.compile(r"qty|quantity|الكمية|كمية", re.I)
LINE_H = re.compile(r"line|total|amount|الإجمالي|المبلغ", re.I)
PRICE_H = re.compile(r"price|unit|سعر", re.I)
SUBTOTAL_L = re.compile(r"sub-?total|المجموع الفرعي", re.I)
TOTAL_L = re.compile(r"total|الإجمالي|المجموع", re.I)
ADJUST_L = re.compile(r"ship|tax|vat|discount|fee|coupon|الشحن|ضريبة|خصم", re.I)
TOL = Decimal("0.01")


def fingerprint(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:24]


# Settings of the whole site: the same problem on every page is one finding with many occurrences.
SITE_WIDE = {"headers", "csp", "cors", "cookies", "tls", "exposure", "sri"}
ONE_TEMPLATE = {"too_many_requests", "large_dom", "deep_dom", "images_oversized", "images_not_lazy", "images_missing_dimensions"}  # the same on every page


def with_fingerprint(f: dict) -> dict:
    """Identify a security/performance finding. Numbers in titles (days, counts) change between runs, so they are left out."""
    if "fingerprint" not in f:
        # The query is left out: /?lang=ar and /?lang=en are the same template with the same fault.
        page = "" if f.get("category") in SITE_WIDE or f["kind"] in ONE_TEMPLATE else urlsplit(f.get("url") or "").path
        page = (f.get("evidence") or {}).get("form_action") or page  # one "add to cart" form stands on every product page
        f["fingerprint"] = fingerprint(f["kind"], re.sub(r"\b\d+\b", "#", f["title"]), page,
                                       (f.get("evidence") or {}).get("resource_url", ""))
        f["evidence"] = {**(f.get("evidence") or {}), "engine": f.get("engine"), "category": f.get("category")}
    return f


def path_of(url: str) -> str:
    p = urlsplit(url)
    return p.path + (("?" + p.query) if p.query else "")


def parse_money(text: str) -> Decimal | None:
    m = MONEY_RE.search((text or "").translate(ARABIC_DIGITS))
    if not m:
        return None
    try:
        return Decimal(m.group(0).replace(",", ""))
    except InvalidOperation:
        return None


def _finding(kind, severity, msg, params, url, step_idx, evidence, *fp_parts) -> dict:
    """A finding whose English text is rendered from `msg` + `params` (see messages.py)."""
    title, detail = render(msg, params, "en")
    return {
        "fingerprint": fingerprint(kind, *fp_parts),
        "kind": kind,
        "severity": severity,
        "title": title,
        "detail": detail,
        "msg": msg,
        "params": params,
        "url": url,
        "step_idx": step_idx,
        "evidence": evidence,
    }


def analyze_tables(obs: dict, step_idx: int, shot: str | None) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    passed: list[str] = []
    url = obs.get("url", "")
    for t_i, table in enumerate(obs.get("tables", [])):
        rows = table.get("rows", [])
        header = next((r for r in rows if r and all(parse_money(c) is None for c in r) and len(r) >= 3), None)
        if not header:
            continue
        qcol = next((i for i, h in enumerate(header) if QTY_H.search(h)), None)
        lcol = next((i for i in range(len(header) - 1, -1, -1) if LINE_H.search(header[i])), None)
        pcol = next((i for i, h in enumerate(header) if PRICE_H.search(h) and i != lcol), None)
        if None in (qcol, lcol, pcol):
            continue
        items, summaries, adjustments = [], [], []
        for r in rows:
            if r is header:
                continue
            if len(r) == len(header):
                qty, unit, line = (parse_money(r[qcol]), parse_money(r[pcol]), parse_money(r[lcol]))
                if qty is not None and unit is not None and line is not None and qty == qty.to_integral_value():
                    items.append((r, qty, unit, line))
                    continue
            label = " ".join(c for c in r[:-1] if c)
            value = parse_money(r[-1]) if r else None
            if value is not None and ADJUST_L.search(label):
                adjustments.append(label)
            elif value is not None and TOTAL_L.search(label):
                summaries.append((label, value, r))
        for r, qty, unit, line in items:
            expected = unit * qty
            if abs(expected - line) > TOL:
                findings.append(_finding(
                    "business_logic_line_total", "high", "business_logic_line_total",
                    {"row": r[0], "unit": str(unit), "qty": str(qty), "expected": str(expected), "line": str(line)},
                    url, step_idx,
                    {"table": table["selector"], "row": r, "expected": str(expected), "actual": str(line), "screenshot": shot},
                    urlsplit(url).path, t_i, r[0]))
            else:
                passed.append(f"Line total for '{r[0]}' = {unit} × {qty}")
        if not items:
            continue
        line_sum = sum((x[3] for x in items), Decimal("0"))
        target = next((s for s in summaries if SUBTOTAL_L.search(s[0])), None)
        if target is None and len(summaries) == 1 and not adjustments:
            target = summaries[0]
        if target is None:
            continue
        label, value, row = target
        if abs(value - line_sum) > TOL:
            findings.append(_finding(
                "business_logic_subtotal", "high", "business_logic_subtotal",
                {"count": len(items), "sum": str(line_sum), "label": label, "value": str(value)},
                url, step_idx,
                {"table": table["selector"], "line_totals": [str(x[3]) for x in items], "expected": str(line_sum),
                 "actual": str(value), "row": row, "screenshot": shot},
                urlsplit(url).path, t_i))
        else:
            passed.append(f"'{label}' equals sum of line totals ({line_sum})")
    return findings, passed


def analyze_page(obs: dict, step_idx: int, *, is_form_submit: bool) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    passed: list[str] = []
    if not obs:
        return findings, passed
    url = obs.get("url", "")
    shot = obs.get("screenshot")
    sig = obs.get("signals", {})
    status = sig.get("main_status")
    p = path_of(url)

    if status is not None and not is_form_submit and url.startswith("http"):
        if status >= 500:
            findings.append(_finding("http_5xx", "high", "http_5xx", {"status": status, "path": p},
                                     url, step_idx, {"status": status, "screenshot": shot}, p))
        elif status >= 400 and status != 401:  # 401 asks for a sign-in: not a dead end
            findings.append(_finding("http_4xx_page", "medium", "http_4xx_page",
                                     {"status": status, "path": p}, url, step_idx, {"status": status, "screenshot": shot}, p))

    stopped = any(b.get("layer") == "read_only" for b in sig.get("blocked_requests", []))
    ours = lambda err: stopped and re.search(r"fetch|network|load failed|xhr|request", err, re.I)  # noqa: E731  our own block, not the site's fault
    for err in sig.get("page_errors", []):
        if ours(err):
            continue
        findings.append(_finding("js_error", "medium", "js_error",
                                 {"message": err.splitlines()[0][:300]}, url, step_idx, {"error": err, "screenshot": shot},
                                 p, err.splitlines()[0][:200]))
    for err in sig.get("console_errors", []):
        if "Failed to load resource" in err or ours(err):
            continue  # covered by broken_resource with the exact URL
        findings.append(_finding("console_error", "low", "console_error", {"message": err[:300]}, url, step_idx,
                                 {"error": err}, re.sub(r"\d+", "#", err[:200])))  # one script of the template: one error
    for r in sig.get("bad_responses", []):
        if r.get("resource_type") in ("fetch", "xhr") and (r["status"] == 401 or r["status"] in (400, 409, 422) and (is_form_submit or urlsplit(url).query)):
            continue  # the site refused what was typed or put in the address, or asks to sign in: no broken resource
        sev = "medium" if r["status"] >= 500 or r.get("resource_type") in ("script", "stylesheet") else "low"
        findings.append(_finding("broken_resource", sev, "broken_resource",
                                 {"status": r["status"], "type": r.get("resource_type"), "resource": path_of(r["url"]),
                                  "page": p},
                                 url, step_idx, {"resource": r}, path_of(r["url"]), r["status"]))
    for b in sig.get("blocked_requests", []):
        if b.get("layer") == "read_only":
            continue  # listed in the report as skipped
        host = urlsplit(b["url"]).netloc
        findings.append(_finding("egress_blocked", "info", "egress_blocked",
                                 {"type": b.get("resource_type"), "host": host, "layer": b.get("layer")},
                                 url, step_idx, {"request": b, "page": p}, host, b.get("layer")))

    if "observe_error" in obs or not url.startswith("http"):
        return findings, passed
    if status is not None and status >= 500:
        return findings, passed  # error pages are reported as errors, not audited for a11y

    if not obs.get("lang"):
        findings.append(_finding("a11y_lang", "low", "a11y_lang", {}, url, step_idx, {"screenshot": shot}, p))
    if not obs.get("title"):
        findings.append(_finding("a11y_title", "low", "a11y_title", {},
                                 url, step_idx, {"screenshot": shot}, p))
    for img in obs.get("imagesMissingAlt", []):
        findings.append(_finding("a11y_img_alt", "medium", "a11y_img_alt",
                                 {"src": path_of(img["src"])}, url, step_idx,
                                 {"selector": img["selector"], "src": img["src"], "screenshot": shot}, path_of(img["src"])))
    for f in obs.get("fieldsMissingLabel", []):
        findings.append(_finding("a11y_field_label", "medium",
                                 "a11y_field_label.placeholder" if f.get("placeholder") else "a11y_field_label",
                                 {"field": f.get("name") or f["selector"], "placeholder": f.get("placeholder")},
                                 url, step_idx, {"selector": f["selector"], "name": f.get("name"), "screenshot": shot},
                                 p, f.get("name") or f["selector"]))
    for b in obs.get("unnamedButtons", []):
        findings.append(_finding("a11y_unnamed_control", "medium", "a11y_unnamed_control",
                                 {"tag": b["tag"], "selector": b["selector"]}, url, step_idx,
                                 {"selector": b["selector"], "screenshot": shot}, p, b["selector"]))
    if obs.get("lang", "").lower().startswith("ar") and obs.get("dir", "").lower() != "rtl":
        findings.append(_finding("i18n_rtl", "medium", "i18n_rtl", {}, url, step_idx, {"screenshot": shot}, p))

    tf, tp = analyze_tables(obs, step_idx, shot)
    return findings + tf, passed + tp


def analyze_form_submit(action: dict, result: dict, step_idx: int) -> tuple[list[dict], list[str]]:
    findings: list[dict] = []
    passed: list[str] = []
    obs = result.get("observation") or {}
    url = obs.get("url", "")
    status = (obs.get("signals") or {}).get("main_status")
    shot = obs.get("screenshot")
    variant = action.get("variant")
    key = action.get("form_key")
    native = result.get("native_validation") or {}
    alerts = obs.get("alerts", [])
    spot = {"spot": result["spot"]} if result.get("spot") else {}
    sent_values = {k: v for k, v in action.get("values", {}).items()}

    if result.get("submitted") and status is not None and status >= 500:
        msg = f"form_submit_error.{variant}" if variant in ("i18n", "missing") else "form_submit_error"
        findings.append(_finding("form_submit_error", "high", msg,
                                 {"form": key, "variant": variant, "status": status}, url, step_idx,
                                 {"status": status, "variant": variant, "values_sent": sent_values, "screenshot": shot} | spot,
                                 key, variant))
        return findings, passed

    if variant == "missing":
        omitted = action.get("omitted_field", {})
        label = omitted.get("label")
        if native.get("valid") is False and not native.get("novalidate"):
            passed.append(f"Required field '{label}' blocked by browser validation")
        elif not result.get("submitted"):
            passed.append(f"Form with empty '{label}' was not submitted")
        elif (status is not None and 400 <= status < 500) or alerts:
            passed.append(f"Server rejected empty '{label}' (HTTP {status}{', alert shown' if alerts else ''})")
        elif status is not None and status < 400:
            findings.append(_finding(
                "form_required_not_enforced", "high", "form_required_not_enforced",
                {"label": label, "status": status},
                url, step_idx,
                {"omitted_field": omitted, "status": status, "page_title": obs.get("title"),
                 "page_text_excerpt": (obs.get("text") or "")[:300], "screenshot": shot} | spot,
                key, omitted.get("name") or omitted.get("selector")))
    elif result.get("submitted") and status is not None and status < 400:
        passed.append(f"Form {key} ({variant}) accepted with HTTP {status}")
    return findings, passed


def analyze_links(link_results: list[dict], found_on: dict[str, str]) -> list[dict]:
    findings = []
    for r in link_results:
        st = r.get("status")
        if st is not None and (st >= 400):
            p = path_of(r["url"])
            findings.append(_finding("broken_link", "high" if st >= 500 else "medium", "broken_link",
                                     {"status": st, "path": p}, r["url"], None,
                                     {"status": st, "found_on": found_on.get(r["url"])}, p, st))
    return findings
