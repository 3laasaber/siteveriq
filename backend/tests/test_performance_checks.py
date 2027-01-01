"""Tests for Engine 04: Performance Intelligence checks."""

from siteveriq.performance_checks import (
    analyze_dom,
    analyze_images,
    analyze_resources,
    analyze_timing,
    analyze_web_vitals,
    performance_score,
)

URL = "https://example.com/"


class TestWebVitals:
    def test_good_lcp_no_finding(self):
        assert analyze_web_vitals({"lcp": 2000}, URL) == []

    def test_slow_lcp_medium(self):
        findings = analyze_web_vitals({"lcp": 3500}, URL)
        assert len(findings) == 1
        assert findings[0]["kind"] == "slow_lcp"
        assert findings[0]["severity"] == "medium"

    def test_poor_lcp_high(self):
        findings = analyze_web_vitals({"lcp": 5000}, URL)
        assert len(findings) == 1
        assert findings[0]["severity"] == "high"

    def test_good_fcp_no_finding(self):
        assert analyze_web_vitals({"fcp": 1500}, URL) == []

    def test_slow_fcp(self):
        findings = analyze_web_vitals({"fcp": 2500}, URL)
        assert len(findings) == 1
        assert findings[0]["kind"] == "slow_fcp"

    def test_good_cls_no_finding(self):
        assert analyze_web_vitals({"cls": 0.05}, URL) == []

    def test_high_cls(self):
        findings = analyze_web_vitals({"cls": 0.15}, URL)
        assert len(findings) == 1
        assert findings[0]["kind"] == "high_cls"
        assert findings[0]["severity"] == "medium"

    def test_poor_cls(self):
        findings = analyze_web_vitals({"cls": 0.3}, URL)
        assert findings[0]["severity"] == "high"

    def test_missing_metrics_no_findings(self):
        assert analyze_web_vitals({}, URL) == []


class TestTiming:
    def test_good_ttfb(self):
        assert analyze_timing({"ttfb": 500}, URL) == []

    def test_slow_ttfb(self):
        findings = analyze_timing({"ttfb": 1200}, URL)
        assert len(findings) == 1
        assert findings[0]["kind"] == "slow_ttfb"

    def test_slow_page_load(self):
        findings = analyze_timing({"load_event": 7000}, URL)
        assert len(findings) == 1
        assert findings[0]["kind"] == "slow_page_load"

    def test_fast_load_no_finding(self):
        assert analyze_timing({"load_event": 3000}, URL) == []


class TestResources:
    def test_light_page_no_finding(self):
        assert analyze_resources({"total_transfer_bytes": 500_000, "total_count": 30, "render_blocking_count": 1}, URL) == []

    def test_heavy_page(self):
        findings = analyze_resources({"total_transfer_bytes": 4_000_000, "total_count": 30, "render_blocking_count": 1}, URL)
        assert any(f["kind"] == "heavy_page" for f in findings)

    def test_too_many_requests(self):
        findings = analyze_resources({"total_transfer_bytes": 500_000, "total_count": 100, "render_blocking_count": 1}, URL)
        assert any(f["kind"] == "too_many_requests" for f in findings)

    def test_render_blocking(self):
        findings = analyze_resources({"total_transfer_bytes": 500_000, "total_count": 30, "render_blocking_count": 5}, URL)
        assert any(f["kind"] == "render_blocking_resources" for f in findings)


class TestDom:
    def test_small_dom_no_finding(self):
        assert analyze_dom({"dom_elements": 500, "dom_depth": 10}, URL) == []

    def test_large_dom(self):
        findings = analyze_dom({"dom_elements": 2000, "dom_depth": 10}, URL)
        assert any(f["kind"] == "large_dom" for f in findings)

    def test_deep_dom(self):
        findings = analyze_dom({"dom_elements": 500, "dom_depth": 40}, URL)
        assert any(f["kind"] == "deep_dom" for f in findings)


class TestImages:
    def test_no_images_no_findings(self):
        assert analyze_images({"images_total": 0}, URL) == []

    def test_missing_dimensions(self):
        findings = analyze_images({"images_total": 10, "images_missing_dimensions": 5, "images_oversized": 0, "images_lazy": 5}, URL)
        assert any(f["kind"] == "images_missing_dimensions" for f in findings)

    def test_oversized(self):
        findings = analyze_images({"images_total": 10, "images_missing_dimensions": 0, "images_oversized": 4, "images_lazy": 5}, URL)
        assert any(f["kind"] == "images_oversized" for f in findings)

    def test_not_lazy(self):
        findings = analyze_images({"images_total": 10, "images_missing_dimensions": 0, "images_oversized": 0, "images_lazy": 1, "images_late": 6, "images_late_bytes": 900_000}, URL)
        assert any(f["kind"] == "images_not_lazy" for f in findings)

    def test_small_images_gain_nothing_from_waiting(self):
        findings = analyze_images({"images_total": 10, "images_missing_dimensions": 0, "images_oversized": 0, "images_lazy": 0, "images_late": 6, "images_late_bytes": 9_000}, URL)
        assert not any(f["kind"] == "images_not_lazy" for f in findings)

    def test_all_lazy_no_finding(self):
        findings = analyze_images({"images_total": 10, "images_missing_dimensions": 0, "images_oversized": 0, "images_lazy": 10}, URL)
        assert not any(f["kind"] == "images_not_lazy" for f in findings)


class TestPerformanceScore:
    def test_perfect(self):
        assert performance_score([]) == 100

    def test_high_finding(self):
        score = performance_score([{"severity": "high"}])
        assert score == 85

    def test_many_findings(self):
        score = performance_score([
            {"severity": "high"},
            {"severity": "high"},
            {"severity": "medium"},
            {"severity": "medium"},
            {"severity": "low"},
        ])
        assert score == 100 - 15 - 15 - 8 - 8 - 3
        assert score == 51

    def test_floor_at_zero(self):
        score = performance_score([{"severity": "high"}] * 20)
        assert score == 0
