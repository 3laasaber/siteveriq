"""Phase 5 — Accuracy tests against synthetic vulnerable fixtures.

Each test feeds a known-vulnerable HTML/headers fixture into security_checks
and verifies expected findings are detected without false positives.
"""
import pytest
from siteveriq.security_checks import (
    analyze_security_headers,
    analyze_form_security,
    analyze_csp_directives,
    analyze_cors,
    analyze_cookie_scope,
    analyze_sri,
    analyze_error_disclosure,
    analyze_open_redirect_risk,
)


# ── Header checks ──────────────────────────────────────────────

class TestHeaderAccuracy:
    def test_all_headers_present_no_findings(self):
        headers = {
            "strict-transport-security": "max-age=31536000; includeSubDomains",
            "content-security-policy": "default-src 'self'",
            "x-content-type-options": "nosniff",
            "x-frame-options": "DENY",
            "referrer-policy": "strict-origin-when-cross-origin",
            "permissions-policy": "camera=(), microphone=()",
        }
        findings = analyze_security_headers(headers, "https://example.com")
        missing = [f for f in findings if f["kind"].startswith("missing_")]
        assert len(missing) == 0, f"False positives: {[f['kind'] for f in missing]}"

    def test_no_headers_detects_all_missing(self):
        findings = analyze_security_headers({}, "https://example.com")
        kinds = {f["kind"] for f in findings}
        expected = {"missing_hsts", "missing_csp", "missing_xcto", "missing_xfo",
                    "missing_referrer_policy", "missing_permissions_policy"}
        assert expected.issubset(kinds), f"Missed: {expected - kinds}"

    def test_weak_hsts_detected(self):
        headers = {"strict-transport-security": "max-age=3600"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "weak_hsts" in kinds

    def test_csp_unsafe_inline_detected(self):
        headers = {"content-security-policy": "script-src 'self' 'unsafe-inline'"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_unsafe_inline" in kinds

    def test_csp_unsafe_eval_detected(self):
        headers = {"content-security-policy": "script-src 'unsafe-eval'"}
        findings = analyze_security_headers(headers, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_unsafe_eval" in kinds


# ── CSP directive analysis ─────────────────────────────────────

class TestCSPAccuracy:
    def test_good_csp_no_findings(self):
        csp = "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
        findings = analyze_csp_directives(csp, "https://example.com")
        assert len(findings) == 0, f"False positives: {[f['kind'] for f in findings]}"

    def test_missing_default_src(self):
        csp = "script-src 'self'"
        findings = analyze_csp_directives(csp, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_no_default_src" in kinds

    def test_wildcard_in_default_src(self):
        csp = "default-src *"
        findings = analyze_csp_directives(csp, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "csp_permissive_default_src" in kinds


# ── CORS accuracy ──────────────────────────────────────────────

class TestCORSAccuracy:
    def test_same_origin_cors(self):
        headers = {
            "access-control-allow-origin": "https://example.com",
        }
        findings = analyze_cors(headers, "https://example.com")
        assert len(findings) == 0

    def test_wildcard_credentials(self):
        headers = {
            "access-control-allow-origin": "*",
            "access-control-allow-credentials": "true",
        }
        findings = analyze_cors(headers, "https://api.example.com")
        kinds = {f["kind"] for f in findings}
        assert "cors_wildcard_credentials" in kinds


# ── Cookie scope ───────────────────────────────────────────────

class TestCookieAccuracy:
    def test_session_cookie_all_flags(self):
        cookies = [{"name": "session_id", "secure": True, "httpOnly": True, "sameSite": "Lax", "domain": "example.com"}]
        findings = analyze_cookie_scope(cookies, "https://example.com")
        assert len(findings) == 0

    def test_broad_domain_cookie(self):
        cookies = [{"name": "sess", "domain": ".example.com"}]
        findings = analyze_cookie_scope(cookies, "https://app.example.com")
        kinds = {f["kind"] for f in findings}
        assert "cookie_broad_domain" in kinds


# ── Error disclosure ───────────────────────────────────────────

class TestErrorDisclosure:
    def test_sql_error_detected(self):
        html = '<div class="error">Warning: mysql_query(): You have an error in your SQL syntax near</div>'
        findings = analyze_error_disclosure(html, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "sql_error_disclosure" in kinds

    def test_stack_trace_detected(self):
        html = "Traceback (most recent call last):\n  File \"/app/main.py\", line 42"
        findings = analyze_error_disclosure(html, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "stack_trace_disclosure" in kinds

    def test_clean_page_no_findings(self):
        html = "<html><body><h1>Welcome to our site</h1><p>Everything works fine.</p></body></html>"
        findings = analyze_error_disclosure(html, "https://example.com")
        assert len(findings) == 0, f"False positives: {[f['kind'] for f in findings]}"


# ── Open redirect ──────────────────────────────────────────────

class TestOpenRedirect:
    def test_redirect_param_detected(self):
        findings = analyze_open_redirect_risk(
            "https://example.com/login?redirect=https://evil.com",
            [],
        )
        kinds = {f["kind"] for f in findings}
        assert "open_redirect_risk" in kinds

    def test_internal_redirect_no_finding(self):
        findings = analyze_open_redirect_risk(
            "https://example.com/login?next=/dashboard",
            [],
        )
        assert len(findings) == 0

    def test_no_redirect_param_no_finding(self):
        findings = analyze_open_redirect_risk(
            "https://example.com/login",
            [],
        )
        assert len(findings) == 0


# ── SRI ────────────────────────────────────────────────────────

class TestSRIAccuracy:
    def test_third_party_without_sri(self):
        resources = [{"type": "script", "url": "https://cdn.other.com/lib.js"}]
        findings = analyze_sri(resources, "https://example.com")
        kinds = {f["kind"] for f in findings}
        assert "missing_sri" in kinds

    def test_third_party_with_sri(self):
        resources = [{"type": "script", "url": "https://cdn.other.com/lib.js", "integrity": "sha384-abc123"}]
        findings = analyze_sri(resources, "https://example.com")
        assert len(findings) == 0

    def test_same_origin_no_finding(self):
        resources = [{"type": "script", "url": "https://example.com/app.js"}]
        findings = analyze_sri(resources, "https://example.com")
        assert len(findings) == 0
