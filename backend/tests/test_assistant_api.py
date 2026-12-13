"""Tests for the assistant chatbot API and enhanced assistant module."""

from siteveriq.assistant import answer_question, answer_general, answer_with_history


class TestAnswerQuestion:
    def test_explain_finding(self):
        ctx = {
            "finding": {
                "text": {
                    "en": {
                        "title": "Missing HSTS",
                        "detail": "No Strict-Transport-Security header",
                        "why": "Attackers can intercept traffic",
                        "fix": "Add HSTS header",
                    }
                }
            }
        }
        r = answer_question("explain", ctx, "en")
        assert r["confidence"] == 0.95
        assert "Missing HSTS" in r["answer"]

    def test_summary(self):
        findings = [
            {"severity": "high"},
            {"severity": "medium"},
            {"severity": "low"},
        ]
        r = answer_question("give me a summary", {"findings": findings}, "en")
        assert "3 issues" in r["answer"]
        assert r["source"] == "template"

    def test_priority(self):
        findings = [
            {"severity": "low", "kind": "low1", "text": {"en": {"title": "Low thing"}}},
            {"severity": "high", "kind": "high1", "text": {"en": {"title": "High thing"}}},
        ]
        r = answer_question("what should I fix first?", {"findings": findings}, "en")
        assert "[HIGH]" in r["answer"]

    def test_security_rating(self):
        findings = [{"severity": "high"}, {"severity": "high"}, {"severity": "high"}]
        r = answer_question("how secure is my site?", {"findings": findings}, "en")
        assert "critical/high" in r["answer"] or "high-severity" in r["answer"]

    def test_knowledge_hsts(self):
        r = answer_question("what is HSTS?", {}, "en")
        assert "HSTS" in r["answer"]
        assert r["confidence"] >= 0.9

    def test_knowledge_xss(self):
        r = answer_question("explain xss", {}, "en")
        assert "XSS" in r["answer"]

    def test_knowledge_cors(self):
        r = answer_question("what is cors?", {}, "en")
        assert "CORS" in r["answer"]

    def test_knowledge_ssl(self):
        r = answer_question("what is ssl?", {}, "en")
        assert "SSL" in r["answer"] or "TLS" in r["answer"]

    def test_knowledge_cookies(self):
        r = answer_question("cookie security", {}, "en")
        assert "cookie" in r["answer"].lower() or "Cookie" in r["answer"]

    def test_alias_match(self):
        r = answer_question("what is cross site scripting?", {}, "en")
        assert "XSS" in r["answer"]

    def test_arabic(self):
        r = answer_question("ما هو HSTS?", {}, "ar")
        assert "HSTS" in r["answer"]
        assert r["confidence"] >= 0.9

    def test_fallback(self):
        r = answer_question("random unknown question xyz", {}, "en")
        assert r["confidence"] == 0.3

    def test_no_findings_priority(self):
        r = answer_question("what should I fix first?", {"findings": []}, "en")
        assert "good" in r["answer"].lower() or "No issues" in r["answer"]


class TestAnswerGeneral:
    def test_general_question(self):
        r = answer_general("what is CSP?", "en")
        assert "CSP" in r["answer"]

    def test_general_fallback(self):
        r = answer_general("unknown question", "en")
        assert r["confidence"] <= 0.3


class TestAnswerWithHistory:
    def test_elaboration(self):
        history = [{"question": "what is HSTS?", "answer": "HSTS is..."}]
        r = answer_with_history("tell me more", history, {}, "en")
        assert "HSTS" in r["answer"]

    def test_no_history(self):
        r = answer_with_history("what is ssl?", [], {}, "en")
        assert "SSL" in r["answer"] or "TLS" in r["answer"]
