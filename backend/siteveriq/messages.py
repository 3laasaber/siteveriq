"""Finding text in English and Arabic, rendered from structured parameters.

The checks store `msg` (a key below) and `params` with every finding; the English title/detail
stored on the finding are rendered from the same templates, so the languages cannot drift apart.
Raw page data (error messages, URLs, field names) is passed through untranslated.
"""

from __future__ import annotations

import string
from urllib.parse import urlsplit

from .fixes import advice

MESSAGES: dict[str, dict[str, tuple[str, str]]] = {
    "business_logic_line_total": {
        "en": ("Line total does not equal unit price × quantity",
               "Row '{row}': {unit} × {qty} = {expected}, but the page shows {line}."),
        "ar": ("إجمالي السطر لا يساوي سعر الوحدة × الكمية",
               "الصف '{row}': ‏{unit} × {qty} = {expected}، لكن الصفحة تعرض {line}."),
    },
    "business_logic_subtotal": {
        "en": ("Cart subtotal does not equal the sum of line totals",
               "Sum of {count} line totals is {sum}, but '{label}' shows {value}."),
        "ar": ("المجموع الفرعي للسلة لا يساوي مجموع إجماليات الأسطر",
               "مجموع {count} من إجماليات الأسطر هو {sum}، لكن '{label}' يعرض {value}."),
    },
    "http_5xx": {
        "en": ("Server error HTTP {status}", "{path} returned HTTP {status}."),
        "ar": ("خطأ في الخادم HTTP {status}", "أعادت {path} الرمز HTTP {status}."),
    },
    "http_4xx_page": {
        "en": ("Page returned HTTP {status}", "{path} returned HTTP {status}."),
        "ar": ("أعادت الصفحة HTTP {status}", "أعادت {path} الرمز HTTP {status}."),
    },
    "js_error": {
        "en": ("Uncaught JavaScript error", "{message}"),
        "ar": ("خطأ JavaScript غير مُعالَج", "{message}"),
    },
    "console_error": {
        "en": ("Console error", "{message}"),
        "ar": ("خطأ في وحدة التحكم", "{message}"),
    },
    "broken_resource": {
        "en": ("Resource failed with HTTP {status}", "{type} {resource} returned HTTP {status} on {page}."),
        "ar": ("فشل تحميل مورد برمز HTTP {status}", "المورد {type} ‏{resource} أعاد HTTP {status} في {page}."),
    },
    "egress_blocked": {
        "en": ("Out-of-scope request blocked",
               "{type} request to {host} was blocked by scope enforcement ({layer})."),
        "ar": ("حُظر طلب خارج النطاق", "حُظر طلب {type} إلى {host} بواسطة ضبط النطاق ({layer})."),
    },
    "a11y_lang": {
        "en": ("Page has no lang attribute", "WCAG 3.1.1: <html> should declare the page language."),
        "ar": ("الصفحة بلا سمة lang", "WCAG 3.1.1: يجب أن يحدد العنصر <html> لغة الصفحة."),
    },
    "a11y_title": {
        "en": ("Page has no title", "WCAG 2.4.2: page needs a title."),
        "ar": ("الصفحة بلا عنوان", "WCAG 2.4.2: تحتاج الصفحة إلى عنوان."),
    },
    "a11y_img_alt": {
        "en": ("Image has no alt attribute", "WCAG 1.1.1: image {src} has no alt text."),
        "ar": ("صورة بلا سمة alt", "WCAG 1.1.1: الصورة {src} بلا نص بديل."),
    },
    "a11y_field_label": {
        "en": ("Form field has no accessible label", "WCAG 1.3.1/4.1.2: field '{field}' has no label."),
        "ar": ("حقل نموذج بلا تسمية قابلة للوصول", "WCAG 1.3.1/4.1.2: الحقل '{field}' بلا تسمية."),
    },
    "a11y_field_label.placeholder": {
        "en": ("Form field has no accessible label",
               "WCAG 1.3.1/4.1.2: field '{field}' has no label (placeholder '{placeholder}' is not a label)."),
        "ar": ("حقل نموذج بلا تسمية قابلة للوصول",
               "WCAG 1.3.1/4.1.2: الحقل '{field}' بلا تسمية (النص التوضيحي '{placeholder}' ليس تسمية)."),
    },
    "a11y_unnamed_control": {
        "en": ("Interactive control has no accessible name", "WCAG 4.1.2: <{tag}> {selector} has no accessible name."),
        "ar": ("عنصر تفاعلي بلا اسم قابل للوصول", "WCAG 4.1.2: العنصر <{tag}> ‏{selector} بلا اسم قابل للوصول."),
    },
    "i18n_rtl": {
        "en": ("Arabic page is not right-to-left", "lang is Arabic but dir is not rtl."),
        "ar": ("صفحة عربية ليست من اليمين إلى اليسار", "اللغة عربية لكن الاتجاه dir ليس rtl."),
    },
    "form_submit_error.i18n": {
        "en": ("Form crashes on Arabic / non-ASCII input", "Submitting {form} ({variant}) returned HTTP {status}."),
        "ar": ("النموذج ينهار عند إدخال نص عربي / غير ASCII", "إرسال {form} ‏({variant}) أعاد HTTP {status}."),
    },
    "form_submit_error.missing": {
        "en": ("Form crashes when a field is left empty", "Submitting {form} ({variant}) returned HTTP {status}."),
        "ar": ("النموذج ينهار عند ترك حقل فارغًا", "إرسال {form} ‏({variant}) أعاد HTTP {status}."),
    },
    "form_submit_error": {
        "en": ("Form submission causes a server error", "Submitting {form} ({variant}) returned HTTP {status}."),
        "ar": ("إرسال النموذج يسبب خطأ في الخادم", "إرسال {form} ‏({variant}) أعاد HTTP {status}."),
    },
    "form_required_not_enforced": {
        "en": ("Required field '{label}' is not enforced",
               "The field is marked required but the form was accepted with it empty (HTTP {status}, no error shown)."),
        "ar": ("الحقل الإلزامي '{label}' غير مُطبَّق",
               "الحقل مُعلَّم كإلزامي لكن النموذج قُبل وهو فارغ (HTTP {status}، دون عرض أي خطأ)."),
    },
    "broken_link": {
        "en": ("Broken link (HTTP {status})", "Link to {path} returns HTTP {status}."),
        "ar": ("رابط معطّل (HTTP {status})", "الرابط إلى {path} يعيد HTTP {status}."),
    },
    "a11y_rule": {
        "en": ("{name}", "WCAG {wcag}, axe rule {rule}: {selector}. {count} place(s) on this page."),
        "ar": ("{name}", "WCAG {wcag}، قاعدة axe ‏{rule}: ‏{selector}. عدد المواضع في الصفحة: {count}."),
    },
    "a11y_focus_hidden": {
        "en": ("The keyboard focus cannot be seen",
               "WCAG 2.4.7: “{name}” looks exactly the same with and without the focus. {count} of {checked} controls tried on this page."),
        "ar": ("لا يظهر مكان التركيز عند استخدام لوحة المفاتيح",
               "WCAG 2.4.7: شكل «{name}» لا يتغير إطلاقًا عند وصول التركيز إليه. عدد العناصر المصابة {count} من {checked} جُرّبت في هذه الصفحة."),
    },
    "a11y_keyboard_trap": {
        "en": ("The Tab key gets stuck",
               "WCAG 2.1.2: from “{name}” neither Tab nor Escape goes on. {left} control(s) after it cannot be reached, the next is “{next}”."),
        "ar": ("مفتاح Tab يعلق في مكانه",
               "WCAG 2.1.2: من «{name}» لا يمكن المتابعة بمفتاح Tab ولا Escape. عدد العناصر التي لا يمكن الوصول إليها بعده {left}، وأولها «{next}»."),
    },
    "a11y_mouse_only": {
        "en": ("Something works only with a mouse",
               "WCAG 2.1.1: “{name}” answers a click, but the keyboard cannot reach it. {count} such element(s) on this page."),
        "ar": ("عنصر لا يعمل إلا بالفأرة",
               "WCAG 2.1.1: «{name}» يستجيب للضغط لكن لوحة المفاتيح لا تصل إليه. عدد هذه العناصر في الصفحة: {count}."),
    },
    "a11y_contrast": {
        "en": ("Text is too faint to read comfortably",
               "WCAG 1.4.3: “{text}” is {fg} on {bg}: contrast {ratio}:1, at least {need}:1 is needed. {count} place(s) on this page."),
        "ar": ("نص باهت وصعب القراءة",
               "WCAG 1.4.3: «{text}» بلون {fg} على {bg}: التباين {ratio}:1 والمطلوب {need}:1 على الأقل. عدد المواضع في الصفحة: {count}."),
    },
    "content_leak": {
        "en": ("Raw code is visible to visitors", "The page shows “{text}” as text."),
        "ar": ("كود خام ظاهر للزوار", "الصفحة تعرض «{text}» كنص."),
    },
    "content_placeholder": {
        "en": ("Filler text was left on the page", "“{text}”"),
        "ar": ("نص تجريبي متروك في الصفحة", "«{text}»"),
    },
    "image_unreadable": {
        "en": ("Picture cannot be displayed", "{src} was delivered, but the browser could not read it as a picture."),
        "ar": ("صورة لا يمكن عرضها", "وصل الملف {src} لكن المتصفح لم يستطع قراءته كصورة."),
    },
    "image_oversized": {
        "en": ("Picture is much larger than needed", "{src} weighs {kb} KB at {natural} pixels but is shown at {shown}."),
        "ar": ("صورة أكبر بكثير من اللازم", "{src} حجمها {kb} كيلوبايت بمقاس {natural} لكنها تُعرض بمقاس {shown}."),
    },
    "dead_anchor": {
        "en": ("Link to a section that does not exist", "The link points to {target}, and the page has no such section."),
        "ar": ("رابط لقسم غير موجود", "الرابط يشير إلى {target} ولا يوجد قسم بهذا الاسم في الصفحة."),
    },
    "mobile_viewport": {
        "en": ("Page is not set up for phones", "There is no viewport tag, so phones show the desktop layout in miniature."),
        "ar": ("الصفحة غير مهيأة للموبايل", "لا يوجد وسم viewport، فيعرض الموبايل نسخة الكمبيوتر مصغّرة."),
    },
    "mobile_zoom_blocked": {
        "en": ("Zooming is blocked on phones", "WCAG 1.4.4: the viewport tag says “{value}”."),
        "ar": ("التكبير ممنوع على الموبايل", "WCAG 1.4.4: وسم viewport قيمته «{value}»."),
    },
    "mobile_overflow": {
        "en": ("Page is wider than a phone screen",
               "At {width} pixels wide, the page runs {px} pixels past the edge. The marked <{tag}> reaches furthest."),
        "ar": ("الصفحة أعرض من شاشة الموبايل",
               "بعرض {width} بكسل، تتجاوز الصفحة الحافة بمقدار {px} بكسل. العنصر المحدد <{tag}> هو الأبعد."),
    },
    "tablet_overflow": {
        "en": ("Page is wider than a tablet screen",
               "At {width} pixels wide, the page runs {px} pixels past the edge, but on a phone it fits. The marked <{tag}> reaches furthest."),
        "ar": ("الصفحة أعرض من شاشة التابلت",
               "بعرض {width} بكسل، تتجاوز الصفحة الحافة بمقدار {px} بكسل، مع أنها تناسب الموبايل. العنصر المحدد <{tag}> هو الأبعد."),
    },
    "text_overlap": {
        "en": ("Two texts are printed over each other",
               "“{text}” and “{other}” cover each other in a window {width} pixels wide. Seen at {widths} of 3 widths tried."),
        "ar": ("نصان مكتوبان فوق بعضهما",
               "«{text}» و«{other}» يغطي كل منهما الآخر في نافذة عرضها {width} بكسل. ظهر ذلك في {widths} من 3 مقاسات جُرّبت."),
    },
    "control_cut": {
        "en": ("A button is cut off by the edge of the window",
               "{px} of the {of} pixels of “{text}” are outside a window {width} pixels wide, and the page cannot be scrolled there. Seen at {widths} of 3 widths tried."),
        "ar": ("زر مقطوع عند حافة الشاشة",
               "{px} من {of} بكسل من «{text}» خارج نافذة عرضها {width} بكسل، ولا يمكن التمرير إليها. ظهر ذلك في {widths} من 3 مقاسات جُرّبت."),
    },
    "text_cut": {
        "en": ("A text is cut off", "{px} pixels of “{text}” are hidden in a window {width} pixels wide. Seen at {widths} of 3 widths tried."),
        "ar": ("نص مقطوع", "{px} بكسل من «{text}» مخفية في نافذة عرضها {width} بكسل. ظهر ذلك في {widths} من 3 مقاسات جُرّبت."),
    },
    "insecure_form": {
        "en": ("Form sends data without encryption", "The form on this secure page sends to {action}."),
        "ar": ("نموذج يرسل البيانات دون تشفير", "النموذج في هذه الصفحة الآمنة يرسل إلى {action}."),
    },
    "insecure_password": {
        "en": ("Password field on a page without HTTPS", "{path} asks for a password over http://."),
        "ar": ("حقل كلمة مرور في صفحة بلا HTTPS", "{path} تطلب كلمة مرور عبر http://."),
    },
    "slow_lcp": {
        "en": ("Main content appears late",
               "It took {seconds} s in our single test load; above {limit} s counts as poor. Your visitors' times will differ."),
        "ar": ("المحتوى الأساسي يظهر متأخرًا",
               "استغرق {seconds} ثانية في تحميل تجريبي واحد عندنا؛ وأكثر من {limit} ثانية يُعد ضعيفًا. أوقات زوارك ستختلف."),
    },
    "layout_shift": {
        "en": ("Content jumps around while loading", "Layout shift {cls} in our single test load; above {limit} counts as poor."),
        "ar": ("المحتوى يقفز أثناء التحميل", "مقدار الإزاحة {cls} في تحميل تجريبي واحد عندنا؛ وأكثر من {limit} يُعد ضعيفًا."),
    },
    "heavy_page": {
        "en": ("Page is heavy to download", "{mb} MB in {requests} requests, without the third-party files we do not load."),
        "ar": ("الصفحة ثقيلة في التحميل", "{mb} ميجابايت في {requests} طلبًا، دون الملفات الخارجية التي لا نحمّلها."),
    },
    "seo_noindex": {
        "en": ("Home page is hidden from search engines", "The robots tag contains noindex."),
        "ar": ("الصفحة الرئيسية مخفية عن محركات البحث", "وسم robots يحتوي على noindex."),
    },
    "seo_description": {
        "en": ("No description for search engines", "First seen on {path}. The number of occurrences is the number of pages."),
        "ar": ("لا يوجد وصف لمحركات البحث", "ظهر أولًا في {path}، وعدد مرات التكرار هو عدد الصفحات."),
    },
    "seo_title_duplicate": {
        "en": ('Different pages share one title',
               '{count} pages are called "{text}": {paths}.'),
        "ar": ('صفحات مختلفة لها العنوان نفسه',
               '{count} صفحات عنوانها «{text}»: {paths}.'),
    },
    "seo_description_duplicate": {
        "en": ('Different pages share one search description',
               '{count} pages use "{text}": {paths}.'),
        "ar": ('صفحات مختلفة لها وصف البحث نفسه',
               '{count} صفحات تستخدم «{text}»: {paths}.'),
    },
    "seo_data_broken": {
        "en": ('Structured data that search engines cannot read',
               'The JSON-LD on {path} is not valid JSON: {error}'),
        "ar": ('بيانات منظمة لا تستطيع محركات البحث قراءتها',
               'بيانات JSON-LD في {path} ليست JSON صالحًا: {error}'),
    },
    "seo_canonical_wrong": {
        "en": ('The page names the wrong address as its original',
               '{path} says that its original is {target}.'),
        "ar": ('الصفحة تشير إلى عنوان أصلي خاطئ',
               'تقول {path} إن أصلها هو {target}.'),
    },
    "seo_language_link": {
        "en": ('The link to another language version does not work for search engines',
               'On {path}, the version "{code}" points to {target}.'),
        "ar": ('رابط نسخة اللغة الأخرى لا يعمل لمحركات البحث',
               'في {path}، تشير النسخة «{code}» إلى {target}.'),
    },
    "seo_sitemap_missing": {
        "en": ('No sitemap',
               'robots.txt names none and /sitemap.xml does not exist.'),
        "ar": ('لا توجد خريطة للموقع',
               'ملف robots.txt لا يذكر خريطة، والعنوان /sitemap.xml غير موجود.'),
    },
    "content_language": {
        "en": ('The page is not in the language it declares',
               '{path} declares "{lang}", but only {percent}% of its letters belong to that language.'),
        "ar": ('الصفحة ليست باللغة التي تعلنها',
               'تعلن {path} اللغة «{lang}»، لكن {percent}% فقط من حروفها بتلك اللغة.'),
    },
    "seo_h1": {
        "en": ("No main heading", "First seen on {path}. The number of occurrences is the number of pages."),
        "ar": ("لا يوجد عنوان رئيسي", "ظهر أولًا في {path}، وعدد مرات التكرار هو عدد الصفحات."),
    },
    # ---- Engine 02: Security ----
    "missing_hsts": {
        "en": ("Missing HSTS header", "HTTP Strict Transport Security header is missing on {path}."),
        "ar": ("رأس HSTS مفقود", "رأس HTTP Strict Transport Security مفقود في {path}."),
    },
    "missing_csp": {
        "en": ("Missing Content Security Policy", "Content-Security-Policy header is missing on {path}."),
        "ar": ("سياسة أمن المحتوى مفقودة", "رأس Content-Security-Policy مفقود في {path}."),
    },
    "missing_xcto": {
        "en": ("Missing X-Content-Type-Options", "X-Content-Type-Options header is missing on {path}."),
        "ar": ("رأس X-Content-Type-Options مفقود", "رأس X-Content-Type-Options مفقود في {path}."),
    },
    "missing_xfo": {
        "en": ("Missing X-Frame-Options", "X-Frame-Options header is missing on {path}. Clickjacking is possible."),
        "ar": ("رأس X-Frame-Options مفقود", "رأس X-Frame-Options مفقود في {path}. الـ clickjacking ممكن."),
    },
    "missing_referrer_policy": {
        "en": ("Missing Referrer-Policy", "Referrer-Policy header is missing on {path}."),
        "ar": ("سياسة الإحالة مفقودة", "رأس Referrer-Policy مفقود في {path}."),
    },
    "missing_permissions_policy": {
        "en": ("Missing Permissions-Policy", "Permissions-Policy header is missing on {path}."),
        "ar": ("سياسة الأذونات مفقودة", "رأس Permissions-Policy مفقود في {path}."),
    },
    "weak_hsts": {
        "en": ("HSTS max-age too short", "HSTS max-age is {age} seconds ({days} days). Minimum recommended is 6 months."),
        "ar": ("مدة HSTS قصيرة جدًا", "مدة HSTS هي {age} ثانية ({days} يوم). الحد الأدنى الموصى به 6 أشهر."),
    },
    "csp_unsafe_inline": {
        "en": ("CSP allows unsafe-inline", "Content-Security-Policy includes 'unsafe-inline' for scripts on {path}."),
        "ar": ("CSP تسمح بـ unsafe-inline", "سياسة أمن المحتوى تتضمن 'unsafe-inline' للسكريبتات في {path}."),
    },
    "csp_unsafe_eval": {
        "en": ("CSP allows unsafe-eval", "Content-Security-Policy includes 'unsafe-eval' on {path}."),
        "ar": ("CSP تسمح بـ unsafe-eval", "سياسة أمن المحتوى تتضمن 'unsafe-eval' في {path}."),
    },
    "cookie_no_secure": {
        "en": ("Cookie missing Secure flag", "Cookie '{cookie}' is sent over unencrypted connections."),
        "ar": ("الكوكي بدون علامة Secure", "الكوكي '{cookie}' يُرسل عبر اتصالات غير مشفرة."),
    },
    "cookie_no_httponly": {
        "en": ("Session cookie missing HttpOnly", "Session cookie '{cookie}' is accessible to JavaScript."),
        "ar": ("كوكي الجلسة بدون HttpOnly", "كوكي الجلسة '{cookie}' يمكن الوصول إليه من JavaScript."),
    },
    "cookie_no_samesite": {
        "en": ("Session cookie missing SameSite", "Session cookie '{cookie}' has no SameSite attribute."),
        "ar": ("كوكي الجلسة بدون SameSite", "كوكي الجلسة '{cookie}' بدون سمة SameSite."),
    },
    "mixed_content": {
        "en": ("Mixed content: {type} over HTTP", "HTTPS page loads {type} from {resource}."),
        "ar": ("محتوى مختلط: {type} عبر HTTP", "صفحة HTTPS تحمّل {type} من {resource}."),
    },
    "sensitive_path_exposed": {
        "en": ("Sensitive file accessible: {path}", "{path} is open to any visitor (HTTP {status})."),
        "ar": ("ملف حساس متاح: {path}", "{path} متاح لأي زائر (HTTP {status})."),
    },
    "admin_login_reachable": {
        "en": ("Admin sign-in page is open to the public",
               "These addresses show a sign-in form to any visitor: {paths}."),
        "ar": ("صفحة دخول الإدارة متاحة للعامة", "تعرض هذه العناوين نموذج تسجيل دخول لأي زائر: {paths}."),
    },
    "admin_page_reachable": {
        "en": ("Admin-style address answers without a sign-in form",
               "These addresses answer, and no password field was seen in their HTML: {paths}. The page may be public "
               "on purpose, or show its sign-in form with JavaScript."),
        "ar": ("عنوان يشبه صفحات الإدارة يُفتح دون نموذج دخول",
               "تستجيب هذه العناوين ولم يظهر حقل كلمة مرور في كود HTML: {paths}. قد تكون الصفحة عامة عن قصد، "
               "أو تعرض نموذج الدخول عبر JavaScript."),
    },
    "secret_in_source": {
        "en": ("Possible secret in page source", "{pattern} detected in page source."),
        "ar": ("احتمال وجود سر في مصدر الصفحة", "تم اكتشاف {pattern} في مصدر الصفحة."),
    },
    "form_insecure_action": {
        "en": ("Form submits to insecure HTTP", "A form on HTTPS submits data over HTTP."),
        "ar": ("النموذج يرسل البيانات عبر HTTP غير آمن", "نموذج على صفحة HTTPS يرسل البيانات عبر HTTP."),
    },
    "password_over_http": {
        "en": ("Password field on HTTP page", "Login form served over insecure HTTP."),
        "ar": ("حقل كلمة مرور على صفحة HTTP", "نموذج تسجيل الدخول يُقدَّم عبر HTTP غير آمن."),
    },
    "form_no_csrf": {
        "en": ("POST form without CSRF protection", "A POST form has no visible CSRF token."),
        "ar": ("نموذج POST بدون حماية CSRF", "نموذج POST بدون رمز CSRF مرئي."),
    },
    "server_version_disclosure": {
        "en": ("Server version disclosed", "Server header reveals: {value}."),
        "ar": ("إصدار الخادم مكشوف", "رأس Server يكشف: {value}."),
    },
    "powered_by_disclosure": {
        "en": ("Technology stack disclosed", "X-Powered-By reveals: {value}."),
        "ar": ("مكدس التقنيات مكشوف", "X-Powered-By يكشف: {value}."),
    },
    "cert_expired": {
        "en": ("SSL certificate expired", "Certificate expired {days} days ago."),
        "ar": ("شهادة SSL منتهية", "الشهادة انتهت قبل {days} يوم."),
    },
    "cert_expiring_soon": {
        "en": ("SSL certificate expiring soon", "Certificate expires in {days} days."),
        "ar": ("شهادة SSL تنتهي قريبًا", "الشهادة تنتهي خلال {days} يوم."),
    },
    # ---- robots.txt / sitemap ----
    "robots_missing": {
        "en": ("No robots.txt found", "The site has no robots.txt file."),
        "ar": ("لا يوجد ملف robots.txt", "الموقع لا يحتوي على ملف robots.txt."),
    },
    "robots_sensitive_paths": {
        "en": ("robots.txt reveals sensitive paths", "Disallow entries reveal {count} internal paths."),
        "ar": ("robots.txt يكشف مسارات حساسة", "إدخالات Disallow تكشف {count} مسار داخلي."),
    },
    "robots_allows_all": {
        "en": ("robots.txt allows all crawlers", "No Disallow directives found."),
        "ar": ("robots.txt يسمح لكل الزواحف", "لا توجد توجيهات Disallow."),
    },
    "sitemap_sensitive_urls": {
        "en": ("Sitemap exposes sensitive URLs", "Sitemap.xml lists {count} internal URLs."),
        "ar": ("خريطة الموقع تكشف عناوين حساسة", "خريطة الموقع تعرض {count} عنوان داخلي."),
    },
    "sitemap_enumeration": {
        "en": ("Sitemap page enumeration", "Sitemap lists {count} URLs."),
        "ar": ("تعداد صفحات خريطة الموقع", "خريطة الموقع تحتوي على {count} عنوان."),
    },
    # ---- Engine 04: Performance ----
    "slow_lcp": {
        "en": ("Slow Largest Contentful Paint", "LCP is {lcp_ms}ms (good: <2500ms)."),
        "ar": ("أكبر عنصر مرئي بطيء", "LCP هو {lcp_ms}ms (جيد: أقل من 2500ms)."),
    },
    "slow_fcp": {
        "en": ("Slow First Contentful Paint", "FCP is {fcp_ms}ms (good: <1800ms)."),
        "ar": ("أول رسم للمحتوى بطيء", "FCP هو {fcp_ms}ms (جيد: أقل من 1800ms)."),
    },
    "high_cls": {
        "en": ("High Layout Shift", "CLS is {cls} (good: <0.1)."),
        "ar": ("تحول تخطيط مرتفع", "CLS هو {cls} (جيد: أقل من 0.1)."),
    },
    "slow_ttfb": {
        "en": ("Slow Time to First Byte", "TTFB is {ttfb_ms}ms (good: <800ms)."),
        "ar": ("وقت الرد الأول بطيء", "TTFB هو {ttfb_ms}ms (جيد: أقل من 800ms)."),
    },
    "slow_page_load": {
        "en": ("Slow page load", "Full load took {load_ms}ms."),
        "ar": ("تحميل الصفحة بطيء", "التحميل الكامل استغرق {load_ms}ms."),
    },
    "heavy_page": {
        "en": ("Heavy page weight", "Total transfer is {total_kb}KB."),
        "ar": ("حجم الصفحة ثقيل", "إجمالي النقل {total_kb}KB."),
    },
    "too_many_requests": {
        "en": ("Too many HTTP requests", "Page loads {count} resources."),
        "ar": ("طلبات HTTP كثيرة جدًا", "الصفحة تحمّل {count} مورد."),
    },
    "render_blocking_resources": {
        "en": ("Render-blocking resources", "{count} resources block rendering."),
        "ar": ("موارد تمنع العرض", "{count} مورد يمنع عرض الصفحة."),
    },
    "large_dom": {
        "en": ("Large DOM", "The page has {elements} DOM elements."),
        "ar": ("DOM كبير", "الصفحة تحتوي على {elements} عنصر DOM."),
    },
    "deep_dom": {
        "en": ("Deep DOM nesting", "Maximum nesting depth is {depth}."),
        "ar": ("تداخل DOM عميق", "أقصى عمق تداخل هو {depth}."),
    },
    "images_missing_dimensions": {
        "en": ("Images without dimensions", "{missing} of {total} images lack width/height."),
        "ar": ("صور بدون أبعاد", "{missing} من {total} صورة بدون عرض/ارتفاع."),
    },
    "images_oversized": {
        "en": ("Oversized images", "{count} images are 2x+ larger than displayed."),
        "ar": ("صور كبيرة الحجم", "{count} صورة أكبر بمرتين+ من حجم العرض."),
    },
    "images_not_lazy": {
        "en": ("Images far below are loaded at once", "{late} images far below the first screen are loaded together with the page."),
        "ar": ("صور بعيدة أسفل الصفحة تُحمَّل فورًا", "{late} صورة بعيدة أسفل الشاشة الأولى تُحمَّل مع الصفحة مباشرة."),
    },
    "cert_expiring": {
        "en": ("SSL certificate expires in {days} days", "Renew it before {not_after}."),
        "ar": ("شهادة SSL تنتهي خلال {days} يومًا", "جدّدها قبل {not_after}."),
    },
    "cert_verification_failed": {
        "en": ("SSL certificate verification failed", "Certificate verification error: {error}"),
        "ar": ("فشل التحقق من شهادة SSL", "خطأ التحقق من الشهادة: {error}"),
    },
    "weak_tls_protocol": {
        "en": ("Weak TLS protocol: {protocol}", "The server uses {protocol}, which is deprecated and insecure."),
        "ar": ("بروتوكول TLS ضعيف: {protocol}", "الخادم يستخدم {protocol} وهو قديم وغير آمن."),
    },
    "no_https": {
        "en": ("The site is served without HTTPS", "{path} was opened over plain HTTP, so anyone on the network can read or change it."),
        "ar": ("الموقع يعمل بدون HTTPS", "فُتحت {path} عبر HTTP غير المشفر، فيمكن لأي شخص على الشبكة قراءتها أو تغييرها."),
    },
    "cookie_broad_domain": {
        "en": ("Session cookie '{cookie}' set on a broad domain", "The cookie is shared with every subdomain of {domain}."),
        "ar": ("كوكي الجلسة '{cookie}' على نطاق واسع", "الكوكي مشترك مع كل النطاقات الفرعية لـ {domain}."),
    },
    "cors_wildcard_credentials": {
        "en": ("CORS: wildcard origin with credentials", "The server answers with Access-Control-Allow-Origin: {acao} and allows credentials."),
        "ar": ("CORS: السماح لأي مصدر مع بيانات الدخول", "الخادم يرد بـ Access-Control-Allow-Origin: {acao} ويسمح ببيانات الدخول."),
    },
    "cors_null_origin": {
        "en": ("CORS allows the null origin with credentials", "The 'null' origin can be forged from a sandboxed frame."),
        "ar": ("CORS يسمح بالمصدر null مع بيانات الدخول", "يمكن تزوير المصدر 'null' من إطار معزول."),
    },
    "cors_third_party_credentials": {
        "en": ("CORS allows credentials to another origin", "Credentials are shared with {acao}, which is not the page's own origin."),
        "ar": ("CORS يشارك بيانات الدخول مع مصدر آخر", "بيانات الدخول متاحة لـ {acao} وهو ليس مصدر الصفحة نفسها."),
    },
    "csp_no_default_src": {
        "en": ("CSP has no default-src", "Resource types that the policy does not name are not restricted on {path}."),
        "ar": ("سياسة CSP بدون default-src", "أنواع الموارد غير المذكورة في السياسة غير مقيدة في {path}."),
    },
    "csp_no_object_src": {
        "en": ("CSP does not restrict object-src", "Plugin content is not blocked by the policy on {path}."),
        "ar": ("سياسة CSP لا تقيد object-src", "محتوى الإضافات غير محظور في سياسة {path}."),
    },
    "csp_no_base_uri": {
        "en": ("CSP does not restrict base-uri", "An injected <base> tag could redirect the relative links of {path}."),
        "ar": ("سياسة CSP لا تقيد base-uri", "وسم <base> محقون قد يغيّر وجهة الروابط النسبية في {path}."),
    },
    "csp_no_frame_ancestors": {
        "en": ("CSP does not set frame-ancestors", "The policy on {path} does not say which sites may frame the page."),
        "ar": ("سياسة CSP بدون frame-ancestors", "سياسة {path} لا تحدد المواقع المسموح لها بوضع الصفحة داخل إطار."),
    },
    "csp_permissive_script_src": {
        "en": ("CSP script-src allows dangerous sources", "script-src includes {sources}."),
        "ar": ("script-src في سياسة CSP يسمح بمصادر خطرة", "يتضمن script-src القيم {sources}."),
    },
    "csp_permissive_default_src": {
        "en": ("CSP default-src allows dangerous sources", "default-src includes {sources}."),
        "ar": ("default-src في سياسة CSP يسمح بمصادر خطرة", "يتضمن default-src القيم {sources}."),
    },
    "csp_permissive_object_src": {
        "en": ("CSP object-src allows dangerous sources", "object-src includes {sources}."),
        "ar": ("object-src في سياسة CSP يسمح بمصادر خطرة", "يتضمن object-src القيم {sources}."),
    },
    "deprecated_xss_protection": {
        "en": ("Deprecated X-XSS-Protection header", "The header is set to '{value}'. Current browsers ignore it, and old ones can be abused through it."),
        "ar": ("رأس X-XSS-Protection قديم", "قيمة الرأس '{value}'. المتصفحات الحديثة تتجاهله، والقديمة قد تُستغل من خلاله."),
    },
    "missing_sri": {
        "en": ("Third-party {type} without an integrity check", "{resource} is loaded without an integrity attribute."),
        "ar": ("ملف {type} خارجي بدون التحقق من سلامته", "يُحمّل {resource} بدون خاصية integrity."),
    },
    "open_redirect_risk": {
        "en": ("Possible open redirect through '{param}'", "A link passes an outside address in '{param}'. Not confirmed: the redirect itself was not tested."),
        "ar": ("احتمال إعادة توجيه مفتوحة عبر '{param}'", "رابط يمرر عنوانًا خارجيًا في '{param}'. غير مؤكد: لم تُختبر إعادة التوجيه نفسها."),
    },
    "password_autocomplete": {
        "en": ("Password field '{field}' does not name its purpose", "autocomplete is '{autocomplete}'."),
        "ar": ("حقل كلمة المرور '{field}' لا يوضح غرضه", "قيمة autocomplete هي '{autocomplete}'."),
    },
    "payment_over_http": {
        "en": ("Payment form without HTTPS", "A form with payment fields is served over plain HTTP on {path}."),
        "ar": ("نموذج دفع بدون HTTPS", "نموذج يحتوي على حقول دفع يعمل عبر HTTP غير المشفر في {path}."),
    },
    "sql_error_disclosure": {
        "en": ("Database error shown to visitors", "{path} prints a database error message."),
        "ar": ("خطأ قاعدة البيانات ظاهر للزوار", "تعرض {path} رسالة خطأ من قاعدة البيانات."),
    },
    "stack_trace_disclosure": {
        "en": ("Stack trace shown to visitors", "{path} prints internal error details."),
        "ar": ("تفاصيل الخطأ الداخلي ظاهرة للزوار", "تعرض {path} تفاصيل داخلية عن الخطأ."),
    },
}

