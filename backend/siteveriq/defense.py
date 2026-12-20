"""Engine 06 – Auto Defense: actionable recommendations from scan findings."""

from __future__ import annotations

PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

# Maps finding kind → recommendation template.
# Each template: {id, title_en, title_ar, detail_en, detail_ar, effort, impact}
RECOMMENDATIONS: dict[str, dict] = {
    # --- Security: Headers ---
    "missing_hsts": {
        "id": "rec-hsts",
        "title_en": "Enable HSTS (HTTP Strict Transport Security)",
        "title_ar": "تفعيل HSTS (أمان النقل الصارم)",
        "detail_en": "Add the Strict-Transport-Security header with a max-age of at least 31536000 seconds. This prevents downgrade attacks and cookie hijacking.",
        "detail_ar": "أضف ترويسة Strict-Transport-Security بحد أدنى 31536000 ثانية. هذا يمنع هجمات تخفيض البروتوكول وسرقة الكوكيز.",
        "effort": "quick",
        "impact": "high",
    },
    "missing_csp": {
        "id": "rec-csp",
        "title_en": "Implement Content Security Policy",
        "title_ar": "تطبيق سياسة أمان المحتوى",
        "detail_en": "Add a Content-Security-Policy header that restricts script sources. Start with a report-only policy, then enforce it once validated.",
        "detail_ar": "أضف ترويسة Content-Security-Policy لتقييد مصادر السكربتات. ابدأ بوضع التقارير فقط ثم فعّل الحماية بعد التحقق.",
        "effort": "moderate",
        "impact": "high",
    },
    "missing_xcto": {
        "id": "rec-xcto",
        "title_en": "Add X-Content-Type-Options: nosniff",
        "title_ar": "أضف X-Content-Type-Options: nosniff",
        "detail_en": "Prevents browsers from MIME-sniffing a response away from the declared content type.",
        "detail_ar": "يمنع المتصفحات من تخمين نوع المحتوى بدلاً من استخدام النوع المعلن.",
        "effort": "quick",
        "impact": "medium",
    },
    "missing_xfo": {
        "id": "rec-xframe",
        "title_en": "Add X-Frame-Options header",
        "title_ar": "أضف ترويسة X-Frame-Options",
        "detail_en": "Set X-Frame-Options to DENY or SAMEORIGIN to prevent clickjacking attacks.",
        "detail_ar": "اضبط X-Frame-Options على DENY أو SAMEORIGIN لمنع هجمات الإطارات.",
        "effort": "quick",
        "impact": "high",
    },
    "missing_referrer_policy": {
        "id": "rec-refpol",
        "title_en": "Set a Referrer-Policy header",
        "title_ar": "اضبط ترويسة Referrer-Policy",
        "detail_en": "Use 'strict-origin-when-cross-origin' or stricter to prevent URL leakage.",
        "detail_ar": "استخدم 'strict-origin-when-cross-origin' أو أكثر صرامة لمنع تسريب العناوين.",
        "effort": "quick",
        "impact": "medium",
    },
    "missing_permissions_policy": {
        "id": "rec-permpol",
        "title_en": "Add Permissions-Policy header",
        "title_ar": "أضف ترويسة Permissions-Policy",
        "detail_en": "Restrict browser features (camera, microphone, geolocation) to only the origins that need them.",
        "detail_ar": "قيّد ميزات المتصفح (الكاميرا، الميكروفون، الموقع) للأصول المسموح بها فقط.",
        "effort": "quick",
        "impact": "medium",
    },
    # --- Security: Cookies ---
    "cookie_no_secure": {
        "id": "rec-cookie-secure",
        "title_en": "Set Secure flag on all cookies",
        "title_ar": "اضبط علامة Secure على كل الكوكيز",
        "detail_en": "Cookies without the Secure flag are transmitted over unencrypted connections, allowing interception.",
        "detail_ar": "الكوكيز بدون علامة Secure تُرسل عبر اتصالات غير مشفرة مما يسمح باعتراضها.",
        "effort": "quick",
        "impact": "high",
    },
    "cookie_no_httponly": {
        "id": "rec-cookie-httponly",
        "title_en": "Set HttpOnly flag on session cookies",
        "title_ar": "اضبط علامة HttpOnly على كوكيز الجلسة",
        "detail_en": "HttpOnly prevents JavaScript from reading the cookie, mitigating XSS-based session theft.",
        "detail_ar": "علامة HttpOnly تمنع JavaScript من قراءة الكوكي، مما يخفف من سرقة الجلسة عبر XSS.",
        "effort": "quick",
        "impact": "high",
    },
    "cookie_no_samesite": {
        "id": "rec-cookie-samesite",
        "title_en": "Set SameSite attribute on cookies",
        "title_ar": "اضبط خاصية SameSite على الكوكيز",
        "detail_en": "Use SameSite=Lax or Strict to defend against CSRF attacks.",
        "detail_ar": "استخدم SameSite=Lax أو Strict للحماية من هجمات CSRF.",
        "effort": "quick",
        "impact": "high",
    },
    # --- Security: TLS ---
    "cert_expiring_soon": {
        "id": "rec-tls-renew",
        "title_en": "Renew TLS certificate before expiry",
        "title_ar": "جدّد شهادة TLS قبل انتهاء صلاحيتها",
        "detail_en": "An expired certificate causes browser warnings and blocks users. Set up automatic renewal via Let's Encrypt or your CA.",
        "detail_ar": "الشهادة المنتهية تسبب تحذيرات المتصفح وتمنع المستخدمين. فعّل التجديد التلقائي عبر Let's Encrypt.",
        "effort": "moderate",
        "impact": "high",
    },
    # --- Security: Mixed content ---
    "mixed_content": {
        "id": "rec-mixed",
        "title_en": "Fix mixed content (HTTP resources on HTTPS page)",
        "title_ar": "أصلح المحتوى المختلط (موارد HTTP على صفحة HTTPS)",
        "detail_en": "Replace http:// URLs with https:// or protocol-relative URLs to prevent content being blocked or intercepted.",
        "detail_ar": "استبدل عناوين http:// بـ https:// لمنع حظر المحتوى أو اعتراضه.",
        "effort": "moderate",
        "impact": "high",
    },
    # --- Security: Exposure ---
    "sensitive_path_exposed": {
        "id": "rec-sensitive-path",
        "title_en": "Block access to sensitive paths",
        "title_ar": "امنع الوصول إلى المسارات الحساسة",
        "detail_en": "Return 403/404 for admin panels, backup files, and configuration endpoints. Use web server rules or middleware.",
        "detail_ar": "أعد 403/404 للوحات الإدارة وملفات النسخ الاحتياطي ونقاط الإعداد. استخدم قواعد خادم الويب.",
        "effort": "quick",
        "impact": "high",
    },
    "secret_in_source": {
        "id": "rec-source-secret",
        "title_en": "Remove secrets from page source",
        "title_ar": "أزل الأسرار من مصدر الصفحة",
        "detail_en": "API keys, tokens, and credentials in HTML source are visible to anyone. Move them server-side.",
        "detail_ar": "مفاتيح API والرموز وبيانات الاعتماد في مصدر HTML مرئية للجميع. انقلها إلى جانب الخادم.",
        "effort": "moderate",
        "impact": "high",
    },
    # --- Security: Forms ---
    "form_no_csrf": {
        "id": "rec-csrf",
        "title_en": "Add CSRF protection to forms",
        "title_ar": "أضف حماية CSRF للنماذج",
        "detail_en": "Include a CSRF token in every state-changing form to prevent cross-site request forgery.",
        "detail_ar": "أضف رمز CSRF في كل نموذج يغيّر الحالة لمنع تزوير الطلبات.",
        "effort": "moderate",
        "impact": "high",
    },
    "password_autocomplete": {
        "id": "rec-autocomplete",
        "title_en": "Set autocomplete attribute on password fields",
        "title_ar": "اضبط خاصية autocomplete على حقول كلمة المرور",
        "detail_en": "Use autocomplete='current-password' or 'new-password' to help password managers.",
        "detail_ar": "استخدم autocomplete='current-password' أو 'new-password' لمساعدة مديري كلمات المرور.",
        "effort": "quick",
        "impact": "low",
    },
    # --- Performance ---
    "lcp_slow": {
        "id": "rec-lcp",
        "title_en": "Optimize Largest Contentful Paint (LCP)",
        "title_ar": "حسّن أكبر رسم للمحتوى (LCP)",
        "detail_en": "Preload the LCP image, use responsive formats (WebP/AVIF), and ensure the server responds quickly. Target under 2.5 seconds.",
        "detail_ar": "حمّل صورة LCP مسبقاً، استخدم صيغ متجاوبة (WebP/AVIF)، وتأكد من سرعة استجابة الخادم. الهدف أقل من 2.5 ثانية.",
        "effort": "moderate",
        "impact": "high",
    },
    "cls_high": {
        "id": "rec-cls",
        "title_en": "Reduce Cumulative Layout Shift (CLS)",
        "title_ar": "قلّل التحول التراكمي في التخطيط (CLS)",
        "detail_en": "Set explicit width/height on images and embeds. Avoid inserting content above the fold after load.",
        "detail_ar": "حدد عرض وارتفاع واضحين للصور والإطارات. تجنب إدراج محتوى فوق الطي بعد التحميل.",
        "effort": "moderate",
        "impact": "high",
    },
    "image_unoptimized": {
        "id": "rec-images",
        "title_en": "Optimize images",
        "title_ar": "حسّن الصور",
        "detail_en": "Use modern formats (WebP/AVIF), serve responsive sizes, and lazy-load below-the-fold images.",
        "detail_ar": "استخدم صيغ حديثة (WebP/AVIF)، قدّم أحجام متجاوبة، وحمّل الصور أسفل الطي بالتحميل الكسول.",
        "effort": "moderate",
        "impact": "medium",
    },
    "resource_large": {
        "id": "rec-resources",
        "title_en": "Reduce large resource sizes",
        "title_ar": "قلّل حجم الموارد الكبيرة",
        "detail_en": "Minify CSS/JS, enable Brotli/gzip compression, and split bundles to defer non-critical code.",
        "detail_ar": "صغّر CSS/JS، فعّل ضغط Brotli/gzip، وقسّم الحزم لتأجيل الكود غير الضروري.",
        "effort": "moderate",
        "impact": "medium",
    },
    "dom_too_deep": {
        "id": "rec-dom",
        "title_en": "Simplify DOM structure",
        "title_ar": "بسّط بنية DOM",
        "detail_en": "Reduce nesting depth and total DOM elements. Deep trees slow rendering and increase memory usage.",
        "detail_ar": "قلّل عمق التداخل وإجمالي عناصر DOM. الأشجار العميقة تبطئ العرض وتزيد استخدام الذاكرة.",
        "effort": "significant",
        "impact": "medium",
    },
    # --- robots.txt / Sitemap ---
    "robots_sensitive_paths": {
        "id": "rec-robots",
        "title_en": "Restrict access to sensitive paths",
        "title_ar": "تقييد الوصول للمسارات الحساسة",
        "detail_en": "robots.txt reveals internal paths. Use authentication and server-level access controls instead of relying on robots.txt to hide sensitive resources.",
        "detail_ar": "ملف robots.txt يكشف مسارات داخلية. استخدم المصادقة وضوابط الوصول على مستوى الخادم بدلاً من الاعتماد على robots.txt لإخفاء الموارد الحساسة.",
        "effort": "moderate",
        "impact": "high",
    },
    "sitemap_sensitive_urls": {
        "id": "rec-sitemap",
        "title_en": "Remove sensitive URLs from sitemap",
        "title_ar": "أزل العناوين الحساسة من خريطة الموقع",
        "detail_en": "The sitemap lists URLs that appear to be internal or administrative. Remove them and add authentication to those endpoints.",
        "detail_ar": "خريطة الموقع تعرض عناوين تبدو داخلية أو إدارية. أزلها وأضف مصادقة لتلك النقاط.",
        "effort": "quick",
        "impact": "medium",
    },
    "sensitive_path_exposed": {
        "id": "rec-exposed-paths",
        "title_en": "Block access to exposed sensitive files",
        "title_ar": "حجب الوصول للملفات الحساسة المكشوفة",
        "detail_en": "Sensitive files or admin panels are publicly accessible. Block access via web server rules (deny from all) or move them behind authentication.",
        "detail_ar": "الملفات الحساسة أو لوحات الإدارة متاحة للعامة. احجب الوصول عبر قواعد خادم الويب أو ضعها خلف المصادقة.",
        "effort": "quick",
        "impact": "high",
    },
    # --- Phase 2: CSP depth ---
    "csp_no_default_src": {
        "id": "rec-csp-default",
        "title_en": "Add CSP default-src directive",
        "title_ar": "أضف توجيه default-src في CSP",
        "detail_en": "Add default-src 'self' as a baseline. This ensures all resource types not covered by specific directives fall back to same-origin.",
        "detail_ar": "أضف default-src 'self' كخط أساس لضمان أن كل أنواع الموارد غير المحددة ترجع لنفس الأصل.",
        "effort": "quick",
        "impact": "high",
    },
    "csp_permissive_script_src": {
        "id": "rec-csp-scripts",
        "title_en": "Tighten CSP script-src",
        "title_ar": "شدّد CSP script-src",
        "detail_en": "Replace wildcard or data: sources in script-src with specific origins and nonce-based loading.",
        "detail_ar": "استبدل المصادر العامة في script-src بأصول محددة وتحميل قائم على nonce.",
        "effort": "moderate",
        "impact": "high",
    },
    # --- Phase 2: CORS ---
    "cors_wildcard_credentials": {
        "id": "rec-cors-fix",
        "title_en": "Fix CORS credential configuration",
        "title_ar": "أصلح تكوين بيانات اعتماد CORS",
        "detail_en": "Never combine Access-Control-Allow-Origin: * with credentials. Use an explicit allowlist.",
        "detail_ar": "لا تجمع Access-Control-Allow-Origin: * مع بيانات الاعتماد. استخدم قائمة مسموح بها.",
        "effort": "quick",
        "impact": "high",
    },
    "cors_null_origin": {
        "id": "rec-cors-null",
        "title_en": "Block null origin with credentials",
        "title_ar": "امنع أصل null مع بيانات الاعتماد",
        "detail_en": "The null origin is forgeable. Remove it from allowed origins when credentials are enabled.",
        "detail_ar": "أصل null قابل للتزوير. أزله من الأصول المسموح بها عند تفعيل بيانات الاعتماد.",
        "effort": "quick",
        "impact": "high",
    },
    # --- Phase 2: SRI ---
    "missing_sri": {
        "id": "rec-sri",
        "title_en": "Add Subresource Integrity to external resources",
        "title_ar": "أضف تحقق سلامة الموارد الفرعية",
        "detail_en": "Add integrity attributes to third-party scripts and stylesheets. Generate hashes with: shasum -b -a 384 file.js | xxd -r -p | base64.",
        "detail_ar": "أضف سمات integrity للسكريبتات وملفات الأنماط الخارجية.",
        "effort": "quick",
        "impact": "medium",
    },
    # --- Phase 2: Error disclosure ---
    "sql_error_disclosure": {
        "id": "rec-error-pages",
        "title_en": "Use custom error pages in production",
        "title_ar": "استخدم صفحات خطأ مخصصة في الإنتاج",
        "detail_en": "Database errors and stack traces leak internal details. Configure the application to show generic error pages and log details server-side.",
        "detail_ar": "أخطاء قاعدة البيانات وتتبع المكدس تسرب تفاصيل داخلية. اعرض صفحات خطأ عامة وسجّل التفاصيل على الخادم.",
        "effort": "quick",
        "impact": "high",
    },
    "stack_trace_disclosure": {
        "id": "rec-debug-mode",
        "title_en": "Disable debug mode in production",
        "title_ar": "عطّل وضع التصحيح في الإنتاج",
        "detail_en": "Stack traces expose file paths and library versions. Set DEBUG=false and configure proper error handlers.",
        "detail_ar": "تتبع المكدس يكشف مسارات الملفات وإصدارات المكتبات. اضبط DEBUG=false واعدّ معالجات الأخطاء.",
        "effort": "quick",
        "impact": "medium",
    },
    # --- Phase 2: Open redirect ---
    "open_redirect_risk": {
        "id": "rec-redirect-validation",
        "title_en": "Validate redirect targets",
        "title_ar": "تحقق من أهداف إعادة التوجيه",
        "detail_en": "Validate all redirect parameters against an allowlist of internal paths. Never redirect to user-supplied external URLs without verification.",
        "detail_ar": "تحقق من كل معاملات إعادة التوجيه ضد قائمة مسموح بها. لا تعد التوجيه لعناوين خارجية.",
        "effort": "moderate",
        "impact": "medium",
    },
}


