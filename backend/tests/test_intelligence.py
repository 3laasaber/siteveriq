"""Tests for Engine 01 – AI Security Intelligence."""
from siteveriq.intelligence import correlate_findings, prioritize_findings, generate_executive_summary


def _finding(kind: str, severity: str = "medium", engine: str = "security") -> dict:
    return {
        "kind": kind,
        "severity": severity,
        "fingerprint": f"fp-{kind}",
        "title": kind,
        "detail": "",
        "evidence": {"engine": engine},
    }


def test_correlates_cookie_session_hijacking():
    findings = [
        _finding("cookie_no_secure", "medium"),
        _finding("cookie_no_httponly", "medium"),
        _finding("missing_hsts", "high"),
    ]
    corrs = correlate_findings(findings)
    assert any(c["id"] == "chain-cookie-theft" for c in corrs)
    chain = next(c for c in corrs if c["id"] == "chain-cookie-theft")
    assert chain["boosted"] is True
    assert chain["severity"] == "critical"


def test_correlates_xss_no_csp():
    findings = [
        _finding("missing_csp", "high"),
        _finding("form_no_csrf", "medium"),
    ]
    corrs = correlate_findings(findings)
    assert any(c["id"] == "chain-xss-no-csp" for c in corrs)


def test_no_correlation_when_requirements_missing():
    findings = [_finding("cookie_no_secure")]
    corrs = correlate_findings(findings)
    assert not any(c["id"] == "chain-cookie-theft" for c in corrs)


def test_prioritize_security_over_performance():
    findings = [
        _finding("lcp_slow", "high", engine="performance"),
        _finding("missing_hsts", "high", engine="security"),
    ]
    ranked = prioritize_findings(findings)
    assert ranked[0]["kind"] == "missing_hsts"


def test_prioritize_severity():
    findings = [
        _finding("missing_referrer_policy", "low", engine="security"),
        _finding("missing_hsts", "high", engine="security"),
    ]
    ranked = prioritize_findings(findings)
    assert ranked[0]["kind"] == "missing_hsts"


def test_executive_summary():
    findings = [
        _finding("missing_hsts", "high"),
        _finding("missing_csp", "high"),
        _finding("lcp_slow", "medium", "performance"),
    ]
    corrs = correlate_findings(findings)
    summary = generate_executive_summary(findings, corrs)
    assert summary["stats"]["total"] == 3
    assert summary["stats"]["by_severity"]["high"] == 2
    assert summary["stats"]["by_engine"]["security"] == 2
    assert summary["stats"]["by_engine"]["performance"] == 1
    assert "en" in summary["text"]
    assert "ar" in summary["text"]
    assert "3 issues" in summary["text"]["en"]
    assert "3 مشكلة" in summary["text"]["ar"]


def test_empty_findings_summary():
    summary = generate_executive_summary([], [])
    assert summary["stats"]["total"] == 0
    assert "0 issues" in summary["text"]["en"]
