"""Tests for enhanced monitoring: header drift and performance regression."""

from siteveriq.monitoring import evaluate, Issue


def _http(ok=True, status=200, response_ms=200, headers=None, tls=None, url="https://example.com"):
    return {
        "url": url,
        "ok": ok,
        "status": status,
        "response_ms": response_ms,
        "headers": headers or {},
        "error": None,
        "tls": tls or {"not_after": 9999999999},
    }


class TestHeaderDrift:
    def test_no_drift_without_baseline(self):
        http = _http(headers={"strict-transport-security": "max-age=31536000"})
        issues = evaluate(http, None, None)
        keys = {i.key for i in issues}
        assert "header_drift" not in keys

    def test_no_drift_same_headers(self):
        baseline = {"security_headers": {"strict-transport-security": "max-age=31536000"}}
        http = _http(headers={"strict-transport-security": "max-age=31536000"})
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "header_drift" not in keys

    def test_drift_header_removed(self):
        baseline = {"security_headers": {"strict-transport-security": "max-age=31536000"}}
        http = _http(headers={})
        issues = evaluate(http, None, baseline)
        drift = [i for i in issues if i.key == "header_drift"]
        assert len(drift) == 1
        assert drift[0].params["changed"]["strict-transport-security"]["now"] is None

    def test_drift_header_changed(self):
        baseline = {"security_headers": {"content-security-policy": "default-src 'self'"}}
        http = _http(headers={"content-security-policy": "default-src *"})
        issues = evaluate(http, None, baseline)
        drift = [i for i in issues if i.key == "header_drift"]
        assert len(drift) == 1
        assert drift[0].params["changed"]["content-security-policy"]["was"] == "default-src 'self'"

    def test_no_drift_header_added(self):
        baseline = {"security_headers": {}}
        http = _http(headers={"strict-transport-security": "max-age=31536000"})
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "header_drift" not in keys

    def test_no_drift_when_site_down(self):
        baseline = {"security_headers": {"strict-transport-security": "max-age=31536000"}}
        http = _http(ok=False, status=500, headers={})
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "header_drift" not in keys


class TestPerfRegression:
    def test_no_regression_without_baseline(self):
        http = _http(response_ms=5000)
        issues = evaluate(http, None, None)
        keys = {i.key for i in issues}
        assert "perf_regression" not in keys

    def test_no_regression_fast_response(self):
        baseline = {"avg_response_ms": 200}
        http = _http(response_ms=300)
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "perf_regression" not in keys

    def test_regression_detected(self):
        baseline = {"avg_response_ms": 200}
        http = _http(response_ms=2000)
        issues = evaluate(http, None, baseline)
        perf = [i for i in issues if i.key == "perf_regression"]
        assert len(perf) == 1
        assert perf[0].params["ratio"] > 2

    def test_no_regression_when_avg_is_none(self):
        baseline = {}
        http = _http(response_ms=5000)
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "perf_regression" not in keys

    def test_no_regression_site_down(self):
        baseline = {"avg_response_ms": 200}
        http = _http(ok=False, status=None, response_ms=None)
        http["error"] = "connect"
        issues = evaluate(http, None, baseline)
        keys = {i.key for i in issues}
        assert "perf_regression" not in keys
