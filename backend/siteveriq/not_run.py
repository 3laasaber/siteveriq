"""Checks that were skipped or failed. They are run events with a `check` and a `reason`, and every report lists them:
a check that did not run must never look like one that passed."""

from __future__ import annotations

import html
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .orchestrator import RunContext

CHECKS = {
    "tls": ("TLS certificate check", "فحص شهادة TLS"),
    "paths": ("Search for exposed files and admin pages", "البحث عن ملفات مكشوفة وصفحات إدارة"),
    "robots": ("robots.txt check", "فحص robots.txt"),
    "sitemap": ("Sitemap check", "فحص خريطة الموقع"),
    "security_page": ("Security checks of a page", "فحوص الأمان لصفحة"),
    "quality_page": ("Accessibility and quality checks of a page", "فحوص الوصول والجودة لصفحة"),
    "axe_page": ("Accessibility rules of axe-core on a page", "قواعد axe-core للوصول في صفحة"),
    "keyboard_page": ("Keyboard check of a page", "فحص استخدام الصفحة بلوحة المفاتيح"),
    "performance_page": ("Speed checks of a page", "فحوص السرعة لصفحة"),
    "phone_page": ("Phone layout check of a page", "فحص عرض الموبايل لصفحة"),
}
REASONS = {
    "failed": ("There was no usable answer.", "لم تصل إجابة صالحة."),
    "time": ("The scan ran out of time.", "انتهى وقت الفحص."),
    "answers_everything": ("The site answers every address, even made-up ones, so a real file cannot be told apart.",
                           "يستجيب الموقع لأي عنوان حتى لو كان مختلقًا، فلا يمكن تمييز الملف الحقيقي."),
    "out_of_scope": ("The address is outside the scanned site.", "العنوان خارج الموقع المفحوص."),
    "limit": ("The scan reads a limited number of these files.", "يقرأ الفحص عددًا محدودًا من هذه الملفات."),
}
# Page audits in orchestrator.py that write a plain event when they fail (security: runs stored before this module).
PLAIN_EVENTS = {
    "Security scan did not run on this page.": "security_page",
    "Page quality checks did not run on this page.": "quality_page",
    "Performance scan did not run on this page.": "performance_page",
    "The phone layout check did not run on this page.": "phone_page",
}


def record(ctx: RunContext, check: str, reason: str, urls: list[str], error: str | None = None) -> None:
    ctx.event("warning", f"{CHECKS[check][0]} did not run. {REASONS[reason][0]}", check=check, reason=reason,
              urls=urls, error=error)


def checks_not_run(events: list[dict]) -> list[dict]:
    """One entry per check and reason, with every address it concerns."""
    out: dict[tuple[str, str], dict] = {}
    for ev in events:
        data = ev["data"]
        check = data.get("check") or PLAIN_EVENTS.get(ev["message"])
        if check not in CHECKS:
            continue
        reason = data.get("reason", "failed")
        entry = out.setdefault((check, reason), {
            "check": check, "reason": reason, "urls": [], "error": data.get("error"),
            "text": {lang: {"title": CHECKS[check][i], "detail": REASONS[reason][i]} for i, lang in enumerate(("en", "ar"))}})
        entry["urls"] += [u for u in data.get("urls") or [data.get("url")] if u and u not in entry["urls"]]
    return list(out.values())


def not_run_list(items: list[dict], lang: str) -> str:
    """The list as escaped HTML, for both report templates."""
    e = lambda v: html.escape(str(v), quote=True)  # noqa: E731
    rows = []
    for item in items:
        text = item["text"][lang]
        rows.append(f'<li><b>{e(text["title"])}</b><br>{e(text["detail"])}'
                    f'<br><small dir="ltr" style="overflow-wrap:anywhere">{e(", ".join(item["urls"]))}</small></li>')
    return f'<ul class="list">{"".join(rows)}</ul>'
