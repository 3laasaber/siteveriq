"""Historical comparison — diff two scans of the same target."""

from __future__ import annotations

from typing import Any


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

    new_findings_list = [new_by_key[k] for k in new_keys - old_keys]
    resolved = [old_by_key[k] for k in old_keys - new_keys]
    common_keys = old_keys & new_keys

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

    old_score = _compute_score(old_findings)
    new_score = _compute_score(new_findings)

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
        "overall": {"old": old_score["overall"], "new": new_score["overall"], "delta": new_score["overall"] - old_score["overall"]},
        "security": {"old": old_score["security"], "new": new_score["security"], "delta": new_score["security"] - old_score["security"]},
        "performance": {"old": old_score["performance"], "new": new_score["performance"], "delta": new_score["performance"] - old_score["performance"]},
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


SEVERITY_WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3}


def _compute_score(findings: list[dict]) -> dict:
    all_penalty = 0
    sec_penalty = 0
    perf_penalty = 0
    for f in findings:
        w = SEVERITY_WEIGHTS.get(f.get("severity", "low"), 3)
        all_penalty += w
        engine = (f.get("evidence") or {}).get("engine", "functional")
        if engine == "security":
            sec_penalty += w
        elif engine == "performance":
            perf_penalty += w
    return {
        "overall": max(0, 100 - all_penalty),
        "security": max(0, 100 - sec_penalty),
        "performance": max(0, 100 - perf_penalty),
    }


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
