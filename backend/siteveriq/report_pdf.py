"""The client report: one self-contained HTML document, also printed to PDF by pdf_render.py.

Every number comes from the stored run through areas.py. Site text is escaped, addresses and keys of people are hidden, no script is
emitted, and what was not checked is printed as clearly as what was found.
"""

from __future__ import annotations

import base64
import html
import re
from datetime import datetime, timezone
from pathlib import Path

from . import solutions
from .areas import AREAS, BY_ID, CAPS, ENOUGH_PAGES, ENOUGH_SHARE, MIN_COVERAGE, OVERALL_CAPS, RESULTS, WHY, area_of
from .not_run import not_run_list

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEVERITY_COLORS = {"critical": "#7d1128", "high": "#b3261e", "medium": "#9a5b00", "low": "#1d5a8f", "info": "#55655d"}
FONTS = Path(__file__).resolve().parents[2] / "web" / "public" / "fonts"

TEXT = {
    "en": {
        "title": "Website Assessment Report", "target": "Website", "scan_date": "Scan date", "pages": "Pages opened",
        "overall_score": "Overall Score", "no_overall": "No overall score", "areas": "The 16 areas", "area": "Area", "state": "State", "score": "Score", "checked": "Checked", "results": "Results",
        "about": "What the site is and does", "says": "It says about itself", "model_says": "An AI model read it as", "languages": "Languages seen", "can": "Functions seen", "opened": "Pages examined",
        "range": "What this report rests on", "of_known": "{pages} of {known} known pages", "links": "{answered} links answered, {silent} did not", "how_scanned": "Kind of scan", "read_only": "Only read; nothing was sent or changed", "changes": "A copy with test data; forms were sent",
        "browser": "Browser", "accounts": "Test accounts", "leader": "Tests chosen by", "fixed_rules": "fixed rules, no AI model", "connected": "Connected data", "none_connected": "none",
        "passed": "passed", "failed": "with a problem", "unknown": "not checked", "on_pages": "{pages} of {of}", "pages_word": "Pages", "check": "Check", "result": "Result", "details": "Area by area",
        "seen_on": "seen {n} times", "suggestions": "Suggestions", "suggestions_note": "Advice on wording and presentation. These are no faults and change no score.",
        "tried": "What was found, and how it ended", "tried_note": "Every page, form, control and journey that the scan found is counted once. “Tried, no fault seen” is less than a proof that there is none.", "thing": "What", "all_of": "Found",
        "tried_open": "Why the rest was not decided", "tried_old": "This scan did not count it.",
        "how": "How the score is made", "how_text": [
            "A check counts as passed only when it ran and found nothing. What did not run is shown as not checked and never counts as good.",
            "The score of an area is the share of its checks that passed, by weight, of those that ran. That share is taken of 100, or of less while a problem is open: {critical} for a critical one, {high} for high, {medium} for medium, {low} for low. The worst one counts.",
            "An area has no score when less than {coverage}% of its weight was checked.",
            "The overall score is the mean of the area scores by the weights below. An open critical problem limits it to {all_critical}, a high one to {all_high}. There is none when the scan did not finish, when an area of ordinary browsing has no score, or when fewer than {pages} pages and less than {percent}% of the known pages were examined.",
            "It sums up this scan only. It is no certificate, and scans with other checks or pages are not compared."],
        "weight": "Weight", "not_met": "Not met: {rule}", "now": "Measured: {value}", "capped": "out of {n} while its worst problem is open", "still": "Still there", "not_again": "Not looked at again", "not_again_note": "The check that found these did not run on the same page this time, so nobody knows.",
        "retest": "After the repair, press “Check if it is fixed” beside the problem, or scan again.", "limit": "Limit", "value": "Measured", "step": "Step", "visitors": "Visitors", "lost": "Left before this step",
        "period": "Period", "your_site": "Your site", "loads": "Loads", "device": "Device", "phone": "phone", "desktop": "desktop", "all": "all", "main_ms": "Main content", "jump": "Layout shift", "weight_kb": "Page size", "when": "Measured at", "plan_empty": "The checks that ran found nothing to repair.",
        "security": "Security", "performance": "Performance",
        "standing": {"confirmed": "Confirmed", "suspected": "Suspected", "unverified": "Could not be verified", "false_positive": "Not a problem",
                     "fixed": "Fixed", "regression": "Came back"}, "said": "Your team said",
        "functional": "Functionality", "summary": "Summary", "findings_title": "Findings and fixes",
        "defense_title": "Defense Recommendations", "correlations_title": "Threat Correlations",
        "total": "Findings", "no_findings": "No findings detected by the checks that ran.",
        "why": "Why it matters", "fix": "How to fix it", "code": "Example code", "page": "Page",
        "found": "Seen", "objective": "While testing", "expected": "Expected", "actual": "What happened", "times": "How it was done",
        "first": "Fix these first", "compare": "Before and after", "before": "Previous scan", "after": "This scan",
        "fixed": "Fixed", "new": "New", "same": "Still there", "fixed_list": "Fixed since the previous scan",
        "effort": "Effort", "impact": "Impact", "evidence": "Evidence from the scan", "scope": "Scope and limits",
        "not_run": "Checks that did not run",
        "not_run_note": "These are not passed checks: the scan does not know their result.",
        "sev": {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "info": "Note"},
        "levels": {"quick": "quick", "moderate": "moderate", "significant": "significant", "high": "high",
                   "medium": "medium", "low": "low"},
        "limits": [
            "Checks are automated and non-destructive. They cover the pages opened in this scan and cannot find every vulnerability.",
            "Speed values are one load from the scanning machine. Visitors' times differ.",
            "Example code is general. Adapt it to your site and test it before publishing.",
            "The scan ran after its owner confirmed the right to test this website.",
        ],
        "demo": "Demo data: a synthetic shop with faults planted on purpose",
    },
    "ar": {
        "title": "تقرير تقييم الموقع", "target": "الموقع", "scan_date": "تاريخ الفحص", "pages": "الصفحات المفتوحة",
        "overall_score": "الدرجة الإجمالية", "no_overall": "لا توجد درجة عامة", "areas": "الأقسام الستة عشر", "area": "القسم", "state": "الحالة", "score": "الدرجة", "checked": "ما فُحص", "results": "النتائج",
        "about": "ما هو الموقع وماذا يفعل", "says": "يقول عن نفسه", "model_says": "فهمه نموذج ذكاء اصطناعي هكذا", "languages": "اللغات الظاهرة", "can": "الوظائف الظاهرة", "opened": "الصفحات المفحوصة",
        "range": "على ماذا يعتمد هذا التقرير", "of_known": "{pages} من {known} صفحة معروفة", "links": "{answered} رابطًا رد، و{silent} لم يرد", "how_scanned": "طريقة الفحص", "read_only": "قراءة فقط، ولم يُرسل أو يُغيّر شيء", "changes": "نسخة ببيانات تجريبية، أُرسلت فيها النماذج",
        "browser": "المتصفح", "accounts": "الحسابات التجريبية", "leader": "من اختار الاختبارات", "fixed_rules": "قواعد ثابتة بلا نموذج ذكاء اصطناعي", "connected": "البيانات المرتبطة", "none_connected": "لا شيء",
        "passed": "ناجح", "failed": "فيه مشكلة", "unknown": "لم يُفحص", "on_pages": "{pages} من {of}", "pages_word": "الصفحات", "check": "الفحص", "result": "النتيجة", "details": "الأقسام بالتفصيل",
        "seen_on": "ظهرت {n} مرة", "suggestions": "اقتراحات", "suggestions_note": "نصائح في الصياغة والعرض. ليست عيوبًا ولا تغيّر أي درجة.",
        "tried": "ما وُجد وكيف انتهى", "tried_note": "كل صفحة ونموذج وزر ورحلة وجدها الفحص تُحسب مرة واحدة. «جُرّب ولم يظهر خطأ» أقل من إثبات عدم وجود خطأ.", "thing": "ماذا", "all_of": "وُجد",
        "tried_open": "لماذا لم يُحسم الباقي", "tried_old": "لم يُحسب هذا في هذا الفحص.",
        "how": "كيف تُحسب الدرجة", "how_text": [
            "يُعد الفحص ناجحًا فقط إذا أُجري ولم يجد شيئًا. ما لم يُجرَ يظهر «لم يُفحص» ولا يُحسب جيدًا أبدًا.",
            "درجة القسم هي نسبة وزن فحوصه الناجحة من وزن فحوصه التي أُجريت. تُحسب النسبة من 100، أو من رقم أقل ما دامت هناك مشكلة مفتوحة: {critical} للحرجة، و{high} للعالية، و{medium} للمتوسطة، و{low} للمنخفضة. والأسوأ هي التي تُحسب.",
            "لا درجة للقسم إذا فُحص أقل من {coverage}% من وزنه.",
            "الدرجة العامة هي متوسط درجات الأقسام بالأوزان أدناه. المشكلة الحرجة المفتوحة تحدها عند {all_critical}، والعالية عند {all_high}. ولا توجد درجة عامة إذا لم يكتمل الفحص، أو كان أحد أقسام التصفح العادي بلا درجة، أو فُحصت أقل من {pages} صفحة وأقل من {percent}% من الصفحات المعروفة.",
            "تلخص هذا الفحص فقط وليست شهادة، ولا تُقارن بفحوص لها فحوص أو صفحات مختلفة."],
        "weight": "الوزن", "not_met": "غير محقق: {rule}", "now": "القيمة: {value}", "capped": "من {n} ما دامت أسوأ مشكلة فيه مفتوحة", "still": "ما زالت موجودة", "not_again": "لم تُفحص مرة أخرى", "not_again_note": "الفحص الذي وجدها لم يُجرَ على الصفحة نفسها هذه المرة، فلا أحد يعرف حالها.",
        "retest": "بعد الإصلاح اضغط «تأكد أنها أُصلحت» بجانب المشكلة، أو أعد الفحص.", "limit": "حدود القسم", "value": "القيمة", "step": "الخطوة", "visitors": "الزوار", "lost": "غادروا قبل هذه الخطوة",
        "period": "الفترة", "your_site": "موقعك", "loads": "مرات التحميل", "device": "الجهاز", "phone": "هاتف", "desktop": "كمبيوتر", "all": "الكل", "main_ms": "المحتوى الأساسي", "jump": "إزاحة المحتوى", "weight_kb": "حجم الصفحة", "when": "وقت القياس", "plan_empty": "لم تجد الفحوص التي أُجريت شيئًا يحتاج إلى إصلاح.",
        "security": "الأمان", "performance": "الأداء", "functional": "الوظائف",
        "standing": {"confirmed": "مؤكدة", "suspected": "مشتبه بها", "unverified": "تعذر التحقق منها", "false_positive": "ليست مشكلة",
                     "fixed": "تم إصلاحها", "regression": "عادت من جديد"}, "said": "قال فريقك",
        "summary": "الملخص", "findings_title": "المشاكل وحلولها", "defense_title": "توصيات الحماية",
        "correlations_title": "مشاكل يزيد بعضها خطر بعض", "total": "النتائج",
        "no_findings": "لم تجد الفحوص التي أُجريت أي مشكلة.", "why": "لماذا يهم", "fix": "طريقة الإصلاح",
        "found": "شوهدت", "objective": "أثناء اختبار", "expected": "المتوقع", "actual": "ما حدث", "times": "خطوات الوصول إليها",
        "code": "مثال للكود", "page": "الصفحة", "first": "ابدأ بإصلاح هذه", "compare": "قبل وبعد",
        "before": "الفحص السابق", "after": "هذا الفحص", "fixed": "أُصلحت", "new": "جديدة", "same": "ما زالت موجودة",
        "fixed_list": "ما أُصلح منذ الفحص السابق", "effort": "الجهد", "impact": "الأثر",
        "evidence": "الدليل من الفحص", "scope": "النطاق والحدود",
        "not_run": "فحوص لم تُجرَ",
        "not_run_note": "هذه ليست فحوصًا ناجحة: لا يعرف الفحص نتيجتها.",
        "sev": {"critical": "حرجة", "high": "عالية", "medium": "متوسطة", "low": "منخفضة", "info": "ملاحظة"},
        "levels": {"quick": "سريع", "moderate": "متوسط", "significant": "كبير", "high": "عالٍ", "medium": "متوسط",
                   "low": "منخفض"},
        "limits": [
            "الفحوص آلية وغير مدمرة، وتغطي الصفحات التي فُتحت في هذا الفحص، ولا يمكنها اكتشاف كل الثغرات.",
            "قيم السرعة من تحميل واحد على جهاز الفحص، وتختلف عند الزوار.",
            "أمثلة الكود عامة: عدّلها لتناسب موقعك واختبرها قبل النشر.",
            "أُجري الفحص بعد أن أكد صاحبه حقه في اختبار هذا الموقع.",
        ],
        "demo": "بيانات تجريبية: متجر اصطناعي زُرعت فيه الأخطاء عمدًا",
    },
}


