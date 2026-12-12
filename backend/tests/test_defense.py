"""Tests for Engine 06 – Auto Defense recommendations."""
from siteveriq.defense import generate_recommendations


def _finding(kind: str, severity: str = "medium") -> dict:
    return {"kind": kind, "severity": severity, "fingerprint": f"fp-{kind}", "evidence": {"engine": "security"}}


def test_generates_recommendations_from_findings():
    findings = [
        _finding("missing-hsts", "high"),
        _finding("missing-csp", "high"),
        _finding("cookie-no-secure", "medium"),
    ]
    recs = generate_recommendations(findings)
    assert len(recs) == 3
    assert recs[0]["id"] == "rec-hsts"
    assert recs[0]["text"]["en"]["title"] == "Enable HSTS (HTTP Strict Transport Security)"
    assert recs[0]["text"]["ar"]["title"] == "تفعيل HSTS (أمان النقل الصارم)"


def test_deduplicates_same_kind():
    findings = [_finding("missing-hsts"), _finding("missing-hsts")]
    recs = generate_recommendations(findings)
    assert len(recs) == 1


def test_sorts_by_priority_then_effort():
    findings = [
        _finding("dom-too-deep", "low"),        # low priority, significant effort
        _finding("missing-hsts", "high"),        # high priority, quick effort
        _finding("lcp-slow", "medium"),          # medium priority, moderate effort
    ]
    recs = generate_recommendations(findings)
    assert recs[0]["id"] == "rec-hsts"           # high priority, quick
    assert recs[1]["id"] == "rec-lcp"            # medium priority, moderate
    assert recs[2]["id"] == "rec-dom"            # low priority, significant


def test_empty_findings():
    assert generate_recommendations([]) == []


def test_unknown_kinds_ignored():
    findings = [_finding("unknown-check-kind")]
    recs = generate_recommendations(findings)
    assert len(recs) == 0


def test_performance_findings_included():
    findings = [
        _finding("lcp-slow", "high"),
        _finding("cls-high", "medium"),
        _finding("image-unoptimized", "low"),
    ]
    recs = generate_recommendations(findings)
    ids = {r["id"] for r in recs}
    assert "rec-lcp" in ids
    assert "rec-cls" in ids
    assert "rec-images" in ids


def test_all_recommendation_fields_present():
    findings = [_finding("missing-csp", "high")]
    recs = generate_recommendations(findings)
    rec = recs[0]
    assert "id" in rec
    assert "priority" in rec
    assert "severity" in rec
    assert "effort" in rec
    assert "impact" in rec
    assert "text" in rec
    assert "en" in rec["text"]
    assert "ar" in rec["text"]
    assert "title" in rec["text"]["en"]
    assert "detail" in rec["text"]["en"]
    assert "finding_kind" in rec
