"""Engine 01 – AI Security Intelligence: finding correlation, prioritization, and insight generation.

This engine works in two modes:
1. Rule-based (always available): deterministic correlation patterns and severity adjustment.
2. AI-enhanced (when provider configured): natural language explanations and attack chain analysis.
"""

from __future__ import annotations

CORRELATION_RULES: list[dict] = [
    {
        "id": "chain-xss-no-csp",
        "name_en": "XSS risk amplified by missing CSP",
        "name_ar": "خطر XSS مضخّم بسبب غياب CSP",
        "detail_en": "Without Content-Security-Policy, any reflected or stored XSS can execute arbitrary scripts. The combined risk is higher than either finding alone.",
        "detail_ar": "بدون سياسة أمان المحتوى، أي XSS منعكس أو مخزّن يمكنه تنفيذ سكربتات عشوائية. الخطر المشترك أعلى من كل نتيجة على حدة.",
        "requires": ["missing_csp"],
        "amplifies": ["form_no_csrf"],
        "severity_boost": 1,
    },
    {
        "id": "chain-cookie-theft",
        "name_en": "Session hijacking via insecure cookies",
        "name_ar": "اختطاف الجلسة عبر كوكيز غير آمنة",
        "detail_en": "Cookies without Secure + HttpOnly flags, combined with missing HSTS, create a session theft vector via network interception.",
        "detail_ar": "الكوكيز بدون علامات Secure + HttpOnly مع غياب HSTS تُنشئ مسار سرقة جلسة عبر اعتراض الشبكة.",
        "requires": ["cookie_no_secure", "cookie_no_httponly"],
        "amplifies": ["missing_hsts"],
        "severity_boost": 1,
    },
    {
        "id": "chain-secret-exposure",
        "name_en": "Credentials exposed in page source",
        "name_ar": "بيانات اعتماد مكشوفة في مصدر الصفحة",
        "detail_en": "API keys or tokens in the page source, combined with exposed admin paths, may allow unauthorized access to backend systems.",
        "detail_ar": "مفاتيح API أو الرموز في مصدر الصفحة مع مسارات إدارة مكشوفة قد تسمح بوصول غير مصرّح لأنظمة الخلفية.",
        "requires": ["secret_in_source"],
        "amplifies": ["sensitive_path_exposed", "admin_login_reachable", "admin_page_reachable"],
        "severity_boost": 2,
    },
    {
        "id": "chain-mixed-content",
        "name_en": "Mixed content undermines TLS protection",
        "name_ar": "المحتوى المختلط يقوّض حماية TLS",
        "detail_en": "HTTP resources on an HTTPS page can be intercepted and modified. If forms submit over these connections, user data is at risk.",
        "detail_ar": "موارد HTTP على صفحة HTTPS يمكن اعتراضها وتعديلها. إذا أُرسلت النماذج عبر هذه الاتصالات، بيانات المستخدم في خطر.",
        "requires": ["mixed_content"],
        "amplifies": ["form_no_csrf"],
        "severity_boost": 1,
    },
    {
        "id": "chain-perf-security",
        "name_en": "Performance issues may mask security problems",
        "name_ar": "مشاكل الأداء قد تخفي مشاكل أمنية",
        "detail_en": "Very slow page loads combined with large unoptimized resources may indicate a denial-of-service vulnerability or resource exhaustion vector.",
        "detail_ar": "تحميل الصفحات البطيء جداً مع موارد كبيرة غير محسّنة قد يشير إلى ثغرة حرمان من الخدمة أو استنزاف الموارد.",
        "requires": ["lcp_slow", "resource_large"],
        "amplifies": [],
        "severity_boost": 0,
    },
    # --- Phase 2: New correlation rules ---
    {
        "id": "chain-csp-bypass",
        "name_en": "Weak CSP with unsafe-inline enables XSS execution",
        "name_ar": "CSP ضعيف مع unsafe-inline يتيح تنفيذ XSS",
        "detail_en": "CSP allows unsafe-inline scripts AND has no default-src fallback, making XSS trivially exploitable even with CSP present.",
        "detail_ar": "CSP يسمح بسكربتات unsafe-inline وبدون default-src احتياطي، مما يجعل XSS قابلاً للاستغلال بسهولة حتى مع وجود CSP.",
        "requires": ["csp_unsafe_inline", "csp_no_default_src"],
        "amplifies": ["form_no_csrf"],
        "severity_boost": 1,
    },
    {
        "id": "chain-cors-data-theft",
        "name_en": "CORS misconfiguration enables credential theft",
        "name_ar": "خطأ تكوين CORS يتيح سرقة بيانات الاعتماد",
        "detail_en": "A CORS policy allowing dangerous origins with credentials, combined with session cookies lacking SameSite, enables cross-origin session theft.",
        "detail_ar": "سياسة CORS تسمح بأصول خطيرة مع بيانات الاعتماد، مع كوكيز جلسة بدون SameSite، تتيح سرقة الجلسة عبر الأصول.",
        "requires": ["cors_wildcard_credentials"],
        "amplifies": ["cookie_no_samesite"],
        "severity_boost": 2,
    },
    {
        "id": "chain-sql-disclosure",
        "name_en": "SQL errors with exposed admin paths signal injection risk",
        "name_ar": "أخطاء SQL مع مسارات إدارة مكشوفة تشير لخطر حقن",
        "detail_en": "SQL error messages in page source combined with accessible admin panels strongly suggest SQL injection vulnerability and direct access to backend management.",
        "detail_ar": "رسائل خطأ SQL في مصدر الصفحة مع لوحات إدارة متاحة تشير بقوة لثغرة SQL injection ووصول مباشر لإدارة الخلفية.",
        "requires": ["sql_error_disclosure"],
        "amplifies": ["sensitive_path_exposed", "admin_login_reachable", "admin_page_reachable"],
        "severity_boost": 2,
    },
    {
        "id": "chain-redirect-phishing",
        "name_en": "Open redirect combined with cookie weaknesses enables phishing",
        "name_ar": "إعادة توجيه مفتوح مع ضعف الكوكيز يتيح التصيد",
        "detail_en": "An open redirect on a trusted domain, combined with cookies sent to external sites (no SameSite), can be used for phishing and credential harvesting.",
        "detail_ar": "إعادة توجيه مفتوح على نطاق موثوق مع إرسال الكوكيز لمواقع خارجية يمكن استخدامه للتصيد وجمع بيانات الاعتماد.",
        "requires": ["open_redirect_risk"],
        "amplifies": ["cookie_no_samesite"],
        "severity_boost": 1,
    },
]

SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
SEVERITY_NAME = {0: "info", 1: "low", 2: "medium", 3: "high", 4: "critical"}


def correlate_findings(findings: list[dict]) -> list[dict]:
    """Find correlations between findings using rule-based pattern matching.

    Returns a list of correlation insights, each with:
    - id, name (bilingual), detail (bilingual)
    - matched_findings: fingerprints of the findings that triggered this correlation
    - severity: the highest severity among matched findings, optionally boosted
    """
    kind_set = {f.get("kind", "") for f in findings}
    kind_to_findings = {}
    for f in findings:
        kind_to_findings.setdefault(f.get("kind", ""), []).append(f)

    correlations = []
    for rule in CORRELATION_RULES:
        if not all(k in kind_set for k in rule["requires"]):
            continue

        matched = []
        max_sev = 0
        for k in rule["requires"] + rule["amplifies"]:
            for f in kind_to_findings.get(k, []):
                matched.append(f["fingerprint"])
                max_sev = max(max_sev, SEVERITY_RANK.get(f.get("severity", "info"), 0))

        boosted = min(4, max_sev + rule["severity_boost"])

        correlations.append({
            "id": rule["id"],
            "text": {
                "en": {"title": rule["name_en"], "detail": rule["detail_en"]},
                "ar": {"title": rule["name_ar"], "detail": rule["detail_ar"]},
            },
            "matched_findings": matched,
            "severity": SEVERITY_NAME.get(boosted, "high"),
            "original_severity": SEVERITY_NAME.get(max_sev, "medium"),
            "boosted": boosted > max_sev,
        })

    correlations.sort(key=lambda c: -SEVERITY_RANK.get(c["severity"], 0))
    return correlations


def prioritize_findings(findings: list[dict]) -> list[dict]:
    """Re-rank findings by composite priority: severity, engine, exploitability.

    Security findings are ranked higher than performance findings at the same severity.
    Findings with correlations get a boost.
    """
    corrs = correlate_findings(findings)
    boosted_fps = set()
    for c in corrs:
        boosted_fps.update(c["matched_findings"])

    def score(f: dict) -> tuple:
        sev = SEVERITY_RANK.get(f.get("severity", "info"), 0)
        engine = (f.get("evidence") or {}).get("engine", "functional")
        engine_weight = {"security": 2, "functional": 1, "performance": 0}.get(engine, 0)
        boost = 1 if f.get("fingerprint") in boosted_fps else 0
        return (-sev, -engine_weight, -boost, f.get("kind", ""))

    ranked = sorted(findings, key=score)
    return ranked


def generate_executive_summary(findings: list[dict], correlations: list[dict]) -> dict:
    """Generate a bilingual executive summary of the scan results."""
    total = len(findings)
    by_sev = {}
    by_engine = {}
    for f in findings:
        by_sev[f.get("severity", "info")] = by_sev.get(f.get("severity", "info"), 0) + 1
        eng = (f.get("evidence") or {}).get("engine", "functional")
        by_engine[eng] = by_engine.get(eng, 0) + 1

    high = by_sev.get("high", 0)
    medium = by_sev.get("medium", 0)
    sec = by_engine.get("security", 0)
    perf = by_engine.get("performance", 0)
    chains = len(correlations)

    en_parts = [f"This scan found {total} issues"]
    if high:
        en_parts.append(f"including {high} high-severity")
    if medium:
        en_parts.append(f"{medium} medium-severity")
    en_summary = ", ".join(en_parts) + "."
    if sec:
        en_summary += f" {sec} security findings detected."
    if perf:
        en_summary += f" {perf} performance issues identified."
    if chains:
        en_summary += f" {chains} finding correlations suggest combined attack vectors that increase risk."

    ar_parts = [f"وجد هذا الفحص {total} مشكلة"]
    if high:
        ar_parts.append(f"منها {high} عالية الخطورة")
    if medium:
        ar_parts.append(f"{medium} متوسطة الخطورة")
    ar_summary = "، ".join(ar_parts) + "."
    if sec:
        ar_summary += f" تم اكتشاف {sec} نتيجة أمنية."
    if perf:
        ar_summary += f" تم تحديد {perf} مشكلة في الأداء."
    if chains:
        ar_summary += f" {chains} ارتباطات بين النتائج تشير إلى متجهات هجوم مشتركة تزيد الخطر."

    return {
        "text": {"en": en_summary, "ar": ar_summary},
        "stats": {
            "total": total,
            "by_severity": by_sev,
            "by_engine": by_engine,
            "correlations": chains,
        },
    }
