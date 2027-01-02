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
        change = {"not_checked": [], "scores": [{"id": "security", "old": 50, "new": 90}], "overall": [70, 80]}
        sc = compare_runs([_f("a", severity="high")], [], change)["score_change"]
        assert sc == {"security": {"old": 50, "new": 90, "delta": 40}, "overall": {"old": 70, "new": 80, "delta": 10}}
        assert compare_runs([], [], {"not_checked": [], "scores": [], "overall": None})["score_change"] == {}
        assert compare_runs([], [], {"not_checked": [], "scores": [], "overall": [None, 80]})["score_change"] == {}

    def test_what_nobody_looked_at_again_is_not_resolved(self):
        old = [_f("a"), _f("b")]
        result = compare_runs(old, [], {"not_checked": [old[1]], "scores": [], "overall": None})
        assert [f["kind"] for f in result["resolved"]] == ["a"] and [f["kind"] for f in result["not_checked"]] == ["b"]
        assert (result["summary"]["resolved_issues"], result["summary"]["not_checked_issues"]) == (1, 1)

    def test_empty_runs(self):
        result = compare_runs([], [])
        assert result["summary"]["old_total"] == 0
        assert result["summary"]["new_total"] == 0
        assert len(result["new"]) == 0

    def test_fingerprint_fallback(self):
        f_no_fp = {"kind": "xss", "url": "https://example.com", "severity": "medium", "evidence": {"engine": "security"}}
        result = compare_runs([f_no_fp], [f_no_fp])
        assert len(result["persisted"]) == 1


def scores(old, new):
    return {"not_checked": [], "scores": [], "overall": [old, new]}


class TestGenerateComparisonText:
    def test_words_follow_the_score(self):
        for old, new, lang, word in ((70, 80, "en", "improved"), (80, 70, "en", "regressed"), (70, 70, "en", "unchanged"), (70, 70, "ar", "ثابت")):
            text = generate_comparison_text(compare_runs([_f("a")], [_f("a")], scores(old, new)), lang)
            assert word in text["headline"] and str(old) in text["headline"] and text["trend"] == word

    def test_scans_that_did_other_work_are_not_compared(self):
        for lang, word in (("en", "not compared"), ("ar", "لا تُقارن")):
            text = generate_comparison_text(compare_runs([_f("a")], []), lang)
            assert word in text["headline"] and text["trend"] is None
