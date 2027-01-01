"""Tests for professional PDF report generation."""

from siteveriq.report_pdf import generate_report_html


MOCK_RUN = {"id": "test-run", "target_url": "https://example.com", "status": "done"}

MOCK_FINDINGS = [
    {
        "severity": "high",
        "title": "Missing HSTS header",
        "detail": "HTTP Strict Transport Security not set.",
        "fix": "Add HSTS header.",
        "text": {
            "en": {"title": "Missing HSTS", "detail": "HSTS not set.", "fix": "Add header."},
            "ar": {"title": "HSTS مفقود", "detail": "HSTS غير معين.", "fix": "أضف الترويسة."},
        },
        "evidence": {"engine": "security"},
    },
    {
        "severity": "medium",
        "title": "Slow LCP",
        "detail": "LCP is 4200ms.",
        "fix": "Optimize images.",
        "text": {
            "en": {"title": "Slow LCP", "detail": "LCP is 4200ms.", "fix": "Optimize."},
        },
        "evidence": {"engine": "performance"},
    },
]


class TestGenerateReportHtml:
    def test_returns_html_string(self):
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS)
        assert html.startswith("<!DOCTYPE html>")
        assert "</html>" in html

    def test_contains_target_url(self):
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS)
        assert "example.com" in html

    def test_contains_findings(self):
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS)
        assert "Missing HSTS" in html
        assert "Slow LCP" in html

    def test_contains_scores(self):
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS)
        assert "Overall Score" in html or "الدرجة الإجمالية" in html

    def test_arabic_report(self):
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS, lang="ar")
        assert 'dir="rtl"' in html
        assert "HSTS مفقود" in html

    def test_with_defense_recs(self):
        recs = [{"severity": "high", "effort": "quick", "impact": "high",
                 "title_en": "Enable HSTS", "title_ar": "تفعيل HSTS",
                 "detail_en": "Add header.", "detail_ar": "أضف الترويسة."}]
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS, defense_recs=recs)
        assert "Enable HSTS" in html
        assert "Defense Recommendations" in html

    def test_with_correlations(self):
        cors = [{"title": "Cookie theft chain", "detail": "Combined risk.", "chain": ["no-secure", "no-httponly"]}]
        html = generate_report_html(MOCK_RUN, MOCK_FINDINGS, correlations=cors)
        assert "Cookie theft chain" in html
        assert "Threat Correlations" in html

    def test_empty_findings(self):
        html = generate_report_html(MOCK_RUN, [])
        assert "No findings detected" in html

    def test_escapes_html(self):
        run = {**MOCK_RUN, "target_url": "https://example.com/<script>alert(1)</script>"}
        html = generate_report_html(run, [])
        assert "<script>" not in html
        assert "&lt;script&gt;" in html

    def test_says_how_a_problem_was_found(self):
        f = {**MOCK_FINDINGS[0], "evidence": {"proof": "reproduced", "expected": "a <total>", "actual": "nothing", "steps": ["open http://x/", 'press "Buy"'],
                                              "objective": "Buy a lamp", "found": {"at": 1767000000, "browser": "Chromium 140.0", "viewport": [1280, 800]}}}
        html = generate_report_html(MOCK_RUN, [f])
        for part in ("Buy a lamp", "<li>press &quot;Buy&quot;</li>", "a &lt;total&gt;", "UTC, Chromium 140.0, 1280×800"):
            assert part in html, part
        assert "شوهدت" in generate_report_html(MOCK_RUN, [f], lang="ar")
