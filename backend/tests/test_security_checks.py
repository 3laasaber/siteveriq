"""Tests for Engine 02 — Security Assessment checks."""

from __future__ import annotations

import pytest
from siteveriq.security_checks import (
    analyze_security_headers,
    analyze_cookies,
    analyze_mixed_content,
    analyze_exposed_paths,
    analyze_page_source_secrets,
    analyze_form_security,
    security_score,
)


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

class TestSecurityHeaders:
    def test_all_headers_missing(self):
        findings = analyze_security_headers({}, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "missing_hsts" in kinds
        assert "missing_csp" in kinds
        assert "missing_xcto" in kinds
        assert "missing_xfo" in kinds
        assert "missing_referrer_policy" in kinds
        assert "missing_permissions_policy" in kinds
        assert all(f["confidence"] == "verified" for f in findings)

    def test_all_headers_present(self):
        headers = {
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            "Content-Security-Policy": "default-src 'self'",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "camera=(), microphone=()",
        }
        findings = analyze_security_headers(headers, "https://example.com")
        assert findings == []

    def test_weak_hsts(self):
        headers = {"Strict-Transport-Security": "max-age=3600"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "weak_hsts" in kinds

    def test_csp_unsafe_inline(self):
        headers = {"Content-Security-Policy": "script-src 'self' 'unsafe-inline'"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_unsafe_inline" in kinds

    def test_csp_unsafe_eval(self):
        headers = {"Content-Security-Policy": "script-src 'self' 'unsafe-eval'"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_unsafe_eval" in kinds

    def test_deprecated_xss_protection(self):
        headers = {"X-XSS-Protection": "1; mode=block"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "deprecated_xss_protection" in kinds

    def test_xss_protection_zero_ok(self):
        headers = {"X-XSS-Protection": "0"}
        findings = analyze_security_headers(headers, "https://example.com")
        assert not any(f["kind"] == "deprecated_xss_protection" for f in findings)

    def test_server_version_disclosure(self):
        headers = {"Server": "Apache/2.4.51"}
        findings = analyze_security_headers(headers, "https://example.com")
        assert any(f["kind"] == "server_version_disclosure" for f in findings)

    def test_server_no_version_ok(self):
        headers = {"Server": "nginx"}
        findings = analyze_security_headers(headers, "https://example.com")
        assert not any(f["kind"] == "server_version_disclosure" for f in findings)

    def test_powered_by_disclosure(self):
        headers = {"X-Powered-By": "Express"}
        findings = analyze_security_headers(headers, "https://example.com")
        assert any(f["kind"] == "powered_by_disclosure" for f in findings)


# ---------------------------------------------------------------------------
# Cookies
# ---------------------------------------------------------------------------

class TestCookies:
    def test_session_cookie_missing_flags(self):
        cookies = [{"name": "session_id", "secure": False, "httpOnly": False, "sameSite": ""}]
        findings = analyze_cookies(cookies, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "cookie_no_secure" in kinds
        assert "cookie_no_httponly" in kinds
        assert "cookie_no_samesite" in kinds

    def test_secure_session_cookie_ok(self):
        cookies = [{"name": "session_id", "secure": True, "httpOnly": True, "sameSite": "Lax"}]
        findings = analyze_cookies(cookies, "https://example.com")
        assert findings == []

    def test_non_session_cookie_less_strict(self):
        cookies = [{"name": "theme", "secure": False, "httpOnly": False, "sameSite": ""}]
        findings = analyze_cookies(cookies, "https://example.com")
        # Only missing Secure on HTTPS, no httpOnly/sameSite for non-session cookies
        assert len(findings) == 1
        assert findings[0]["kind"] == "cookie_no_secure"
        assert findings[0]["severity"] == "medium"

    def test_http_page_no_secure_flag_check(self):
        cookies = [{"name": "session_id", "secure": False, "httpOnly": True, "sameSite": "Strict"}]
        findings = analyze_cookies(cookies, "http://example.com")
        # Secure flag only matters on HTTPS
        assert not any(f["kind"] == "cookie_no_secure" for f in findings)


# ---------------------------------------------------------------------------
# Mixed content
# ---------------------------------------------------------------------------

class TestMixedContent:
    def test_http_script_on_https_page(self):
        resources = [{"url": "http://cdn.example.com/app.js", "type": "script"}]
        findings = analyze_mixed_content("https://example.com", resources)
        assert len(findings) == 1
        assert findings[0]["severity"] == "high"

    def test_http_image_medium_severity(self):
        resources = [{"url": "http://cdn.example.com/logo.png", "type": "image"}]
        findings = analyze_mixed_content("https://example.com", resources)
        assert len(findings) == 1
        assert findings[0]["severity"] == "medium"

    def test_http_page_no_mixed_content(self):
        resources = [{"url": "http://cdn.example.com/app.js", "type": "script"}]
        findings = analyze_mixed_content("http://example.com", resources)
        assert findings == []

    def test_https_resources_ok(self):
        resources = [{"url": "https://cdn.example.com/app.js", "type": "script"}]
        findings = analyze_mixed_content("https://example.com", resources)
        assert findings == []


# ---------------------------------------------------------------------------
# Exposed paths
# ---------------------------------------------------------------------------

class TestExposedPaths:
    def test_env_file_exposed(self):
        paths = [{"path": ".env", "status": 200, "content_type": "text/plain"}]
        findings = analyze_exposed_paths(paths)
        assert len(findings) == 1
        assert findings[0]["severity"] == "high"

    def test_git_config_exposed(self):
        paths = [{"path": ".git/config", "status": 200, "content_type": "text/plain"}]
        findings = analyze_exposed_paths(paths)
        assert any(f["kind"] == "sensitive_path_exposed" for f in findings)

    def test_404_not_a_finding(self):
        paths = [{"path": ".env", "status": 404, "content_type": "text/html"}]
        findings = analyze_exposed_paths(paths)
        assert findings == []


# ---------------------------------------------------------------------------
# Page source secrets
# ---------------------------------------------------------------------------

class TestPageSourceSecrets:
    def test_api_key_in_source(self):
        html = '<script>var API_KEY = "sk_live_abcdefghij1234567890";</script>'
        findings = analyze_page_source_secrets(html, "https://example.com")
        assert len(findings) == 1
        assert findings[0]["severity"] == "critical"
        assert findings[0]["confidence"] == "suspected"

    def test_private_key_in_source(self):
        html = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow..."
        findings = analyze_page_source_secrets(html, "https://example.com")
        assert any(f["kind"] == "secret_in_source" for f in findings)

    def test_clean_source_ok(self):
        html = "<html><body><h1>Hello World</h1></body></html>"
        findings = analyze_page_source_secrets(html, "https://example.com")
        assert findings == []

    def test_database_url_in_source(self):
        html = "const db = 'postgres://user:pass@localhost:5432/mydb'"
        findings = analyze_page_source_secrets(html, "https://example.com")
        assert any(f["kind"] == "secret_in_source" for f in findings)


# ---------------------------------------------------------------------------
# Form security
# ---------------------------------------------------------------------------

class TestFormSecurity:
    def test_password_over_http(self):
        forms = [{"action": "", "method": "post", "fields": [{"name": "password", "type": "password"}], "has_csrf": True}]
        findings = analyze_form_security(forms, "http://example.com")
        assert any(f["kind"] == "password_over_http" for f in findings)

    def test_password_over_https_ok(self):
        forms = [{"action": "", "method": "post", "fields": [{"name": "password", "type": "password"}], "has_csrf": True}]
        findings = analyze_form_security(forms, "https://example.com")
        assert not any(f["kind"] == "password_over_http" for f in findings)

    def test_form_submits_to_http(self):
        forms = [{"action": "http://evil.com/steal", "method": "post", "fields": [{"name": "email", "type": "email"}], "has_csrf": True}]
        findings = analyze_form_security(forms, "https://example.com")
        assert any(f["kind"] == "form_insecure_action" for f in findings)

    def test_post_form_no_csrf(self):
        forms = [{"action": "", "method": "post", "fields": [{"name": "email", "type": "email"}, {"name": "name", "type": "text"}], "has_csrf": False}]
        findings = analyze_form_security(forms, "https://example.com")
        assert any(f["kind"] == "form_no_csrf" for f in findings)

    def test_post_form_with_csrf_ok(self):
        forms = [{"action": "", "method": "post", "fields": [{"name": "email", "type": "email"}, {"name": "name", "type": "text"}], "has_csrf": True}]
        findings = analyze_form_security(forms, "https://example.com")
        assert not any(f["kind"] == "form_no_csrf" for f in findings)


# ---------------------------------------------------------------------------
# Security score
# ---------------------------------------------------------------------------

class TestSecurityScore:
    def test_perfect_score(self):
        assert security_score([]) == 100

    def test_critical_finding(self):
        findings = [{"severity": "critical"}]
        assert security_score(findings) == 75

    def test_many_findings(self):
        findings = [{"severity": "critical"}] * 4
        assert security_score(findings) == 0

    def test_mixed_severity(self):
        findings = [
            {"severity": "high"},
            {"severity": "medium"},
            {"severity": "low"},
        ]
        score = security_score(findings)
        assert score == 100 - 15 - 8 - 3  # 74

    def test_floor_at_zero(self):
        findings = [{"severity": "critical"}] * 10
        assert security_score(findings) == 0


def test_form_without_a_token_matters_less_when_every_cookie_stays_on_the_site():
    from siteveriq.security_checks import analyze_form_security
    form = [{"action": "/pay", "method": "post", "fields": [{"name": "a", "type": "text"}, {"name": "b", "type": "text"}]}]
    level = lambda cookies: next(f["severity"] for f in analyze_form_security(form, "https://x/", cookies) if f["kind"] == "form_no_csrf")  # noqa: E731
    assert level(None) == level([]) == level([{"name": "s", "sameSite": "None"}, {"name": "t", "sameSite": "Lax"}]) == "medium"
    assert level([{"name": "s", "sameSite": "Lax"}]) == "info"
