"""IronEye Engine 04: Performance Intelligence — deterministic performance checks.

Analyzes Core Web Vitals, resource loading, and page weight
based on evidence collected by the browser-side performance_observe.js.
"""

from __future__ import annotations

# Core Web Vitals thresholds (Google's published thresholds)
LCP_GOOD = 2500       # ms
LCP_POOR = 4000       # ms
FCP_GOOD = 1800       # ms
FCP_POOR = 3000       # ms
CLS_GOOD = 0.1
CLS_POOR = 0.25
TTFB_GOOD = 800       # ms
TTFB_POOR = 1800      # ms

# Resource thresholds
PAGE_WEIGHT_WARN = 3_000_000    # 3 MB total transfer
PAGE_WEIGHT_HIGH = 5_000_000    # 5 MB total transfer
RESOURCE_COUNT_WARN = 80
DOM_ELEMENTS_WARN = 1500
DOM_DEPTH_WARN = 32
RENDER_BLOCKING_WARN = 3
LATE_IMAGE_BYTES = 200_000
IMAGE_OVERSIZED_WARN = 3
LOAD_TIME_WARN = 5000           # ms


def _severity_from_thresholds(value: float, good: float, poor: float) -> str:
    if value <= good:
        return "ok"
    if value <= poor:
        return "medium"
    return "high"


def analyze_web_vitals(metrics: dict, url: str) -> list[dict]:
    """Analyze Core Web Vitals: LCP, FCP, CLS, TTFB."""
    findings: list[dict] = []

    lcp = metrics.get("lcp")
    if lcp is not None:
        sev = _severity_from_thresholds(lcp, LCP_GOOD, LCP_POOR)
        if sev != "ok":
            findings.append({
                "engine": "performance",
                "category": "web_vitals",
                "kind": "slow_lcp",
                "severity": sev,
                "title": "Slow Largest Contentful Paint",
                "detail": f"LCP is {lcp}ms (good: <{LCP_GOOD}ms, poor: >{LCP_POOR}ms).",
                "fix": "Optimize the largest element's load time — preload images, "
                       "reduce server response time, or remove render-blocking resources.",
                "url": url,
                "evidence": {
                    "lcp_ms": lcp,
                    "element": metrics.get("lcp_element"),
                    "resource_url": metrics.get("lcp_url"),
                },
                "confidence": "verified",
            })

    fcp = metrics.get("fcp")
    if fcp is not None:
        sev = _severity_from_thresholds(fcp, FCP_GOOD, FCP_POOR)
        if sev != "ok":
            findings.append({
                "engine": "performance",
                "category": "web_vitals",
                "kind": "slow_fcp",
                "severity": sev,
                "title": "Slow First Contentful Paint",
                "detail": f"FCP is {fcp}ms (good: <{FCP_GOOD}ms, poor: >{FCP_POOR}ms).",
                "fix": "Eliminate render-blocking resources, inline critical CSS, "
                       "and defer non-essential scripts.",
                "url": url,
                "evidence": {"fcp_ms": fcp},
                "confidence": "verified",
            })

    cls = metrics.get("cls")
    if cls is not None:
        sev = _severity_from_thresholds(cls, CLS_GOOD, CLS_POOR)
        if sev != "ok":
            findings.append({
                "engine": "performance",
                "category": "web_vitals",
                "kind": "high_cls",
                "severity": sev,
                "title": "High Cumulative Layout Shift",
                "detail": f"CLS is {cls} (good: <{CLS_GOOD}, poor: >{CLS_POOR}).",
                "fix": "Set explicit dimensions on images and embeds, "
                       "avoid inserting content above existing content.",
                "url": url,
                "evidence": {"cls": cls},
                "confidence": "verified",
            })

    return findings


def analyze_timing(timing: dict, url: str) -> list[dict]:
    """Analyze page load timing: TTFB, total load time."""
    findings: list[dict] = []

    ttfb = timing.get("ttfb")
    if ttfb is not None:
        sev = _severity_from_thresholds(ttfb, TTFB_GOOD, TTFB_POOR)
        if sev != "ok":
            findings.append({
                "engine": "performance",
                "category": "timing",
                "kind": "slow_ttfb",
                "severity": sev,
                "title": "Slow Time to First Byte",
                "detail": f"TTFB is {ttfb}ms (good: <{TTFB_GOOD}ms, poor: >{TTFB_POOR}ms).",
                "fix": "Optimize server processing, use caching, "
                       "or move to a faster hosting provider or CDN.",
                "url": url,
                "evidence": {"ttfb_ms": ttfb},
                "confidence": "verified",
            })

    load = timing.get("load_event")
    if load is not None and load > LOAD_TIME_WARN:
        findings.append({
            "engine": "performance",
            "category": "timing",
            "kind": "slow_page_load",
            "severity": "high" if load > LOAD_TIME_WARN * 2 else "medium",
            "title": "Slow page load",
            "detail": f"Full page load took {load}ms.",
            "fix": "Reduce the number and size of resources, "
                   "defer non-critical assets, and optimize server response.",
            "url": url,
            "evidence": {"load_ms": load, "timing": timing},
            "confidence": "verified",
        })

    return findings


