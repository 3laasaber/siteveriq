"""A score people can check by hand: 100, less a fixed amount for each different problem.

It sums up what THIS run found. It is not a certificate, an industry rating or a promise that nothing else is
wrong, and runs that looked at different pages are not comparable. Notes (`info`) cost nothing.
"""

from __future__ import annotations

from collections.abc import Iterable

POINTS = {"critical": 25, "high": 15, "medium": 6, "low": 2, "info": 0}


def score(severities: Iterable[str]) -> int:
    return max(0, 100 - sum(POINTS.get(s, 0) for s in severities))


def run_score(run: dict, severities: Iterable[str]) -> int | None:
    """None unless the run finished and saw at least one page: an empty run proves nothing."""
    if run.get("status") != "completed" or not (run.get("usage") or {}).get("pages_observed"):
        return None
    return score(severities)
