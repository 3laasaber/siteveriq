"""Why each finding matters to a visitor, and how to fix it, in English and Arabic.

Plain, general advice per finding kind: it never claims to know the site's code. Shown next to the evidence in
the app and in the reports. Every finding kind must have an entry (tests/test_audit.py).
"""

from __future__ import annotations

import re

# kind -> lang -> (why it matters, how to fix it)
FIXES: dict[str, dict[str, tuple[str, str]]] = {
    "business_logic_line_total": {
        "en": ("Customers are quoted the wrong amount.",
               "Compute the line as unit price × quantity on the server, in a decimal type (not floating point), and show that same value."),
        "ar": ("العميل يرى مبلغًا خاطئًا.",
               "احسب السطر على الخادم: سعر الوحدة × الكمية، بنوع رقم عشري دقيق، واعرض القيمة نفسها."),
    },
    "business_logic_subtotal": {
        "en": ("The cart adds up wrong: either you lose money or the customer loses trust.",
               "Sum the line totals (price × quantity), not the unit prices. Add a test with a quantity above 1."),
        "ar": ("جمع السلة خاطئ: إما أن تخسر مالًا أو يفقد العميل ثقته.",
               "اجمع إجماليات الأسطر (السعر × الكمية) لا أسعار الوحدات، وأضف اختبارًا بكمية أكبر من 1."),
    },
    "http_5xx": {
        "en": ("Visitors see an error page instead of your content.",
               "Open the server log at the time of this step, find the exception for this address and handle it."),
        "ar": ("يرى الزائر صفحة خطأ بدل المحتوى.",
               "افتح سجل الخادم في وقت هذه الخطوة، وابحث عن الخطأ الخاص بهذا العنوان وعالجه."),
    },
    "http_4xx_page": {
        "en": ("People who follow this address reach a dead end.",
               "Restore the page, or redirect (301) the old address to the closest live page."),
        "ar": ("من يفتح هذا العنوان يصل إلى طريق مسدود.",
               "أعد الصفحة، أو حوّل العنوان القديم (301) إلى أقرب صفحة تعمل."),
    },
    "js_error": {
        "en": ("Whatever this script was meant to do does not happen: a button, a price or a review list may be dead.",
               "Open the page with the browser's developer tools, follow the error to its file and line, and make sure that the function is loaded before it is called."),
        "ar": ("ما كان هذا السكريبت سيفعله لا يحدث: قد يكون زرًا أو سعرًا أو قائمة تقييمات متوقفة.",
               "افتح الصفحة مع أدوات المطور، واتبع الخطأ إلى ملفه وسطره، وتأكد أن الدالة تُحمَّل قبل استدعائها."),
    },
    "console_error": {
        "en": ("Something on the page failed quietly. Visitors may not notice, yet a feature can be missing.",
               "Open the browser console on this page, read the full message and fix or remove the code that logs it."),
        "ar": ("شيء في الصفحة فشل بصمت. قد لا يلاحظ الزائر، لكن ميزة ما قد تكون ناقصة.",
               "افتح وحدة التحكم في المتصفح على هذه الصفحة، واقرأ الرسالة كاملة، وأصلح الكود الذي يطلقها أو احذفه."),
    },
    "broken_resource": {
        "en": ("A picture, style or script is missing from the page.",
               "Upload the file to this path, or correct the path in the page. File names are case-sensitive on most servers."),
        "ar": ("صورة أو تنسيق أو سكريبت ناقص من الصفحة.",
               "ارفع الملف إلى هذا المسار، أو صحّح المسار في الصفحة. معظم الخوادم تفرّق بين الحروف الكبيرة والصغيرة."),
    },
    "egress_blocked": {
        "en": ("For your information: the test browser never contacts other sites, so this third-party request was stopped.",
               "Nothing to fix. Parts of the page that depend on this third party were not tested."),
        "ar": ("للعلم فقط: متصفح الفحص لا يتصل بمواقع أخرى، لذلك أُوقف هذا الطلب الخارجي.",
               "لا شيء يحتاج إصلاحًا. الأجزاء المعتمدة على هذا الطرف لم تُفحص."),
    },
    "a11y_lang": {
        "en": ("Screen readers pronounce the page in the wrong language.",
               'Add the language to the page: <html lang="ar" dir="rtl"> or <html lang="en">.'),
        "ar": ("قارئ الشاشة ينطق الصفحة بلغة خاطئة.",
               'حدّد لغة الصفحة: <html lang="ar" dir="rtl"> أو <html lang="en">.'),
    },
    "a11y_title": {
        "en": ("The browser tab and search results have nothing to show.",
               "Give the page a short <title> that says what it is, different from the other pages."),
        "ar": ("لا يجد تبويب المتصفح ونتائج البحث اسمًا يعرضانه.",
               "اكتب <title> قصيرًا يوضح محتوى الصفحة ويختلف عن بقية الصفحات."),
    },
    "a11y_img_alt": {
        "en": ("People who cannot see the picture are told nothing about it.",
               'Describe it in alt="…". If it is only decoration, write an empty alt="".'),
        "ar": ("من لا يرى الصورة لا يصله أي وصف لها.",
               'اكتب وصفها في alt="…"، وإن كانت للزينة فقط فاكتب alt="" فارغة.'),
    },
    "a11y_field_label": {
        "en": ("Once someone types, the hint disappears and nothing says what the field is for.",
               'Add <label for="field-id">…</label> next to the field. A placeholder does not replace it.'),
        "ar": ("عند بدء الكتابة يختفي التلميح ولا يبقى ما يوضح غرض الحقل.",
               'أضف <label for="field-id">…</label> بجوار الحقل. النص التوضيحي ليس بديلًا.'),
    },
    "a11y_unnamed_control": {
        "en": ("Screen reader users hear only “button” or “link” and cannot tell what it does.",
               'Put text inside the control, or add aria-label="…" when it only holds an icon.'),
        "ar": ("مستخدم قارئ الشاشة يسمع «زر» أو «رابط» فقط ولا يعرف وظيفته.",
               'ضع نصًا داخل العنصر، أو أضف aria-label="…" إن كان يحتوي على أيقونة فقط.'),
    },
    "a11y_contrast": {
        "en": ("The text is hard to read, above all on a phone in daylight.",
               "Darken the text or lighten the background until the ratio reaches the required value."),
        "ar": ("النص صعب القراءة، خصوصًا على الموبايل في ضوء النهار.",
               "غيّر لون النص أو الخلفية حتى تصل النسبة إلى القيمة المطلوبة."),
    },
    "i18n_rtl": {
        "en": ("Arabic text and layout run in the wrong direction.", 'Set dir="rtl" on <html> for the Arabic version.'),
        "ar": ("النص العربي وترتيب الصفحة في الاتجاه الخاطئ.", 'ضع dir="rtl" على <html> في النسخة العربية.'),
    },
    "form_submit_error": {
        "en": ("A customer who fills in this form loses the order or the message.",
               "Read the server log for this request, handle this input, and return a clear message instead of failing. Store and send text as UTF-8."),
        "ar": ("العميل الذي يملأ هذا النموذج يخسر الطلب أو الرسالة.",
               "اقرأ سجل الخادم لهذا الطلب، وعالج هذا الإدخال، وأعد رسالة واضحة بدل الانهيار. خزّن النصوص وأرسلها بترميز UTF-8."),
    },
    "form_required_not_enforced": {
        "en": ("You receive orders or messages with missing details and cannot reply.",
               "Check the field again on the server and reject the form with a clear message. Add `required` in the page as well."),
        "ar": ("تصلك طلبات أو رسائل ناقصة البيانات ولا تستطيع الرد.",
               "تحقّق من الحقل على الخادم وارفض النموذج برسالة واضحة، وأضف required في الصفحة أيضًا."),
    },
    "broken_link": {
        "en": ("Visitors click and reach an error page.", "Correct the link, or publish the page that it points to."),
        "ar": ("يضغط الزائر فيصل إلى صفحة خطأ.", "صحّح الرابط، أو انشر الصفحة التي يشير إليها."),
    },
    "mobile_viewport": {
        "en": ("Phones show the desktop page shrunk to tiny text.",
               'Add <meta name="viewport" content="width=device-width, initial-scale=1"> to the page head.'),
        "ar": ("يعرض الموبايل نسخة الكمبيوتر مصغّرة بنص لا يُقرأ.",
               'أضف <meta name="viewport" content="width=device-width, initial-scale=1"> في رأس الصفحة.'),
    },
    "mobile_zoom_blocked": {
        "en": ("People who need larger text cannot zoom in.", "Remove user-scalable=no and maximum-scale from the viewport tag."),
        "ar": ("من يحتاج إلى نص أكبر لا يستطيع التكبير.", "احذف user-scalable=no و maximum-scale من وسم viewport."),
    },
    "mobile_overflow": {
        "en": ("On a phone the page slides sideways and part of it is cut off.",
               "Let the marked element shrink: max-width: 100% for pictures, wrapping for rows, and a scrolling box around wide tables."),
        "ar": ("على الموبايل تنزلق الصفحة أفقيًا ويُقطع جزء منها.",
               "اجعل العنصر المحدد يصغر: max-width: 100% للصور، والتفاف للصفوف، وصندوق قابل للتمرير حول الجداول العريضة."),
    },
    "content_leak": {
        "en": ("Visitors see raw code instead of your content.",
               "The page printed a value that was empty or was not text. Give it a fallback, or wait for the data before you show it."),
        "ar": ("يرى الزائر كودًا خامًا بدل المحتوى.",
               "طبعت الصفحة قيمة فارغة أو ليست نصًا. ضع قيمة بديلة، أو انتظر البيانات قبل العرض."),
    },
    "content_placeholder": {
        "en": ("Filler text makes the site look unfinished.", "Replace it with your real text, or remove the section."),
        "ar": ("النص التجريبي يجعل الموقع يبدو غير مكتمل.", "استبدله بنصك الحقيقي، أو احذف القسم."),
    },
    "image_unreadable": {
        "en": ("The server answers, yet the browser cannot show this picture.",
               "Open the file on its own: it may be damaged, or an HTML page saved under a picture's name. Upload it again as JPEG, PNG or WebP."),
        "ar": ("الخادم يستجيب لكن المتصفح لا يستطيع عرض الصورة.",
               "افتح الملف وحده: قد يكون تالفًا أو صفحة HTML باسم صورة. ارفعه من جديد بصيغة JPEG أو PNG أو WebP."),
    },
    "image_oversized": {
        "en": ("Visitors download far more than they see, and the page is slower on mobile data.",
               "Export the picture at about twice the size it is shown at, as WebP or AVIF."),
        "ar": ("يحمّل الزائر أكثر بكثير مما يراه، والصفحة أبطأ على بيانات الموبايل.",
               "صدّر الصورة بنحو ضعف مقاس عرضها، بصيغة WebP أو AVIF."),
    },
    "dead_anchor": {
        "en": ("The visitor clicks and nothing happens.", "Give the destination section the same id, or correct the link."),
        "ar": ("يضغط الزائر ولا يحدث شيء.", "أعطِ القسم المقصود المعرّف id نفسه، أو صحّح الرابط."),
    },
    "insecure_form": {
        "en": ("What people type travels unencrypted and can be read on the way.", "Change the form's address to https://."),
        "ar": ("ما يكتبه الناس ينتقل دون تشفير ويمكن قراءته في الطريق.", "غيّر عنوان النموذج إلى https://."),
    },
    "insecure_password": {
        "en": ("Passwords typed here can be read by others on the same network.",
               "Serve the whole site over HTTPS and redirect http:// to it."),
        "ar": ("يمكن لآخرين على الشبكة نفسها قراءة كلمات المرور المكتوبة هنا.",
               "شغّل الموقع كله عبر HTTPS وحوّل http:// إليه."),
    },
    "slow_lcp": {
        "en": ("People may leave before the main content appears.",
               "Make the first picture smaller and load it first, defer scripts that are not needed at once, and check the server's response time."),
        "ar": ("قد يغادر الناس قبل ظهور المحتوى الأساسي.",
               "صغّر أول صورة واجعلها تُحمَّل أولًا، وأجّل السكريبتات غير المطلوبة فورًا، وراجع سرعة استجابة الخادم."),
    },
    "layout_shift": {
        "en": ("Things jump while loading, so people press the wrong button.",
               "Reserve space: give pictures and embeds a width and height, and do not insert content above what is already visible."),
        "ar": ("تقفز العناصر أثناء التحميل فيضغط الناس على الزر الخطأ.",
               "احجز المساحة: حدّد عرض الصور والعناصر المضمّنة وارتفاعها، ولا تُدرج محتوى فوق الظاهر."),
    },
    "heavy_page": {
        "en": ("The page costs visitors data and time on a phone.",
               "Compress pictures first: they are usually the largest part. Then remove unused scripts."),
        "ar": ("تستهلك الصفحة باقة الزائر ووقته على الموبايل.",
               "ابدأ بضغط الصور لأنها غالبًا الجزء الأكبر، ثم احذف السكريبتات غير المستخدمة."),
    },
    "seo_noindex": {
        "en": ("Search engines are told to leave your home page out.",
               "If the site is live, remove noindex from the robots tag. Keep it only for a test copy."),
        "ar": ("يُطلب من محركات البحث ألا تعرض صفحتك الرئيسية.",
               "إن كان الموقع منشورًا فاحذف noindex من وسم robots، وأبقها للنسخة التجريبية فقط."),
    },
    "seo_description": {
        "en": ("Search engines choose a sentence themselves to show under your link.",
               'Add <meta name="description" content="…"> with one or two sentences about the page.'),
        "ar": ("يختار محرك البحث بنفسه جملة لعرضها تحت رابطك.",
               'أضف <meta name="description" content="…"> بجملة أو جملتين عن الصفحة.'),
    },
    "seo_h1": {
        "en": ("Readers and search engines do not find the page's main heading.", "Put the page's main title in a single <h1>."),
        "ar": ("لا يجد القارئ ومحرك البحث العنوان الرئيسي للصفحة.", "ضع عنوان الصفحة الرئيسي في <h1> واحد."),
    },
}


# A run of code or Latin words inside Arabic text, without the punctuation that ends the sentence.
_LATIN = re.compile(r"[<A-Za-z][!-~…]*(?: [!-~…]+)*(?<![.,:])")


def _isolate(text: str) -> str:
    """Wrap code in Unicode isolates so ``max-width: 100%`` keeps its order in a right-to-left sentence."""
    return _LATIN.sub(lambda m: f"\u2068{m[0]}\u2069", text)


def advice(kind: str, lang: str) -> dict:
    entry = FIXES.get(kind, {}).get(lang)
    if not entry:
        return {}
    why, fix = map(_isolate, entry) if lang == "ar" else entry
    return {"why": why, "fix": fix}
