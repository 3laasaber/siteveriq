"""Engine 07 – AI Security Assistant: the owl chatbot that explains findings.

Works in two modes:
1. Template-based (always available): pre-written explanations for known finding kinds.
2. AI-enhanced (when provider configured): free-form Q&A about security topics.
"""

from __future__ import annotations

TEMPLATES: dict[str, dict] = {
    "explain": {
        "en": "Here is what this finding means:\n\n**{title}**: {detail}\n\n**Why it matters**: {why}\n\n**How to fix it**: {fix}",
        "ar": "إليك ما تعنيه هذه النتيجة:\n\n**{title}**: {detail}\n\n**لماذا هي مهمة**: {why}\n\n**كيف تصلحها**: {fix}",
    },
    "summary": {
        "en": "Your scan found {total} issues: {high} high, {medium} medium, {low} low severity. Focus on the high-severity items first — they represent the greatest risk to your site.",
        "ar": "وجد فحصك {total} مشكلة: {high} عالية، {medium} متوسطة، {low} منخفضة الخطورة. ركّز على العناصر عالية الخطورة أولاً — فهي تمثل أكبر خطر على موقعك.",
    },
    "what-is": {
        "missing-hsts": {
            "en": "HSTS (HTTP Strict Transport Security) tells browsers to always use HTTPS. Without it, attackers can intercept the first HTTP request and redirect users to a fake site.",
            "ar": "HSTS يخبر المتصفحات باستخدام HTTPS دائماً. بدونه، يمكن للمهاجمين اعتراض أول طلب HTTP وإعادة توجيه المستخدمين إلى موقع مزيف.",
        },
        "missing-csp": {
            "en": "CSP (Content Security Policy) controls which scripts can run on your page. Without it, any injected script (XSS) has full access to your users' data.",
            "ar": "CSP (سياسة أمان المحتوى) تتحكم في السكربتات التي يمكن تشغيلها على صفحتك. بدونها، أي سكربت مُحقن (XSS) له وصول كامل لبيانات مستخدميك.",
        },
        "cookie-no-secure": {
            "en": "The Secure flag on a cookie ensures it is only sent over HTTPS. Without it, the cookie (possibly a session token) can be intercepted on public Wi-Fi.",
            "ar": "علامة Secure على الكوكي تضمن إرسالها فقط عبر HTTPS. بدونها، يمكن اعتراض الكوكي (ربما رمز جلسة) على شبكات Wi-Fi العامة.",
        },
        "lcp-slow": {
            "en": "LCP (Largest Contentful Paint) measures when the main content appears. A slow LCP means users wait too long to see your page, hurting engagement and SEO.",
            "ar": "LCP (أكبر رسم للمحتوى) يقيس متى يظهر المحتوى الرئيسي. LCP بطيء يعني انتظار المستخدمين طويلاً لرؤية صفحتك، مما يضر بالتفاعل وSEO.",
        },
    },
    "fallback": {
        "en": "I can help explain your scan findings. Try asking:\n- \"What does this finding mean?\"\n- \"How do I fix {kind}?\"\n- \"Give me a summary of my scan\"\n- \"What is HSTS?\"",
        "ar": "يمكنني مساعدتك في شرح نتائج فحصك. جرّب:\n- \"ماذا تعني هذه النتيجة؟\"\n- \"كيف أصلح {kind}؟\"\n- \"أعطني ملخص فحصي\"\n- \"ما هو HSTS؟\"",
    },
}


def answer_question(question: str, context: dict, lang: str = "en") -> dict:
    """Answer a security question using template matching.

    Args:
        question: The user's question text.
        context: Dict with optional keys: findings, run, finding (single finding to explain).
        lang: "en" or "ar".

    Returns:
        {"answer": str, "source": "template"|"ai", "confidence": float}
    """
    q = question.lower().strip()
    l = "ar" if lang == "ar" else "en"

    if context.get("finding"):
        f = context["finding"]
        text = f.get("text", {}).get(l, f.get("text", {}).get("en", {}))
        tmpl = TEMPLATES["explain"][l]
        answer = tmpl.format(
            title=text.get("title", f.get("title", "")),
            detail=text.get("detail", f.get("detail", "")),
            why=text.get("why", "This affects your site's security posture." if l == "en" else "هذا يؤثر على الوضع الأمني لموقعك."),
            fix=text.get("fix", "See the recommendation for this finding." if l == "en" else "انظر التوصية لهذه النتيجة."),
        )
        return {"answer": answer, "source": "template", "confidence": 0.95}

    if any(w in q for w in ["summary", "ملخص", "overview", "نظرة"]):
        findings = context.get("findings", [])
        by_sev = {}
        for f in findings:
            by_sev[f.get("severity", "info")] = by_sev.get(f.get("severity", "info"), 0) + 1
        tmpl = TEMPLATES["summary"][l]
        answer = tmpl.format(
            total=len(findings),
            high=by_sev.get("high", 0),
            medium=by_sev.get("medium", 0),
            low=by_sev.get("low", 0),
        )
        return {"answer": answer, "source": "template", "confidence": 0.9}

    if any(w in q for w in ["what is", "what are", "ما هو", "ما هي", "explain", "اشرح"]):
        for kind, texts in TEMPLATES["what-is"].items():
            if kind.replace("-", " ") in q or kind in q:
                return {"answer": texts[l], "source": "template", "confidence": 0.9}

    fallback = TEMPLATES["fallback"][l]
    kind_example = "missing-hsts"
    if context.get("findings"):
        kind_example = context["findings"][0].get("kind", kind_example)
    return {"answer": fallback.format(kind=kind_example), "source": "template", "confidence": 0.3}
