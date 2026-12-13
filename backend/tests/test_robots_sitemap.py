"""Tests for robots.txt and sitemap analysis (security_checks module)."""

from siteveriq.security_checks import analyze_robots_txt, analyze_sitemap


class TestAnalyzeRobotsTxt:
    def test_missing_robots(self):
        findings, sitemaps = analyze_robots_txt("", "https://example.com")
        assert len(findings) == 1
        assert findings[0]["kind"] == "robots_missing"
        assert sitemaps == []

    def test_sensitive_disallow_paths(self):
        body = "User-agent: *\nDisallow: /admin\nDisallow: /api/internal\nDisallow: /login\n"
        findings, sitemaps = analyze_robots_txt(body, "https://example.com")
        kinds = [f["kind"] for f in findings]
        assert "robots_sensitive_paths" in kinds
        f = next(f for f in findings if f["kind"] == "robots_sensitive_paths")
        assert len(f["evidence"]["paths"]) == 3

    def test_safe_disallow(self):
        body = "User-agent: *\nDisallow: /images/\nDisallow: /tmp/\n"
        findings, _ = analyze_robots_txt(body, "https://example.com")
        kinds = [f["kind"] for f in findings]
        assert "robots_sensitive_paths" not in kinds

    def test_allows_all(self):
        body = "User-agent: *\nAllow: /\n"
        findings, _ = analyze_robots_txt(body, "https://example.com")
        kinds = [f["kind"] for f in findings]
        assert "robots_allows_all" in kinds

    def test_sitemap_extraction(self):
        body = "User-agent: *\nSitemap: https://example.com/sitemap.xml\nSitemap: https://example.com/sitemap2.xml\n"
        _, sitemaps = analyze_robots_txt(body, "https://example.com")
        assert len(sitemaps) == 2
        assert "https://example.com/sitemap.xml" in sitemaps

    def test_all_findings_have_required_fields(self):
        body = "User-agent: *\nDisallow: /admin\n"
        findings, _ = analyze_robots_txt(body, "https://example.com")
        for f in findings:
            assert "engine" in f
            assert "category" in f
            assert "kind" in f
            assert "severity" in f
            assert f["engine"] == "security"


class TestAnalyzeSitemap:
    def test_empty_sitemap(self):
        findings = analyze_sitemap("", "https://example.com/sitemap.xml", "https://example.com")
        assert findings == []

    def test_sensitive_urls_in_sitemap(self):
        body = """<?xml version="1.0"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/admin/users</loc></url>
            <url><loc>https://example.com/api/health</loc></url>
            <url><loc>https://example.com/about</loc></url>
        </urlset>"""
        findings = analyze_sitemap(body, "https://example.com/sitemap.xml", "https://example.com")
        kinds = [f["kind"] for f in findings]
        assert "sitemap_sensitive_urls" in kinds
        f = next(f for f in findings if f["kind"] == "sitemap_sensitive_urls")
        assert f["evidence"]["total_urls"] == 3

    def test_safe_sitemap(self):
        body = """<?xml version="1.0"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/about</loc></url>
            <url><loc>https://example.com/contact</loc></url>
        </urlset>"""
        findings = analyze_sitemap(body, "https://example.com/sitemap.xml", "https://example.com")
        kinds = [f["kind"] for f in findings]
        assert "sitemap_sensitive_urls" not in kinds
        assert "sitemap_enumeration" in kinds

    def test_enumeration_count(self):
        body = """<urlset>
            <url><loc>https://example.com/a</loc></url>
            <url><loc>https://example.com/b</loc></url>
            <url><loc>https://example.com/c</loc></url>
        </urlset>"""
        findings = analyze_sitemap(body, "https://example.com/sitemap.xml", "https://example.com")
        f = next(f for f in findings if f["kind"] == "sitemap_enumeration")
        assert f["evidence"]["url_count"] == 3

    def test_no_loc_tags(self):
        findings = analyze_sitemap("<urlset></urlset>", "https://example.com/sitemap.xml", "https://example.com")
        assert findings == []
