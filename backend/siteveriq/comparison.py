"""Historical comparison — diff two scans of the same target."""

from __future__ import annotations

from typing import Any

from .messages import engine_of


def _finding_key(f: dict) -> str:
    """Stable key for matching findings across runs."""
    return f.get("fingerprint") or f"{f.get('kind') or ''}|{f.get('url') or ''}"


def compare_runs(
    old_findings: list[dict],
    new_findings: list[dict],
    change: dict | None = None,
) -> dict:
    """Compare findings between two scans. `change` comes from areas.compare: with it, a problem is resolved only when the newer scan
    ran the same check on the same page again, and scores are shown only when both scans did the same work.

    Returns:
        {
            "new": [...],        # findings in new but not old
            "resolved": [...],   # findings in old but not new
            "not_checked": [...],  # also gone, but nobody looked again
            "persisted": [...],  # findings in both
            "regressed": [...],  # findings that got worse (severity increased)
            "improved": [...],   # findings that got better (severity decreased)
            "summary": {...},    # summary statistics
            "score_change": {...},  # by area and "overall"; empty when the two scans cannot be compared
        }
    """
    old_by_key = {_finding_key(f): f for f in old_findings}
    new_by_key = {_finding_key(f): f for f in new_findings}

    old_keys = set(old_by_key)
    new_keys = set(new_by_key)

    sev_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}

    new_findings_list = [f for k, f in new_by_key.items() if k not in old_keys]  # keeps the severity order
    resolved = [f for k, f in old_by_key.items() if k not in new_keys]
    unseen = {_finding_key(f) for f in change["not_checked"]} if change else set()
    not_checked = [f for f in resolved if _finding_key(f) in unseen]
    resolved = [f for f in resolved if _finding_key(f) not in unseen]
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

    summary = {
        "old_total": len(old_findings),
        "new_total": len(new_findings),
        "new_issues": len(new_findings_list),
        "resolved_issues": len(resolved),
        "not_checked_issues": len(not_checked),
        "persisted_issues": len(persisted),
        "regressed_issues": len(regressed),
        "improved_issues": len(improved),
        "delta": len(new_findings) - len(old_findings),
    }

    pairs = {s["id"]: (s["old"], s["new"]) for s in change["scores"]} if change else {}
    if change and change["overall"]:
        pairs["overall"] = change["overall"]
    score_change = {k: {"old": a, "new": b, "delta": b - a} for k, (a, b) in pairs.items() if a is not None and b is not None}

    return {
        "new": new_findings_list,
        "resolved": resolved,
        "not_checked": not_checked,
        "persisted": persisted,
        "regressed": regressed,
        "improved": improved,
        "summary": summary,
        "score_change": score_change,
    }


def finding_engine(f: dict) -> str:
    return (f.get("evidence") or {}).get("engine") or engine_of(f.get("kind") or "")


def generate_comparison_text(comparison: dict, lang: str = "en") -> dict:
    """Generate a bilingual comparison summary."""
    s = comparison["summary"]
    sc = comparison["score_change"].get("overall")
    is_ar = lang == "ar"

    if is_ar:
        direction = None if not sc else "تحسن" if sc["delta"] > 0 else "تراجع" if sc["delta"] < 0 else "ثابت"
        headline = f"الدرجة العامة من {sc['old']} إلى {sc['new']} ({direction})" if sc else "لا تُقارن درجتا الفحصين، لأنهما لم يفحصا الأشياء نفسها"
        details = (
            f"مشاكل جديدة: {s['new_issues']} · "
            f"تم حلها: {s['resolved_issues']} · "
            f"مستمرة: {s['persisted_issues']} · "
            f"تراجعت: {s['regressed_issues']} · "
            f"تحسنت: {s['improved_issues']}"
        )
    else:
        direction = None if not sc else "improved" if sc["delta"] > 0 else "regressed" if sc["delta"] < 0 else "unchanged"
        headline = f"Overall score {direction}: {sc['old']} → {sc['new']}" if sc else "The scores of the two scans are not compared: they did not look at the same things"
        details = (
            f"New issues: {s['new_issues']} · "
            f"Resolved: {s['resolved_issues']} · "
            f"Persisted: {s['persisted_issues']} · "
            f"Regressed: {s['regressed_issues']} · "
            f"Improved: {s['improved_issues']}"
        )

    return {"headline": headline, "details": details, "trend": direction}