LANGS = ("en", "ar")


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class _Safe(dict):
    def __missing__(self, key: str) -> str:  # a missing value renders visibly instead of raising
        return "{" + key + "}"


def render(msg: str, params: dict, lang: str) -> tuple[str, str]:
    title, detail = MESSAGES[msg][lang]
    params = {k: v.get(lang) if isinstance(v, dict) else v for k, v in params.items()}  # a word that differs by language
    values = _Safe({k: ("" if v is None else str(v)) for k, v in params.items()})
    return title.format_map(values), detail.format_map(values)


# evidence key -> message parameter, where the names differ
_EVIDENCE_PARAMS = {
    "dom_depth": "depth", "dom_elements": "elements", "max_age": "age", "resource_url": "resource",
    "resource_type": "type", "oversized_count": "count", "resource_count": "count", "render_blocking_count": "count",
    "url_count": "count",
}
_COUNT_FROM_TOTAL = {"robots_sensitive_paths": "total", "sitemap_sensitive_urls": "urls"}

PERFORMANCE_KINDS = frozenset((
    "slow_lcp slow_fcp slow_ttfb slow_page_load high_cls heavy_page too_many_requests render_blocking_resources "
    "large_dom deep_dom images_missing_dimensions images_oversized images_not_lazy").split())
