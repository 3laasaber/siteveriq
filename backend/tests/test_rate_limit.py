"""Tests for Phase 4 API rate limiter."""
from siteveriq.rate_limit import RateLimiter


def test_allows_under_limit():
    rl = RateLimiter(requests_per_minute=5, requests_per_hour=100)
    for _ in range(5):
        ok, info = rl.check("org1")
        assert ok


def test_blocks_over_minute_limit():
    rl = RateLimiter(requests_per_minute=3, requests_per_hour=100)
    for _ in range(3):
        ok, _ = rl.check("org1")
        assert ok
    ok, info = rl.check("org1")
    assert not ok
    assert info["limit"] == "per_minute"
    assert "retry_after" in info


def test_separate_orgs():
    rl = RateLimiter(requests_per_minute=2, requests_per_hour=100)
    rl.check("org1")
    rl.check("org1")
    ok, _ = rl.check("org1")
    assert not ok
    ok, _ = rl.check("org2")
    assert ok


def test_reset():
    rl = RateLimiter(requests_per_minute=1, requests_per_hour=100)
    rl.check("org1")
    ok, _ = rl.check("org1")
    assert not ok
    rl.reset("org1")
    ok, _ = rl.check("org1")
    assert ok