def e(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


HIDDEN = (
    (re.compile(r"\b[\w.+-]{1,64}@((?:[\w-]+\.)+[a-zA-Z]{2,})"), r"•••@\1"),
    (re.compile(r"(?i)([?&;\s\"'](?:token|key|apikey|api_key|password|secret|session|sid|auth|code)=)[^&\s\"'<>]{4,}"), r"\1•••"),
    (re.compile(r"(?i)\b(bearer\s+)[\w.~+/=-]{8,}"), r"\1•••"),
    (re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[abp])[-_][A-Za-z0-9_-]{10,}|\beyJ[\w-]{8,}\.[\w-]+\.[\w-]*|\bAKIA[0-9A-Z]{12,}"), "•••"),
    (re.compile(r"(?<![\d/:_-])(?<!\d[.,])\+?\d(?:[ -]?\d){9,14}(?![\d/:_-]|[.,]\d)"), "•••"),  # telephone and card numbers
)


def hide(value):
    """Mail addresses, telephone numbers and keys that stood on a page are left out of a report that may be passed on."""
    if isinstance(value, str):
        for pattern, instead in HIDDEN:
            value = pattern.sub(instead, value)
        return value
    if isinstance(value, dict):
        return {k: v if k in ("fingerprint", "spot", "sha256", "screenshot", "found") else hide(v) for k, v in value.items()}
    return [hide(v) for v in value] if isinstance(value, list) else value


def _font_css() -> str:
    """The brand font, embedded, so that the PDF never depends on the fonts of the machine that prints it."""
    css = []
    for subset, ranges in (("arabic", "U+0600-06FF,U+0750-077F,U+200C-200E,U+FB50-FDFF,U+FE70-FEFF"),
                           ("latin", "U+0000-00FF,U+2000-206F,U+20AC,U+2190-2193,U+2212")):
        path = FONTS / f"baloo-bhaijaan-2-{subset}-wght-normal.woff2"
        if path.is_file():
            data = base64.b64encode(path.read_bytes()).decode()
            css.append("@font-face{font-family:Baloo;font-weight:400 800;src:url(data:font/woff2;base64,"
                       f"{data}) format('woff2');unicode-range:{ranges}}}")
    return "".join(css)


def _picture(name: str, base_url: str, artifact_dir: Path | None) -> str:
    if artifact_dir is None:
        return f"{e(base_url)}/{e(name)}" if base_url else ""
    path = artifact_dir / name
    if Path(name).name != name or not path.is_file():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()


def _evidence(f: dict, t: dict, base_url: str, artifact_dir: Path | None) -> str:
    spot = (f.get("evidence") or {}).get("spot") or {}
    src = _picture(spot["shot"], base_url, artifact_dir) if spot.get("shot") else ""
    if not src:
        return ""
    x, y, w, h = (min(1.0, max(0.0, float(spot.get(k, 0)))) * 100 for k in ("x", "y", "w", "h"))
    phone = " phone" if spot.get("device") in ("phone", "tablet") else ""
    return (f'<figure class="shot{phone}" dir="ltr"><img src="{src}" alt="{t["evidence"]}">'
            f'<i style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%"></i></figure>')


def _finding(i: int, f: dict, lang: str, base_url: str, artifact_dir: Path | None) -> str:
    t = TEXT[lang]
    f = hide(f)
    texts = f.get("text") or {}
    txt = texts.get(lang) or texts.get("en") or {}
    sev = f.get("severity", "info")
    why = f'<p><b>{t["why"]}:</b> {e(txt["why"])}</p>' if txt.get("why") else ""
    fix = txt.get("fix") or f.get("fix")
    fix = f'<p class="fix"><b>{t["fix"]}:</b> {e(fix)}</p>' if fix else ""
    code = "".join(f'<div class="code"><span>{e(s["technology"])}</span><pre dir="ltr">{e(s["code"])}</pre></div>'
                   for s in solutions.for_kind(f.get("kind", ""))[:2])
    url = f'<p class="url"><b>{t["page"]}:</b> <span dir="ltr">{e(f["url"])}</span></p>' if f.get("url") else ""
    ev = f.get("evidence") or {}
    how = "".join(f"<li>{e(str(x)[:300])}</li>" for x in (ev.get("steps") or [])[:12])
    how = f'<p><b>{t["times"]}:</b></p><ol dir="auto">{how}</ol>' if how else ""
    if ev.get("proof") and ev.get("expected"):
        how += f'<p dir="auto"><b>{t["expected"]}:</b> {e(str(ev["expected"])[:400])}</p><p dir="auto"><b>{t["actual"]}:</b> {e(str(ev.get("actual"))[:400])}</p>'
    if ev.get("objective"):
        url += f'<p><b>{t["objective"]}:</b> {e(ev["objective"])}</p>'
    if seen := ev.get("found"):
        at = datetime.fromtimestamp(seen["at"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        size = "×".join(str(x) for x in seen.get("viewport") or [] if x)
        url += f'<p><b>{t["found"]}:</b> <span dir="ltr">{e(", ".join(x for x in (at, seen.get("browser"), size) if x))}</span></p>'
    standing = f'<span class="engine">{t["standing"][f["standing"]]}</span>' if f.get("standing") else ""
    if f.get("mark"):
        url += f'<p><b>{t["said"]}:</b> {e(f["mark"]["note"])}</p>'
    return f"""<article class="finding" id="p-{e(f.get("fingerprint"))}" style="border-inline-start-color:{SEVERITY_COLORS.get(sev, '#55655d')}">
<header><span class="num">{i}</span><span class="sev" style="background:{SEVERITY_COLORS.get(sev, '#55655d')}">{t["sev"].get(sev, e(sev))}</span>
<span class="engine">{e(BY_ID[where[0].id].en if lang == "en" else BY_ID[where[0].id].ar) if (where := area_of(f.get("kind") or "")) else ""}</span>{standing}</header>
<h3>{e(txt.get("title") or f.get("title"))}</h3><p>{e(txt.get("detail") or f.get("detail"))}</p>{url}{how}{why}{fix}
{_evidence(f, t, base_url, artifact_dir)}{code}</article>"""


TONE = {"measured": "#1f7a4d", "partial": "#9a5b00", "connect": "#1d5a8f", "unavailable": "#55655d", "not_applicable": "#55655d"}
SIGN = {"passed": "✓", "failed": "✕", "unclear": "?", "not_run": "–", "not_applicable": "·"}


def _when(at: float | None) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if at else "-"


def _title(f: dict, lang: str) -> str:
    return e(hide(((f.get("text") or {}).get(lang) or {}).get("title") or f.get("title") or ""))


def _about(report: dict, t: dict, lang: str) -> str:
    site, comma = hide(report["site"]), "، " if lang == "ar" else ", "
    rows = [(t["says"], site["says"]), (t["model_says"], site["model_says"]), (t["languages"], comma.join(site["languages"])), (t["can"], comma.join(x["text"][lang] for x in site["functions"]))]
    pages = "".join(f'<li><bdi dir="ltr">{e(p["path"])}</bdi> <span dir="auto">{e(p["title"])}</span></li>' for p in site["pages"])
    return (f'<section><h2>{t["about"]}</h2><dl class="facts">' + "".join(f"<dt>{k}</dt><dd><bdi>{e(v)}</bdi></dd>" for k, v in rows if v) + "</dl>"
            + (f'<h3>{t["opened"]}</h3><ul class="pages">{pages}</ul>' if pages else "") + "</section>")


def _range(report: dict, t: dict, lang: str) -> str:
    s, comma = report["scope"], "، " if lang == "ar" else ", "
    b = s["browser"] or {}
    sizes = ", ".join(f"{v['width']}×{v['height']}" for v in (b.get("viewport"), b.get("phone")) if v)
    connected = comma.join(next(a for a in report["areas"] if a["id"] == {"funnel": "conversion"}.get(k, k))["name"][lang] for k in s["connected"])
    rows = [(t["opened"], f'{t["of_known"].format(pages=s["pages"], known=s["known_pages"])} ({s["page_percent"]}%)' + comma + t["links"].format(**s["links"])),
            (t["how_scanned"], t["read_only"] if s["read_only"] else t["changes"] if s["read_only"] is not None else "-"),
            (t["browser"], f'{b.get("browser") or "-"} {sizes}'), (t["accounts"], comma.join(s["roles"]) or t["none_connected"]), (t["leader"], s["model"] or t["fixed_rules"]), (t["connected"], connected or t["none_connected"])]
    return f'<section><h2>{t["range"]}</h2><dl class="facts">' + "".join(f"<dt>{k}</dt><dd><bdi>{e(v)}</bdi></dd>" for k, v in rows) + "</dl></section>"


def _score(a: dict) -> str:
    return "–" if a["score"] is None else str(a["score"])


def _table(report: dict, t: dict, lang: str) -> str:
    rows = []
    for i, a in enumerate(report["areas"], 1):
        n, parts = a["counts"], []
        if a["checks"]:
            parts = [f'{n["passed"]} {t["passed"]}', f'{n["failed"]} {t["failed"]}', f'{n["not_run"] + n["unclear"]} {t["unknown"]}']
        note = ("، " if lang == "ar" else ", ").join(parts) or e(a["reasons"][0]["text"][lang] if a["reasons"] else "")
        rows.append(f'<tr><td>{i}</td><th><a href="#a-{a["id"]}">{e(a["name"][lang])}</a></th><td><span class="state" style="color:{TONE[a["state"]]}">{e(a["state_text"][lang])}</span></td>'
                    f'<td class="num-cell"><b>{_score(a)}</b></td><td>{f"<span class=meter><i style=width:{a['coverage']}%></i></span> {a['coverage']}%" if a["checks"] else "–"}</td><td>{note}</td></tr>')
    return (f'<section><h2>{t["areas"]}</h2><table class="areas"><thead><tr><th>#</th><th>{t["area"]}</th><th>{t["state"]}</th><th>{t["score"]}</th><th>{t["checked"]}</th><th>{t["results"]}</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></section>')


def _tried(tried: dict | None, t: dict, lang: str) -> str:
    """How much of what was found was used. A scan from before this was counted says so and shows no numbers."""
    if not tried:
        return f'<section id="tried"><h2>{t["tried"]}</h2><p>{t["tried_old"]}</p></section>'
    heads = "".join(f"<th>{e(v[lang])}</th>" for v in tried["results"].values())
    rows = "".join(f'<tr><th>{e(r["name"][lang])}</th><td><b>{r["total"]}</b></td>' + "".join(f'<td>{r["results"].get(k, 0) or "–"}</td>' for k in tried["results"]) + "</tr>" for r in tried["rows"])
    why = "".join(f'<li>{e(r["name"][lang])}: <b>{x["n"]}</b> {e(tried["results"][x["result"]][lang])}. {e(tried["why"][x["why"]][lang])}</li>' for r in tried["rows"] for x in r["reasons"])
    return (f'<section id="tried"><h2>{t["tried"]}</h2><p>{t["tried_note"]}</p><table class="areas tried"><thead><tr><th>{t["thing"]}</th><th>{t["all_of"]}</th>{heads}</tr></thead><tbody>{rows}</tbody></table>'
            + (f'<h3>{t["tried_open"]}</h3><ul class="plain">{why}</ul>' if why else "") + "</section>")


def _numbers(a: dict, t: dict, lang: str) -> str:
    """What the customer connected, as a table of its own kind."""
    rows = a["numbers"]
    if a["id"] == "conversion":
        body = "".join(f'<tr><th dir="auto">{e(r["name"])}</th><td>{r["value"]}</td><td>{"–" if r["lost_percent"] is None else str(r["lost_percent"]) + "%"}</td></tr>' for r in rows if r["id"] == "step")
        p = next((r for r in rows if r["id"] == "period"), None)
        return (f'<table><thead><tr><th>{t["step"]}</th><th>{t["visitors"]}</th><th>{t["lost"]}</th></tr></thead><tbody>{body}</tbody></table><p class="url">{t["period"]}: <bdi dir="ltr">{_when(p["from"])} – {_when(p["value"])}</bdi>. {t["device"]}: {t[p["device"]]}</p>') if p else ""
    if a["id"] == "competitors" and rows:
        ms = lambda r: "–" if r["lcp_ms"] is None else f'{r["lcp_ms"] / 1000:.1f} s'  # noqa: E731
        body = "".join(f'<tr><th><bdi>{e(r["name"] or t["your_site"])}</bdi></th><td>{t[r["device"]]}</td><td>{r["loads"]}</td><td dir="ltr">{ms(r)}</td><td>{"–" if r["cls"] is None else r["cls"]}</td>'
                       f'<td dir="ltr">{"–" if r["page_kb"] is None else str(r["page_kb"]) + " KB"}</td><td dir="ltr">{_when(r["value"]) if r["value"] else "–"}</td></tr>' for r in rows)
        return f'<table><thead><tr><th></th><th>{t["device"]}</th><th>{t["loads"]}</th><th>{t["main_ms"]}</th><th>{t["jump"]}</th><th>{t["weight_kb"]}</th><th>{t["when"]}</th></tr></thead><tbody>{body}</tbody></table>'
    if a["id"] in ("monitoring", "defender") and rows:
        cell = lambda r: _when(r["value"]) if r["id"] in ("last_check_at", "change") else r["value"]  # noqa: E731
        return "<table><tbody>" + "".join(f'<tr><th dir="auto">{e(r["label"][lang] if "label" in r else r.get("name") or r["id"])}</th><td dir="auto">{e(r["text"][lang] if "text" in r else "–" if r["value"] is None else cell(r))} {e(r.get("status"))}</td></tr>' for r in rows) + "</tbody></table>"
    return ""


def _area(i: int, a: dict, t: dict, lang: str, cards: str) -> str:
    connected, rows = a["group"] == "connect", []
    for c in a["checks"]:
        value = "" if c.get("value") is None else f' <small dir="ltr">({e(hide(str(c["value"])))})</small>'
        why = f'<br><small>{e(WHY[c["why"]][lang == "ar"])}</small>' if c["why"] else ""
        rows.append(f'<tr class="r-{c["result"]}"><td class="sign">{SIGN[c["result"]]}</td><td>{e(c["text"][lang])}{value}{why}</td><td>{RESULTS[c["result"]][lang == "ar"]}</td>'
                    + ("" if connected else f'<td>{t["on_pages"].format(pages=c["pages"], of=c["of"]) if c["result"] in ("passed", "failed", "unclear") and c["of"] > 1 else "–"}</td>') + f'<td>{c["weight"]}</td></tr>')
    table = (f'<table class="checks"><thead><tr><th></th><th>{t["check"]}</th><th>{t["result"]}</th>{"" if connected else f"<th>{t['pages_word']}</th>"}<th>{t["weight"]}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>' if rows else "")
    reasons = "" if rows else "".join(f"<p>{e(r['text'][lang])}</p>" for r in a["reasons"])
    score = "" if a["score"] is None else f' <b class="area-score">{a["score"]}/100</b>' + (f' <small>{t["capped"].format(n=a["limited_to"])}</small>' if a["limited_to"] else "")
    limit = f'<p class="url"><b>{t["limit"]}:</b> {e(a["limit"][lang])}</p>' if a["limit"] else ""
    return (f'<section class="area" id="a-{a["id"]}"><h3>{i}. {e(a["name"][lang])} <span class="state" style="color:{TONE[a["state"]]}">{e(a["state_text"][lang])}</span>{score}</h3>'
            f'{reasons}{_numbers(a, t, lang)}{table}{limit}{cards}</section>')


def _comparison(c: dict | None, t: dict, lang: str) -> str:
    if not c:
        return ""
    scores = ""
    if c["comparable"]:
        both = [(t["overall_score"], c["overall"][0], c["overall"][1]), *((s["name"][lang], s["old"], s["new"]) for s in c["scores"])]
        scores = (f'<table class="scores"><thead><tr><th></th><th>{t["before"]}</th><th>{t["after"]}</th></tr></thead><tbody>'
                  + "".join(f"<tr><th>{e(n)}</th><td>{'–' if o is None else o}</td><td><b>{'–' if w is None else w}</b></td></tr>" for n, o, w in both) + "</tbody></table>")
    else:
        scores = f'<p>{e(c["why"][lang])}</p>'
    lists = ""
    for key, title, note in (("fixed", t["fixed_list"], ""), ("new", t["new"], ""), ("still", t["still"], ""), ("not_checked", t["not_again"], t["not_again_note"])):
        if c[key]:
            lists += f'<h3>{title} ({len(c[key])})</h3>{f"<p>{note}</p>" if note else ""}<ul class="plain">' + "".join(f"<li>{_title(f, lang)}</li>" for f in c[key][:30]) + "</ul>"
    return f'<section><h2>{t["compare"]}</h2><p class="url">{t["before"]}: <bdi dir="ltr">{_when(c["old_at"])}</bdi></p>{scores}{lists}</section>'


def generate_report_html(
    run: dict,
    findings: list[dict],
    report: dict,
    defense_recs: list[dict] | None = None,
    correlations: list[dict] | None = None,
    lang: str = "en",
    artifact_base_url: str = "",
    artifact_dir: Path | None = None,
    comparison: dict | None = None,
    org: dict | None = None,
    demo: bool = False,
    not_run: list[dict] | None = None,
) -> str:
    """The whole report. `report` comes from areas.evaluate, `comparison` from areas.compare. ``artifact_dir`` embeds the pictures (for
    PDF and shared links); otherwise they are linked."""
    lang = "ar" if lang == "ar" else "en"
    t, org = TEXT[lang], org or {}
    by = {f["fingerprint"]: f for f in findings}
    order = {p["fingerprint"]: n for n, p in enumerate(report["plan"])}
    comma, items = "، " if lang == "ar" else ", ", []
    for p in report["plan"]:
        f = by.get(p["fingerprint"])
        if not f and p["fingerprint"] or len(items) == 8:
            continue
        area = e(BY_ID[p["area"]].ar if lang == "ar" else BY_ID[p["area"]].en)
        notes = comma.join([area, *([t["seen_on"].format(n=p["seen"])] if p["seen"] > 1 else []), *([t["standing"][p["standing"]]] if p["standing"] != "confirmed" else [])])
        to, title, fix = (f"p-{e(p['fingerprint'])}", _title(f, lang), ((f.get("text") or {}).get(lang) or {}).get("fix") or f.get("fix") or "") if f else \
            (f"a-{p['area']}", e(t["not_met"].format(rule=p["text"][lang])), t["now"].format(value=p["value"]))
        items.append(f'<li><a href="#{to}">{title}</a> <span class="sev" style="background:{SEVERITY_COLORS[p["severity"]]}">{t["sev"][p["severity"]]}</span> <small>{notes}</small><br>{e(hide(fix))}</li>')
    first = "".join(items)
    number, parts = 0, []
    for i, a in enumerate(report["areas"], 1):
        cards = ""
        for key in sorted((k for k in a["findings"] if k in by), key=lambda k: (order.get(k, 10**6), k)):
            number += 1
            cards += _finding(number, by[key], lang, artifact_base_url, artifact_dir)
        parts.append(_area(i, a, t, lang, cards))
    recs = []
    for r in defense_recs or []:
        txt = (r.get("text") or {}).get(lang) or {"title": r.get(f"title_{lang}"), "detail": r.get(f"detail_{lang}")}
        level = t["levels"]
        recs.append(f'<li><b>{e(txt["title"])}</b> <small>{t["effort"]}: {e(level.get(r.get("effort"), ""))}, '
                    f'{t["impact"]}: {e(level.get(r.get("impact"), ""))}</small><br>{e(txt["detail"])}</li>')
    chains = []
    for c in correlations or []:
        txt = (c.get("text") or {}).get(lang) or c
        chains.append(f"<li><b>{e(txt.get('title'))}</b><br>{e(txt.get('detail'))}</li>")
    advice = "".join(f'<li>{e(s["text"][lang])}<br><small dir="ltr">{e(", ".join(s["pages"]))}{f" +{s['count'] - len(s['pages'])}" if s["count"] > len(s["pages"]) else ""}</small></li>' for s in report["suggestions"])
    how = "".join(f"<li>{x.format(**CAPS, all_critical=OVERALL_CAPS['critical'], all_high=OVERALL_CAPS['high'], coverage=MIN_COVERAGE, pages=ENOUGH_PAGES, percent=ENOUGH_SHARE)}</li>" for x in t["how_text"])
    weights = "".join(f"<tr><th>{e(a.ar if lang == 'ar' else a.en)}</th><td>{a.weight or '–'}</td></tr>" for a in AREAS)
    brand = "" if org.get("white_label") else "IronEye"
    overall, n = report["overall"], report["counts"]
    value = overall["score"]
    ring = "#55655d" if value is None else "#1f7a4d" if value >= 80 else "#9a5b00" if value >= 50 else "#b3261e"
    sums = ("، " if lang == "ar" else ", ").join((f'<b>{n["passed"]}</b> {t["passed"]}', f'<b>{n["failed"]}</b> {t["failed"]}', f'<b>{n["not_run"] + n["unclear"]}</b> {t["unknown"]}'))
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{'rtl' if lang == 'ar' else 'ltr'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{t["title"]} - {e(run.get("target_url"))}</title>
<style>{_font_css()}
*{{box-sizing:border-box}}body{{font-family:Baloo,"Segoe UI",Tahoma,sans-serif;color:#15291f;background:#fff;margin:0 auto;max-width:900px;padding:24px;line-height:1.55;font-size:14px;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
h1{{font-size:30px;line-height:1.2;margin:0}}h2{{font-size:20px;color:#1f5c45;margin:30px 0 10px;break-after:avoid}}h3{{font-size:16px;margin:6px 0;break-after:avoid}}p{{margin:4px 0}}
.cover{{background:#163f30;color:#fff;border-radius:16px;padding:28px;display:grid;grid-template-columns:1fr 170px;gap:24px;align-items:center}}
.cover dl{{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;margin:16px 0 0}}.cover dt{{opacity:.75}}.cover dd{{margin:0;overflow-wrap:anywhere;text-align:start}}
.ring{{background:#fff;color:{ring};border-radius:50%;width:150px;height:150px;border:12px solid {ring};display:flex;flex-direction:column;align-items:center;justify-content:center;margin:auto}}.ring b{{font-size:44px;line-height:1}}.ring span{{font-size:12px;color:#15291f}}
.demo{{background:#ffe7a8;color:#4a3300;border-radius:8px;padding:6px 12px;font-weight:700;margin-bottom:12px}}
.withheld{{background:#fff3d6;color:#4a3300;border-radius:8px;padding:8px 14px;margin:12px 0}}.bar{{display:flex;height:16px;border-radius:8px;overflow:hidden;gap:2px;background:#fff}}.legend{{list-style:none;display:flex;flex-wrap:wrap;gap:6px 18px;padding:0;margin:8px 0}}.legend i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-inline-end:6px}}
.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}}.cards div{{background:#eef4ef;border-radius:12px;padding:12px;text-align:center}}.cards b{{font-size:28px;display:block;line-height:1.1}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #d6dfd5;padding:7px 10px;text-align:start}}.counts b{{font-size:18px;margin-inline-start:14px}}.counts b:first-child{{margin:0}}
.finding{{border:1px solid #d6dfd5;border-inline-start:5px solid;border-radius:10px;padding:12px 16px;margin:12px 0}}.finding header{{display:flex;gap:8px;align-items:center;break-after:avoid}}.num{{font-weight:700;color:#55655d}}.sev{{color:#fff;border-radius:6px;padding:1px 9px;font-size:12px;font-weight:700}}.engine{{background:#eef4ef;border-radius:6px;padding:1px 9px;font-size:12px}}
.fix{{background:#eef4ef;border-radius:8px;padding:8px 12px;margin-top:8px}}.url{{font-size:12.5px;overflow-wrap:anywhere;color:#44564c}}
.code{{margin-top:8px;break-inside:avoid}}.code span{{font-size:12px;font-weight:700;color:#44564c}}pre{{font-family:Consolas,"DejaVu Sans Mono",monospace;font-size:11.5px;background:#f6f8f6;border:1px solid #d6dfd5;border-radius:8px;padding:9px 12px;margin:2px 0;white-space:pre-wrap;overflow-wrap:anywhere;text-align:left}}
.shot{{position:relative;display:inline-block;margin:10px 0 0;border:1px solid #d6dfd5;line-height:0;max-width:440px;break-inside:avoid}}.shot.phone{{max-width:190px}}.shot img{{width:100%}}.shot i{{position:absolute;border:3px solid #d23a28;border-radius:5px;box-shadow:0 0 0 2px #fff}}
.list li,.plain li{{margin:8px 0;break-inside:avoid}}small{{color:#44564c}}.limits{{font-size:12.5px;color:#44564c}}.foot{{border-top:1px solid #d6dfd5;margin-top:28px;padding-top:10px;font-size:12.5px;color:#44564c}}
a{{color:#1f5c45}}.state{{font-weight:700;font-size:12.5px;white-space:nowrap}}.meter{{display:inline-block;width:56px;height:7px;border-radius:4px;background:#d6dfd5;vertical-align:middle;overflow:hidden}}.meter i{{display:block;height:100%;background:#1f5c45}}
.areas td,.areas th{{font-size:13px;vertical-align:top}}.num-cell b{{font-size:17px}}.area{{border-top:2px solid #1f5c45;margin-top:26px;padding-top:6px}}.area h3{{font-size:18px}}.area-score{{margin-inline-start:8px}}
.checks{{font-size:13px;margin:8px 0}}.checks td{{vertical-align:top}}.sign{{font-weight:800;width:22px}}.r-passed .sign{{color:#1f7a4d}}.r-failed .sign{{color:#b3261e}}.r-failed td:nth-child(2){{font-weight:700}}
.facts{{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;margin:0}}.facts dt{{color:#44564c}}.facts dd{{margin:0;overflow-wrap:anywhere}}.pages{{columns:2;padding-inline-start:18px;font-size:12.5px}}.first li{{margin:9px 0}}.weights{{max-width:420px;font-size:12.5px}}tr{{break-inside:avoid}}
@page{{size:A4}}@media print{{body{{max-width:none;padding:0}}}}@media(max-width:600px){{body{{padding:14px}}.cover{{grid-template-columns:1fr}}.pages{{columns:1}}.areas:not(.tried) :is(td,th):is(:nth-child(5),:nth-child(1)){{display:none}}td,th{{padding:6px 5px}}#tried{{overflow-x:auto}}}}
</style></head><body>
{f'<p class="demo">{t["demo"]}</p>' if demo else ""}
<header class="cover"><div><p>{e(org.get("name") or brand)}</p><h1>{t["title"]}</h1>
<dl><dt>{t["target"]}</dt><dd><bdi dir="ltr">{e(hide(run.get("target_url") or ""))}</bdi></dd><dt>{t["scan_date"]}</dt><dd><bdi dir="ltr">{_when(run.get("created_at"))}</bdi></dd><dt>{t["results"]}</dt><dd>{sums}</dd></dl></div>
<div class="ring"><b>{"–" if value is None else value}</b><span>{t["no_overall"] if value is None else t["overall_score"]}</span></div></header>
{"".join(f'<p class="withheld">{e(w["text"][lang])}</p>' for w in overall["withheld"])}
<section><h2>{t["first"]}</h2>{f'<ol class="first">{first}</ol><p class="url">{t["retest"]}</p>' if first else f"<p>{t['plan_empty']}</p>"}</section>
{_comparison(comparison, t, lang)}
{_table(report, t, lang)}
{_about(report, t, lang)}
{_range(report, t, lang)}
{_tried(report["tried"], t, lang)}
<h2>{t["details"]}</h2>
{"".join(parts)}
{f'<section><h2>{t["suggestions"]}</h2><p>{t["suggestions_note"]}</p><ul class="list">{advice}</ul></section>' if advice else ""}
{f'<section><h2>{t["correlations_title"]}</h2><ul class="list">{"".join(chains)}</ul></section>' if chains else ""}
{f'<section><h2>{t["defense_title"]}</h2><ul class="list">{"".join(recs)}</ul></section>' if recs else ""}
{f'<section><h2>{t["not_run"]}</h2><p>{t["not_run_note"]}</p>{not_run_list(not_run, lang)}</section>' if not_run else ""}
<section class="limits"><h2>{t["how"]}</h2><ul>{how}</ul><table class="weights"><thead><tr><th>{t["area"]}</th><th>{t["weight"]}</th></tr></thead><tbody>{weights}</tbody></table></section>
<section class="limits"><h2>{t["scope"]}</h2><ul>{"".join(f"<li>{x}</li>" for x in t["limits"])}</ul></section>
<p class="foot">{e(org.get("report_footer") or "")} {brand}</p>
</body></html>"""