SECURITY_KINDS = frozenset((
    "missing_hsts weak_hsts missing_csp missing_xcto missing_xfo missing_referrer_policy missing_permissions_policy "
    "deprecated_xss_protection server_version_disclosure powered_by_disclosure cookie_no_secure cookie_no_httponly "
    "cookie_no_samesite cookie_broad_domain cert_expired cert_expiring_soon cert_expiring cert_verification_failed "
    "weak_tls_protocol no_https mixed_content sensitive_path_exposed admin_login_reachable "
    "admin_page_reachable secret_in_source form_insecure_action "
    "password_over_http payment_over_http form_no_csrf password_autocomplete missing_sri sql_error_disclosure "
    "stack_trace_disclosure open_redirect_risk robots_missing robots_sensitive_paths robots_allows_all "
    "sitemap_sensitive_urls sitemap_enumeration insecure_form insecure_password").split())


def engine_of(kind: str) -> str:
    """functional, security or performance. The kind decides, so runs stored before engines were recorded agree."""
    if kind in PERFORMANCE_KINDS:
        return "performance"
    if kind in SECURITY_KINDS or kind in _AGENT_SECURITY or kind.startswith(("csp_", "cors_")):
        return "security"
    return "functional"


def params_from_evidence(finding: dict) -> dict:
    """Message parameters of a security/performance finding. Those engines record evidence, not parameters."""
    kind, ev = finding.get("kind") or "", finding.get("evidence") or {}
    url = urlsplit(finding.get("url") or "")
    params = {"path": (url.path or "/") + (f"?{url.query}" if url.query else "")}
    params |= {_EVIDENCE_PARAMS.get(k, k): v for k, v in ev.items() if isinstance(v, (str, int, float))}
    if "max_age" in ev:
        params["days"] = int(ev["max_age"]) // 86400
    if "days_remaining" in ev:
        params["days"] = abs(int(ev["days_remaining"]))
    if "dangerous_sources" in ev:
        params["sources"] = ", ".join(map(str, ev["dangerous_sources"]))
    if kind in _COUNT_FROM_TOTAL:
        value = ev.get(_COUNT_FROM_TOTAL[kind])
        params["count"] = len(value) if isinstance(value, list) else value
    if "total_bytes" in ev:
        params["total_kb"] = int(ev["total_bytes"]) // 1024
    if kind == "sensitive_path_exposed":
        params["path"] = "/" + str(ev.get("path", "")).lstrip("/")
    return params


from .agent.texts import MESSAGES as _AGENT, SECURITY as _AGENT_SECURITY  # noqa: E402

MESSAGES.update(_AGENT)


def localized(finding: dict) -> dict:
    """{lang: {title, detail, why, fix}} for a stored finding; empty when no template covers it."""
    msg, params = finding.get("msg"), finding.get("params")
    if not msg and finding.get("kind") in MESSAGES and engine_of(finding["kind"]) != "functional":
        msg, params = finding["kind"], params_from_evidence(finding)
    if not msg or msg not in MESSAGES or not isinstance(params, dict):
        return {}
    kind = finding.get("kind") or msg.split(".")[0]
    return {lang: dict(zip(("title", "detail"), render(msg, params, lang))) | advice(kind, lang) for lang in LANGS}
