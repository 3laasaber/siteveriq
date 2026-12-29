"""The client report: one self-contained HTML document, also printed to PDF by pdf_render.py.

Every number comes from the stored run. Site text is escaped, no script is emitted, and the limits of the scan are
printed in the report itself.
"""

from __future__ import annotations

import base64
import html
from datetime import datetime, timezone
from pathlib import Path

from . import solutions
from .comparison import engine_scores, finding_engine
from .not_run import not_run_list
from .score import POINTS

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEVERITY_COLORS = {"critical": "#7d1128", "high": "#b3261e", "medium": "#9a5b00", "low": "#1d5a8f", "info": "#55655d"}
FONTS = Path(__file__).resolve().parents[2] / "web" / "public" / "fonts"

TEXT = {
    "en": {
        "title": "Website Assessment Report", "target": "Website", "scan_date": "Scan date", "pages": "Pages opened",
        "overall_score": "Overall Score", "security": "Security", "performance": "Performance",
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
        "lead": "This scan opened {pages} page(s) and found {total} different problem(s), {urgent} of them critical or high.",
        "lead_clean": "This scan opened {pages} page(s). None of the checks that ran found a problem.",
        "limits": [
            "The score is 100 minus fixed points per problem ({critical} critical, {high} high, {medium} medium, {low} low). It sums up this scan only and is not a certification.",
            "Checks are automated and non-destructive. They cover the pages opened in this scan and cannot find every vulnerability.",
            "Speed values are one load from the scanning machine. Visitors' times differ.",
            "Example code is general. Adapt it to your site and test it before publishing.",
            "The scan ran after its owner confirmed the right to test this website.",
        ],
        "demo": "Demo data: a synthetic shop with faults planted on purpose",
    },
    "ar": {
        "title": "تقرير تقييم الموقع", "target": "الموقع", "scan_date": "تاريخ الفحص", "pages": "الصفحات المفتوحة",
        "overall_score": "الدرجة الإجمالية", "security": "الأمان", "performance": "الأداء", "functional": "الوظائف",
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
        "lead": "فتح هذا الفحص {pages} صفحة ووجد {total} مشكلة مختلفة، منها {urgent} حرجة أو عالية.",
        "lead_clean": "فتح هذا الفحص {pages} صفحة، ولم تجد الفحوص التي أُجريت أي مشكلة.",
        "limits": [
            "الدرجة هي 100 ناقص نقاط ثابتة لكل مشكلة ({critical} للحرجة، {high} للعالية، {medium} للمتوسطة، {low} للمنخفضة). تلخص هذا الفحص فقط وليست شهادة اعتماد.",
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
    return f"""<article class="finding" style="border-inline-start-color:{SEVERITY_COLORS.get(sev, '#55655d')}">
<header><span class="num">{i}</span><span class="sev" style="background:{SEVERITY_COLORS.get(sev, '#55655d')}">{t["sev"].get(sev, e(sev))}</span>
<span class="engine">{t[finding_engine(f)]}</span>{standing}</header>
<h3>{e(txt.get("title") or f.get("title"))}</h3><p>{e(txt.get("detail") or f.get("detail"))}</p>{url}{how}{why}{fix}
{_evidence(f, t, base_url, artifact_dir)}{code}</article>"""


def _comparison(comparison: dict | None, lang: str) -> str:
    if not comparison:
        return ""
    t, s, c = TEXT[lang], comparison["summary"], comparison["score_change"]
    rows = "".join(
        f'<tr><th>{t[key]}</th><td>{c[name]["old"]}</td><td><b>{c[name]["new"]}</b></td>'
        f'<td dir="ltr">{c[name]["delta"]:+d}</td></tr>'
        for name, key in (("overall", "overall_score"), ("functional", "functional"), ("security", "security"),
                          ("performance", "performance")))
    fixed = "".join(f'<li>{e(((f.get("text") or {}).get(lang) or {}).get("title") or f["title"])}</li>'
                    for f in comparison["resolved"][:20])
    return f"""<section><h2>{t["compare"]}</h2>
<table class="scores"><thead><tr><th></th><th>{t["before"]}</th><th>{t["after"]}</th><th></th></tr></thead><tbody>{rows}</tbody></table>
<p class="counts"><b>{s["resolved_issues"]}</b> {t["fixed"]} <b>{s["new_issues"]}</b> {t["new"]} <b>{s["persisted_issues"]}</b> {t["same"]}</p>
{f'<h3>{t["fixed_list"]}</h3><ul class="plain">{fixed}</ul>' if fixed else ""}</section>"""


def generate_report_html(
    run: dict,
    findings: list[dict],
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
    """The whole report. ``artifact_dir`` embeds the pictures (for PDF); otherwise they are linked."""
    lang = "ar" if lang == "ar" else "en"
    t, org = TEXT[lang], org or {}
    scores = engine_scores(findings)
    counts = {s: sum(f.get("severity") == s for f in findings) for s in SEVERITIES}
    pages = (run.get("usage") or {}).get("pages_observed") or 0
    when = datetime.fromtimestamp(run["created_at"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC") \
        if run.get("created_at") else "-"
    lead = t["lead" if findings else "lead_clean"].format(pages=pages, total=len(findings),
                                                          urgent=counts["critical"] + counts["high"])
    total = len(findings) or 1
    bar = "".join(f'<span style="width:{counts[s] / total * 100:.2f}%;background:{SEVERITY_COLORS[s]}"></span>'
                  for s in SEVERITIES if counts[s])
    legend = "".join(f'<li><i style="background:{SEVERITY_COLORS[s]}"></i>{t["sev"][s]} <b>{counts[s]}</b></li>'
                     for s in SEVERITIES if counts[s])
    cards = "".join(f'<div><b>{scores[k]}</b><span>{t[k]}</span></div>'
                    for k in ("functional", "security", "performance"))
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
    brand = "" if org.get("white_label") else "IronEye"
    body = "".join(_finding(i, f, lang, artifact_base_url, artifact_dir) for i, f in enumerate(findings, 1))
    overall = scores["overall"]
    ring = "#1f7a4d" if overall >= 70 else "#9a5b00" if overall >= 40 else "#b3261e"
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
.lead{{font-size:17px;margin:20px 0 14px}}.bar{{display:flex;height:16px;border-radius:8px;overflow:hidden;gap:2px;background:#fff}}.legend{{list-style:none;display:flex;flex-wrap:wrap;gap:6px 18px;padding:0;margin:8px 0}}.legend i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-inline-end:6px}}
.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}}.cards div{{background:#eef4ef;border-radius:12px;padding:12px;text-align:center}}.cards b{{font-size:28px;display:block;line-height:1.1}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #d6dfd5;padding:7px 10px;text-align:start}}.counts b{{font-size:18px;margin-inline-start:14px}}.counts b:first-child{{margin:0}}
.finding{{border:1px solid #d6dfd5;border-inline-start:5px solid;border-radius:10px;padding:12px 16px;margin:12px 0}}.finding header{{display:flex;gap:8px;align-items:center;break-after:avoid}}.num{{font-weight:700;color:#55655d}}.sev{{color:#fff;border-radius:6px;padding:1px 9px;font-size:12px;font-weight:700}}.engine{{background:#eef4ef;border-radius:6px;padding:1px 9px;font-size:12px}}
.fix{{background:#eef4ef;border-radius:8px;padding:8px 12px;margin-top:8px}}.url{{font-size:12.5px;overflow-wrap:anywhere;color:#44564c}}
.code{{margin-top:8px;break-inside:avoid}}.code span{{font-size:12px;font-weight:700;color:#44564c}}pre{{font-family:Consolas,"DejaVu Sans Mono",monospace;font-size:11.5px;background:#f6f8f6;border:1px solid #d6dfd5;border-radius:8px;padding:9px 12px;margin:2px 0;white-space:pre-wrap;overflow-wrap:anywhere;text-align:left}}
.shot{{position:relative;display:inline-block;margin:10px 0 0;border:1px solid #d6dfd5;line-height:0;max-width:440px;break-inside:avoid}}.shot.phone{{max-width:190px}}.shot img{{width:100%}}.shot i{{position:absolute;border:3px solid #d23a28;border-radius:5px;box-shadow:0 0 0 2px #fff}}
.list li,.plain li{{margin:8px 0;break-inside:avoid}}small{{color:#44564c}}.limits{{font-size:12.5px;color:#44564c}}.foot{{border-top:1px solid #d6dfd5;margin-top:28px;padding-top:10px;font-size:12.5px;color:#44564c}}
@page{{size:A4}}@media print{{body{{max-width:none;padding:0}}}}@media(max-width:600px){{.cover{{grid-template-columns:1fr}}}}
</style></head><body>
{f'<p class="demo">{t["demo"]}</p>' if demo else ""}
<div class="cover"><div><p>{e(org.get("name") or brand)}</p><h1>{t["title"]}</h1>
<dl><dt>{t["target"]}</dt><dd dir="ltr">{e(run.get("target_url"))}</dd><dt>{t["scan_date"]}</dt><dd dir="ltr">{when}</dd><dt>{t["pages"]}</dt><dd>{pages}</dd></dl></div>
<div class="ring"><b>{overall}</b><span>{t["overall_score"]}</span></div></div>
<p class="lead">{lead}</p>
<div class="bar" dir="{'rtl' if lang == 'ar' else 'ltr'}">{bar}</div><ul class="legend">{legend}</ul><div class="cards">{cards}</div>
{_comparison(comparison, lang)}
{f'<section><h2>{t["correlations_title"]}</h2><ul class="list">{"".join(chains)}</ul></section>' if chains else ""}
<section><h2>{t["findings_title"]} ({len(findings)})</h2>{body or f'<p>{t["no_findings"]}</p>'}</section>
{f'<section><h2>{t["defense_title"]}</h2><ul class="list">{"".join(recs)}</ul></section>' if recs else ""}
{f'<section><h2>{t["not_run"]}</h2><p>{t["not_run_note"]}</p>{not_run_list(not_run, lang)}</section>' if not_run else ""}
<section class="limits"><h2>{t["scope"]}</h2><ul>{"".join(f"<li>{x.format(**POINTS)}</li>" for x in t["limits"])}</ul></section>
<p class="foot">{e(org.get("report_footer") or "")} {brand}</p>
</body></html>"""