def analyze_resources(resources: dict, url: str) -> list[dict]:
    """Analyze resource count, page weight, and render-blocking resources."""
    findings: list[dict] = []

    total_bytes = resources.get("total_transfer_bytes", 0)
    if total_bytes > PAGE_WEIGHT_WARN:
        findings.append({
            "engine": "performance",
            "category": "resources",
            "kind": "heavy_page",
            "severity": "high" if total_bytes > PAGE_WEIGHT_HIGH else "medium",
            "title": "Heavy page weight",
            "detail": f"Total transfer size is {total_bytes // 1024}KB "
                      f"({total_bytes // (1024 * 1024)}MB).",
            "fix": "Compress images, minify CSS/JS, enable gzip/brotli, "
                   "and remove unused resources.",
            "url": url,
            "evidence": {
                "total_bytes": total_bytes,
                "by_type": resources.get("by_type", {}),
            },
            "confidence": "verified",
        })

    total_count = resources.get("total_count", 0)
    if total_count > RESOURCE_COUNT_WARN:
        findings.append({
            "engine": "performance",
            "category": "resources",
            "kind": "too_many_requests",
            "severity": "medium",
            "title": "Too many HTTP requests",
            "detail": f"Page loads {total_count} resources.",
            "fix": "Bundle scripts and styles, use CSS sprites or SVGs, "
                   "and lazy-load below-the-fold content.",
            "url": url,
            "evidence": {"resource_count": total_count},
            "confidence": "verified",
        })

    render_blocking = resources.get("render_blocking_count", 0)
    if render_blocking > RENDER_BLOCKING_WARN:
        findings.append({
            "engine": "performance",
            "category": "resources",
            "kind": "render_blocking_resources",
            "severity": "medium",
            "title": "Many render-blocking resources",
            "detail": f"{render_blocking} resources block page rendering.",
            "fix": "Defer non-critical CSS/JS with async or defer attributes, "
                   "and inline critical CSS.",
            "url": url,
            "evidence": {"render_blocking_count": render_blocking},
            "confidence": "verified",
        })

    return findings


def analyze_dom(metrics: dict, url: str) -> list[dict]:
    """Analyze DOM size and depth."""
    findings: list[dict] = []

    elements = metrics.get("dom_elements", 0)
    if elements > DOM_ELEMENTS_WARN:
        findings.append({
            "engine": "performance",
            "category": "dom",
            "kind": "large_dom",
            "severity": "medium",
            "title": "Large DOM size",
            "detail": f"The page has {elements} DOM elements.",
            "fix": "Reduce DOM complexity — use virtual scrolling for long lists, "
                   "and simplify deeply nested layouts.",
            "url": url,
            "evidence": {"dom_elements": elements},
            "confidence": "verified",
        })

    depth = metrics.get("dom_depth", 0)
    if depth > DOM_DEPTH_WARN:
        findings.append({
            "engine": "performance",
            "category": "dom",
            "kind": "deep_dom",
            "severity": "low",
            "title": "Deep DOM nesting",
            "detail": f"Maximum DOM nesting depth is {depth}.",
            "fix": "Flatten the DOM structure — reduce unnecessary wrapper elements.",
            "url": url,
            "evidence": {"dom_depth": depth},
            "confidence": "verified",
        })

    return findings


def analyze_images(metrics: dict, url: str) -> list[dict]:
    """Analyze image optimization."""
    findings: list[dict] = []

    missing_dims = metrics.get("images_missing_dimensions", 0)
    total_images = metrics.get("images_total", 0)
    if missing_dims > 0 and total_images > 0:
        findings.append({
            "engine": "performance",
            "category": "images",
            "kind": "images_missing_dimensions",
            "severity": "medium" if missing_dims > 3 else "low",
            "title": "Images without explicit dimensions",
            "detail": f"{missing_dims} of {total_images} images lack width/height attributes.",
            "fix": "Add explicit width and height attributes to <img> elements "
                   "to prevent layout shifts.",
            "url": url,
            "evidence": {"missing": missing_dims, "total": total_images},
            "confidence": "verified",
        })

    oversized = metrics.get("images_oversized", 0)
    if oversized >= IMAGE_OVERSIZED_WARN:
        findings.append({
            "engine": "performance",
            "category": "images",
            "kind": "images_oversized",
            "severity": "medium",
            "title": "Oversized images",
            "detail": f"{oversized} images are at least 2x larger than their displayed size.",
            "fix": "Serve images at the displayed size with srcset, "
                   "or use responsive image techniques.",
            "url": url,
            "evidence": {"oversized_count": oversized},
            "confidence": "verified",
        })

    late, late_bytes = metrics.get("images_late", 0), metrics.get("images_late_bytes", 0)
    if late >= 3 and late_bytes >= LATE_IMAGE_BYTES:
        findings.append({
            "engine": "performance",
            "category": "images",
            "kind": "images_not_lazy",
            "severity": "low",
            "title": "Images far below are loaded at once",
            "detail": f"{late} images far below the first screen ({late_bytes // 1000} KB) are loaded together with the page.",
            "fix": 'Add loading="lazy" to below-the-fold images.',
            "url": url,
            "evidence": {"late": late, "bytes": late_bytes, "total": total_images},
            "confidence": "verified",
        })

    return findings


def performance_score(findings: list[dict]) -> int:
    """Score 0–100 based on performance findings."""
    points = {"high": 15, "medium": 8, "low": 3, "info": 0}
    penalty = sum(points.get(f.get("severity", "info"), 0) for f in findings)
    return max(0, 100 - penalty)
