"""Tests for Phase 3 remediation snippets."""
from siteveriq.remediation import get_snippets, SNIPPETS


def test_hsts_snippets_exist():
    snippets = get_snippets("rec-hsts")
    assert len(snippets) >= 3
    techs = {s["technology"] for s in snippets}
    assert "nginx" in techs
    assert "express" in techs


def test_csp_snippets_exist():
    snippets = get_snippets("rec-csp")
    assert len(snippets) >= 3
    techs = {s["technology"] for s in snippets}
    assert "nginx" in techs
    assert "django" in techs


def test_cookie_secure_snippets():
    snippets = get_snippets("rec-cookie-secure")
    assert len(snippets) >= 2


def test_cors_fix_snippets():
    snippets = get_snippets("rec-cors-fix")
    assert len(snippets) >= 1


def test_error_pages_snippets():
    snippets = get_snippets("rec-error-pages")
    assert len(snippets) >= 2


def test_unknown_rec_returns_empty():
    assert get_snippets("rec-nonexistent") == []


def test_all_snippets_have_required_fields():
    for rec_id, techs in SNIPPETS.items():
        for tech, info in techs.items():
            assert "lang" in info, f"{rec_id}/{tech} missing lang"
            assert "code" in info, f"{rec_id}/{tech} missing code"
            assert len(info["code"]) > 5, f"{rec_id}/{tech} code too short"


def test_defense_api_includes_snippets():
    from siteveriq.defense import generate_recommendations
    from siteveriq.remediation import get_snippets
    findings = [
        {"kind": "missing_hsts", "severity": "high", "fingerprint": "fp1", "title": "Missing HSTS", "detail": "", "evidence": {}},
    ]
    recs = generate_recommendations(findings)
    for rec in recs:
        rec["snippets"] = get_snippets(rec["id"])
    hsts_rec = next((r for r in recs if r["id"] == "rec-hsts"), None)
    assert hsts_rec is not None
    assert len(hsts_rec["snippets"]) >= 3
