"""Tests for Engine 07 – AI Security Assistant."""
from siteveriq.assistant import answer_question


def _finding(kind="missing-hsts", severity="high"):
    return {
        "kind": kind,
        "severity": severity,
        "fingerprint": f"fp-{kind}",
        "title": "Missing HSTS",
        "detail": "No HSTS header found.",
        "text": {
            "en": {"title": "Missing HSTS", "detail": "No Strict-Transport-Security header.", "why": "Attackers can downgrade.", "fix": "Add the header."},
            "ar": {"title": "ترويسة HSTS مفقودة", "detail": "لا توجد ترويسة HSTS.", "why": "المهاجمون يمكنهم التخفيض.", "fix": "أضف الترويسة."},
        },
    }


def test_explain_finding_en():
    ctx = {"finding": _finding()}
    result = answer_question("explain this", ctx, "en")
    assert result["source"] == "template"
    assert "Missing HSTS" in result["answer"]
    assert result["confidence"] > 0.5


def test_explain_finding_ar():
    ctx = {"finding": _finding()}
    result = answer_question("اشرح", ctx, "ar")
    assert "ترويسة HSTS مفقودة" in result["answer"]


def test_summary():
    findings = [_finding("a", "high"), _finding("b", "medium"), _finding("c", "low")]
    result = answer_question("give me a summary", {"findings": findings}, "en")
    assert "3 issues" in result["answer"]
    assert result["confidence"] > 0.5


def test_summary_ar():
    findings = [_finding("a", "high")]
    result = answer_question("ملخص الفحص", {"findings": findings}, "ar")
    assert "1 مشكلة" in result["answer"]


def test_what_is_hsts():
    result = answer_question("what is missing-hsts", {}, "en")
    assert "HSTS" in result["answer"]
    assert result["confidence"] > 0.5


def test_what_is_csp():
    result = answer_question("what is missing-csp", {}, "en")
    assert "CSP" in result["answer"]


def test_fallback_en():
    result = answer_question("random question", {}, "en")
    assert result["confidence"] < 0.5
    assert "explain" in result["answer"].lower() or "summary" in result["answer"].lower()


def test_fallback_ar():
    result = answer_question("سؤال عشوائي", {}, "ar")
    assert result["confidence"] < 0.5
