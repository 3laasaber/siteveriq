"""Tests for Phase 2 security analysis: CSP depth, CORS, SRI, error disclosure, open redirect."""
from siteveriq.security_checks import (
    analyze_csp_directives,
    analyze_cors,
    analyze_cookie_scope,
    analyze_sri,
    analyze_error_disclosure,
    analyze_open_redirect_risk,
)


# --- CSP directive analysis ---

def test_csp_no_default_src():
    findings = analyze_csp_directives("script-src 'self'", "https://example.com")
    kinds = {f["kind"] for f in findings}
    assert "csp_no_default_src" in kinds


def test_csp_wildcard_script_src():
    findings = analyze_csp_directives("default-src 'self'; script-src *", "https://example.com")
    kinds = {f["kind"] for f in findings}
    assert "csp_permissive_script_src" in kinds


def test_csp_no_object_src():
    findings = analyze_csp_directives("default-src 'self'", "https://example.com")
    kinds = {f["kind"] for f in findings}
    assert "csp_no_object_src" in kinds


def test_csp_no_base_uri():
    findings = analyze_csp_directives("default-src 'self'", "https://example.com")
    kinds = {f["kind"] for f in findings}
    assert "csp_no_base_uri" in kinds


def test_csp_no_frame_ancestors():
    findings = analyze_csp_directives("default-src 'self'", "https://example.com")
    kinds = {f["kind"] for f in findings}
    assert "csp_no_frame_ancestors" in kinds


def test_csp_good_policy_minimal_findings():
    good_csp = "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
    findings = analyze_csp_directives(good_csp, "https://example.com")
    assert len(findings) == 0


def test_csp_empty_returns_nothing():
    assert analyze_csp_directives("", "https://example.com") == []


# --- CORS analysis ---

def test_cors_wildcard_with_credentials():
    headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Credentials": "true"}
    findings = analyze_cors(headers, "https://example.com")
    assert any(f["kind"] == "cors_wildcard_credentials" for f in findings)


def test_cors_null_with_credentials():
    headers = {"Access-Control-Allow-Origin": "null", "Access-Control-Allow-Credentials": "true"}
    findings = analyze_cors(headers, "https://example.com")
    assert any(f["kind"] == "cors_null_origin" for f in findings)


def test_cors_third_party_credentials():
    headers = {"Access-Control-Allow-Origin": "https://evil.com", "Access-Control-Allow-Credentials": "true"}
    findings = analyze_cors(headers, "https://example.com")
    assert any(f["kind"] == "cors_third_party_credentials" for f in findings)


def test_cors_same_origin_no_finding():
    headers = {"Access-Control-Allow-Origin": "https://example.com", "Access-Control-Allow-Credentials": "true"}
    findings = analyze_cors(headers, "https://example.com")
    assert not any(f["kind"] == "cors_third_party_credentials" for f in findings)


def test_cors_no_header_no_findings():
    findings = analyze_cors({}, "https://example.com")
    assert findings == []


# --- Cookie scope ---

def test_cookie_broad_domain():
    cookies = [{"name": "session_id", "domain": ".example.com", "path": "/"}]
    findings = analyze_cookie_scope(cookies, "https://app.example.com")
    assert any(f["kind"] == "cookie_broad_domain" for f in findings)


def test_cookie_exact_domain_no_finding():
    cookies = [{"name": "session_id", "domain": ".example.com", "path": "/"}]
    findings = analyze_cookie_scope(cookies, "https://example.com")
    assert not any(f["kind"] == "cookie_broad_domain" for f in findings)


# --- SRI ---

def test_missing_sri_third_party_script():
    resources = [{"url": "https://cdn.example.com/lib.js", "type": "script", "integrity": False}]
    findings = analyze_sri(resources, "https://mysite.com/page")
    assert any(f["kind"] == "missing_sri" for f in findings)


def test_sri_same_origin_no_finding():
    resources = [{"url": "https://mysite.com/app.js", "type": "script", "integrity": False}]
    findings = analyze_sri(resources, "https://mysite.com/page")
    assert findings == []


def test_sri_with_integrity_no_finding():
    resources = [{"url": "https://cdn.example.com/lib.js", "type": "script", "integrity": True}]
    findings = analyze_sri(resources, "https://mysite.com/page")
    assert findings == []


# --- Error disclosure ---

def test_sql_error_disclosure():
    html = '<p>Error: You have an error in your SQL syntax near "admin"</p>'
    findings = analyze_error_disclosure(html, "https://example.com")
    assert any(f["kind"] == "sql_error_disclosure" for f in findings)


def test_stack_trace_disclosure():
    html = '<pre>Traceback (most recent call last):\n  File "/app/views.py", line 42</pre>'
    findings = analyze_error_disclosure(html, "https://example.com")
    assert any(f["kind"] == "stack_trace_disclosure" for f in findings)


def test_no_error_disclosure():
    html = "<html><body>Welcome to our site</body></html>"
    findings = analyze_error_disclosure(html, "https://example.com")
    assert findings == []


# --- Open redirect ---

def test_open_redirect_detected():
    findings = analyze_open_redirect_risk(
        "https://example.com/login?redirect=https://evil.com/phish", []
    )
    assert any(f["kind"] == "open_redirect_risk" for f in findings)


def test_no_redirect_param():
    findings = analyze_open_redirect_risk("https://example.com/page?q=hello", [])
    assert findings == []


def test_internal_redirect_no_finding():
    findings = analyze_open_redirect_risk(
        "https://example.com/login?next=/dashboard", []
    )
    assert findings == []


# --- New correlation rules ---

def test_new_correlation_csp_bypass():
    from siteveriq.intelligence import correlate_findings

    def _f(kind, sev="medium"):
        return {"kind": kind, "severity": sev, "fingerprint": f"fp-{kind}", "title": kind, "detail": "", "evidence": {}}

    findings = [_f("csp_unsafe_inline", "medium"), _f("csp_no_default_src", "medium")]
    corrs = correlate_findings(findings)
    assert any(c["id"] == "chain-csp-bypass" for c in corrs)


def test_new_correlation_sql_disclosure():
    from siteveriq.intelligence import correlate_findings

    def _f(kind, sev="medium"):
        return {"kind": kind, "severity": sev, "fingerprint": f"fp-{kind}", "title": kind, "detail": "", "evidence": {}}

    findings = [_f("sql_error_disclosure", "high"), _f("sensitive_path_exposed", "high")]
    corrs = correlate_findings(findings)
    assert any(c["id"] == "chain-sql-disclosure" for c in corrs)
