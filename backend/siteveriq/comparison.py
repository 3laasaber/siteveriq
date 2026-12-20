"""Historical comparison — diff two scans of the same target."""

from __future__ import annotations

from typing import Any

from .messages import engine_of
from .score import score


def _finding_key(f: dict) -> str:
    """Stable key for matching findings across runs."""
    return f.get("fingerprint") or f"{f.get('kind') or ''}|{f.get('url') or ''}"


def compare_runs(
    old_findings: list[dict],
    new_findings: list[dict],
    old_run: dict | None = None,
    new_run: dict | None = None,
) -> dict:
    """Compare findings between two scans.

    Returns:
        {
            "new": [...],        # findings in new but not old
            "resolved": [...],   # findings in old but not new
            "persisted": [...],  # findings in both
            "regressed": [...],  # findings that got worse (severity increased)
            "improved": [...],   # findings that got better (severity decreased)
            "summary": {...},    # summary statistics
            "score_change": {...},  # score deltas
        }
    """
    old_by_key = {_finding_key(f): f for f in old_findings}
    new_by_key = {_finding_key(f): f for f in new_findings}

    old_keys = set(old_by_key)
    new_keys = set(new_by_key)

    sev_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}

    new_findings_list = [f for k, f in new_by_key.items() if k not in old_keys]  # keeps the severity order
    resolved = [f for k, f in old_by_key.items() if k not in new_keys]
    common_keys = [k for k in new_by_key if k in old_keys]

    persisted = []
    regressed = []
    improved = []

    for k in common_keys:
        old_f = old_by_key[k]
        new_f = new_by_key[k]
        old_sev = sev_rank.get(old_f.get("severity", "info"), 0)
        new_sev = sev_rank.get(new_f.get("severity", "info"), 0)
        if new_sev > old_sev:
            regressed.append({"old": old_f, "new": new_f})
        elif new_sev < old_sev:
            improved.append({"old": old_f, "new": new_f})
        else:
            persisted.append(new_f)

    old_score = engine_scores(old_findings)
    new_score = engine_scores(new_findings)

    summary = {
        "old_total": len(old_findings),
        "new_total": len(new_findings),
        "new_issues": len(new_findings_list),
        "resolved_issues": len(resolved),
        "persisted_issues": len(persisted),
        "regressed_issues": len(regressed),
        "improved_issues": len(improved),
        "delta": len(new_findings) - len(old_findings),
    }

    score_change = {
        k: {"old": old_score[k], "new": new_score[k], "delta": new_score[k] - old_score[k]} for k in new_score
    }

    return {
        "new": new_findings_list,
        "resolved": resolved,
        "persisted": persisted,
        "regressed": regressed,
        "improved": improved,
        "summary": summary,
        "score_change": score_change,
    }


def engine_scores(findings: list[dict]) -> dict:
    """Overall and per-engine scores, with the same points as the run score (score.py)."""
    def of(engine: str | None) -> int:
        return score(f.get("severity") or "info" for f in findings
                     if engine is None or finding_engine(f) == engine)

    return {"overall": of(None), "functional": of("functional"), "security": of("security"),
            "performance": of("performance")}


def finding_engine(f: dict) -> str:
    return (f.get("evidence") or {}).get("engine") or engine_of(f.get("kind") or "")


def generate_comparison_text(comparison: dict, lang: str = "en") -> dict:
    """Generate a bilingual comparison summary."""
    s = comparison["summary"]
    sc = comparison["score_change"]
    is_ar = lang == "ar"

    if is_ar:
        direction = "تحسن" if sc["overall"]["delta"] > 0 else "تراجع" if sc["overall"]["delta"] < 0 else "ثابت"
        headline = f"الدرجة الإجمالية {direction} من {sc['overall']['old']} إلى {sc['overall']['new']}"
        details = (
            f"مشاكل جديدة: {s['new_issues']} · "
            f"تم حلها: {s['resolved_issues']} · "
            f"مستمرة: {s['persisted_issues']} · "
            f"تراجعت: {s['regressed_issues']} · "
            f"تحسنت: {s['improved_issues']}"
        )
    else:
        direction = "improved" if sc["overall"]["delta"] > 0 else "regressed" if sc["overall"]["delta"] < 0 else "unchanged"
        headline = f"Overall score {direction}: {sc['overall']['old']} → {sc['overall']['new']}"
        details = (
            f"New issues: {s['new_issues']} · "
            f"Resolved: {s['resolved_issues']} · "
            f"Persisted: {s['persisted_issues']} · "
            f"Regressed: {s['regressed_issues']} · "
            f"Improved: {s['improved_issues']}"
        )

    return {"headline": headline, "details": details, "trend": direction}