# Kinds that the engines report, mapped to the template that covers them.
ALIASES = {
    "slow_lcp": "lcp_slow", "high_cls": "cls_high", "layout_shift": "cls_high", "deep_dom": "dom_too_deep",
    "large_dom": "dom_too_deep", "images_oversized": "image_unoptimized", "image_oversized": "image_unoptimized",
    "images_not_lazy": "image_unoptimized", "heavy_page": "resource_large", "render_blocking_resources": "resource_large",
    "weak_hsts": "missing_hsts", "csp_unsafe_inline": "csp_permissive_script_src",
    "csp_unsafe_eval": "csp_permissive_script_src", "cert_expired": "cert_expiring_soon",
    "cert_expiring": "cert_expiring_soon",
}


def generate_recommendations(findings: list[dict]) -> list[dict]:
    """Generate defense recommendations from a list of findings.

    Returns a deduplicated, priority-sorted list of recommendations.
    Each recommendation includes bilingual title/detail and effort/impact.
    """
    seen: set[str] = set()
    recs: list[dict] = []

    for f in findings:
        kind = f.get("kind", "")
        tmpl = RECOMMENDATIONS.get(ALIASES.get(kind, kind))
        if not tmpl or tmpl["id"] in seen:
            continue
        seen.add(tmpl["id"])

        severity = f.get("severity", "low")
        priority = PRIORITY_ORDER.get(severity, 3)

        recs.append({
            "id": tmpl["id"],
            "priority": priority,
            "severity": severity,
            "effort": tmpl["effort"],
            "impact": tmpl["impact"],
            "text": {
                "en": {"title": tmpl["title_en"], "detail": tmpl["detail_en"]},
                "ar": {"title": tmpl["title_ar"], "detail": tmpl["detail_ar"]},
            },
            "finding_kind": kind,
        })

    recs.sort(key=lambda r: (r["priority"], {"quick": 0, "moderate": 1, "significant": 2}.get(r["effort"], 2)))
    return recs
