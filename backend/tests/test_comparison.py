"""Tests for the historical comparison module."""

from siteveriq.comparison import compare_runs, generate_comparison_text


def _f(kind, severity="medium", url="https://example.com", engine="security"):
    return {
        "kind": kind,
        "severity": severity,
        "url": url,
        "fingerprint": f"{kind}|{url}",
        "evidence": {"engine": engine},
    }


class TestCompareRuns:
    def test_new_findings(self):
        old = [_f("xss")]
        new = [_f("xss"), _f("sqli")]
        result = compare_runs(old, new)
        assert len(result["new"]) == 1
        assert result["new"][0]["kind"] == "sqli"

    def test_resolved_findings(self):
        old = [_f("xss"), _f("sqli")]
        new = [_f("xss")]
        result = compare_runs(old, new)
        assert len(result["resolved"]) == 1
        assert result["resolved"][0]["kind"] == "sqli"

    def test_persisted_findings(self):
        old = [_f("xss")]
        new = [_f("xss")]
        result = compare_runs(old, new)
        assert len(result["persisted"]) == 1

    def test_regressed_findings(self):
        old = [_f("xss", severity="low")]
        new = [_f("xss", severity="high")]
        result = compare_runs(old, new)
        assert len(result["regressed"]) == 1
        assert result["regressed"][0]["old"]["severity"] == "low"
        assert result["regressed"][0]["new"]["severity"] == "high"

    def test_improved_findings(self):
        old = [_f("xss", severity="high")]
        new = [_f("xss", severity="low")]
        result = compare_runs(old, new)
        assert len(result["improved"]) == 1

    def test_summary_counts(self):
        old = [_f("a"), _f("b"), _f("c")]
        new = [_f("a"), _f("d")]
        result = compare_runs(old, new)
        s = result["summary"]
        assert s["old_total"] == 3
        assert s["new_total"] == 2
        assert s["new_issues"] == 1
        assert s["resolved_issues"] == 2
        assert s["delta"] == -1

    def test_score_change(self):
        old = [_f("a", severity="high")]
        new = []
        result = compare_runs(old, new)
        sc = result["score_change"]
        assert sc["overall"]["old"] < sc["overall"]["new"]
        assert sc["overall"]["delta"] > 0

    def test_empty_runs(self):
        result = compare_runs([], [])
        assert result["summary"]["old_total"] == 0
        assert result["summary"]["new_total"] == 0
        assert len(result["new"]) == 0

    def test_fingerprint_fallback(self):
        f_no_fp = {"kind": "xss", "url": "https://example.com", "severity": "medium", "evidence": {"engine": "security"}}
        result = compare_runs([f_no_fp], [f_no_fp])
        assert len(result["persisted"]) == 1


class TestGenerateComparisonText:
    def test_english_improvement(self):
        old = [_f("a", severity="high")]
        new = []
        result = compare_runs(old, new)
        text = generate_comparison_text(result, "en")
        assert "improved" in text["headline"]
        assert text["trend"] == "improved"

    def test_english_regression(self):
        old = []
        new = [_f("a", severity="high")]
        result = compare_runs(old, new)
        text = generate_comparison_text(result, "en")
        assert "regressed" in text["headline"]

    def test_arabic_output(self):
        old = [_f("a")]
        new = [_f("a")]
        result = compare_runs(old, new)
        text = generate_comparison_text(result, "ar")
        assert "ثابت" in text["headline"]

    def test_unchanged(self):
        old = [_f("a")]
        new = [_f("a")]
        result = compare_runs(old, new)
        text = generate_comparison_text(result, "en")
        assert "unchanged" in text["headline"]
