"""Why each finding matters to a visitor, and how to fix it, in English and Arabic.

Plain, general advice per finding kind: it never claims to know the site's code. Shown next to the evidence in
the app and in the reports. Every finding kind must have an entry (tests/test_audit.py).
"""

from __future__ import annotations

import re

# kind -> lang -> (why it matters, how to fix it)
FIXES: dict[str, dict[str, tuple[str, str]]] = {
    "no_https": {
        "en": ("Passwords, names and orders travel in readable form, and browsers mark the site as not secure.",
               "Install a free certificate (Let's Encrypt) and redirect every http:// address to https://."),
        "ar": ("كلمات المرور والأسماء والطلبات تنتقل بشكل مقروء، والمتصفح يصنف الموقع غير آمن.",
               "ركّب شهادة مجانية (Let's Encrypt) وحوّل كل عنوان http:// إلى https://."),
    },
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
    "a11y_rule": {
        "en": ("People who use a screen reader or only the keyboard get wrong information here, or cannot go on.",
               "The technical evidence says what the rule expects on this element. Change it there, then check again."),
        "ar": ("من يستخدم قارئ الشاشة أو لوحة المفاتيح وحدها تصله هنا معلومة خاطئة أو لا يستطيع المتابعة.",
               "الدليل التقني يوضح ما تتوقعه القاعدة من هذا العنصر. صحّحه هناك ثم أعد الفحص."),
    },
    "a11y_focus_hidden": {
        "en": ("People who use the keyboard do not know where they are and press the wrong thing.",
               "Remove outline: none, or draw your own frame with :focus-visible."),
        "ar": ("من يستخدم لوحة المفاتيح لا يعرف أين هو فيضغط على الشيء الخطأ.",
               "احذف outline: none، أو ارسم إطارًا خاصًا بك باستخدام :focus-visible."),
    },
    "a11y_keyboard_trap": {
        "en": ("People who use the keyboard cannot get any further and have to leave the page.",
               "Do not stop the Tab key in your script. If a window must hold the focus, let Escape close it."),
        "ar": ("من يستخدم لوحة المفاتيح لا يستطيع المتابعة ويضطر إلى ترك الصفحة.",
               "لا توقف مفتاح Tab في السكربت. وإن كان على النافذة أن تحتفظ بالتركيز فاجعل Escape يغلقها."),
    },
    "a11y_mouse_only": {
        "en": ("Whoever cannot use a mouse cannot use this at all.",
               "Use a real <button> or <a href>. They take the focus and answer Enter by themselves."),
        "ar": ("من لا يستطيع استخدام الفأرة لا يستطيع استخدام هذا العنصر أبدًا.",
               "استخدم <button> أو <a href> حقيقيًا، فكلاهما يستقبل التركيز ويستجيب لمفتاح Enter تلقائيًا."),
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
    "tablet_overflow": {
        "en": ("On a tablet the page slides sideways and part of it is cut off.",
               "The layout changes to the phone version too late. Let the marked element shrink or wrap between 600 and 1000 pixels."),
        "ar": ("على التابلت تنزلق الصفحة أفقيًا ويُقطع جزء منها.",
               "التصميم يتحول إلى نسخة الموبايل متأخرًا. اجعل العنصر المحدد يصغر أو يلتف بين 600 و1000 بكسل."),
    },
    "text_overlap": {
        "en": ("Neither text can be read where they meet.",
               "Give the box no fixed height and no negative margin, and place texts in the normal flow instead of at absolute positions."),
        "ar": ("لا يمكن قراءة أي من النصين في موضع التقائهما.",
               "لا تحدد للصندوق ارتفاعًا ثابتًا ولا هامشًا سالبًا، وضع النصوص في التدفق العادي بدل المواضع المطلقة."),
    },
    "control_cut": {
        "en": ("Visitors on a phone see half a button and can miss it.",
               "Make room in that row: hide or shorten what matters least at small widths, let the long part shrink (min-width: 0), and keep the button from shrinking away."),
        "ar": ("يرى زائر الموبايل نصف الزر وقد لا ينتبه إليه.",
               "وفّر مساحة في هذا الصف: أخفِ أو اختصر الأقل أهمية في المقاسات الصغيرة، ودع الجزء الطويل ينكمش (min-width: 0)، وثبّت حجم الزر."),
    },
    "text_cut": {
        "en": ("Visitors do not see the whole text, and nothing tells them that something is missing.",
               "Let the box grow with its text (min-height instead of height, no fixed width), or allow it to wrap. Test it with the longest text in each language."),
        "ar": ("لا يرى الزائر النص كاملًا ولا شيء ينبهه إلى أن جزءًا ناقصًا.",
               "اجعل الصندوق يكبر مع النص (min-height بدل height، ودون عرض ثابت) أو اسمح بالتفاف النص. جرّبه بأطول نص في كل لغة."),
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
    "seo_title_duplicate": {
        "en": ('In search results and browser tabs, visitors cannot tell these pages apart.',
               'Give every page a <title> that names what only this page holds.'),
        "ar": ('لا يستطيع الزائر التمييز بين هذه الصفحات في نتائج البحث وفي ألسنة المتصفح.',
               'اكتب لكل صفحة <title> يذكر ما تنفرد به.'),
    },
    "seo_description_duplicate": {
        "en": ('The text under the link in search results does not say what is special about the page.',
               'Write one or two sentences for each page, or leave the description out where you have none.'),
        "ar": ('النص الظاهر تحت الرابط في نتائج البحث لا يوضح ما يميز الصفحة.',
               'اكتب جملة أو جملتين لكل صفحة، أو احذف الوصف حيث لا يوجد نص خاص.'),
    },
    "seo_data_broken": {
        "en": ('Search engines ignore the whole block, so prices, ratings or events do not appear in results.',
               'Correct the JSON (often a missing comma or a quote that is not escaped) and produce it with a JSON library.'),
        "ar": ('تتجاهل محركات البحث الكتلة كلها، فلا تظهر الأسعار أو التقييمات أو الفعاليات في النتائج.',
               'صحّح صيغة JSON (غالبًا فاصلة ناقصة أو علامة اقتباس غير مهربة)، وأنشئها بمكتبة JSON.'),
    },
    "seo_canonical_wrong": {
        "en": ('Search engines may leave this page out, because it calls itself a copy of another one.',
               'Let <link rel="canonical"> hold the page\'s own full address, once per page.'),
        "ar": ('قد تستبعد محركات البحث هذه الصفحة لأنها تصف نفسها بأنها نسخة من غيرها.',
               'اجعل <link rel="canonical"> يحمل عنوان الصفحة الكامل نفسها، مرة واحدة في كل صفحة.'),
    },
    "seo_language_link": {
        "en": ('Visitors may get the wrong language from search results.',
               'Every version lists all versions, itself included, with valid codes such as ar or en-US and addresses that open.'),
        "ar": ('قد تعرض نتائج البحث للزائر اللغة الخطأ.',
               'تذكر كل نسخة جميع النسخ ومنها نفسها، برموز صحيحة مثل ar أو en-US وعناوين تعمل.'),
    },
    "seo_sitemap_missing": {
        "en": ('Search engines find new pages later, above all those with few links.',
               'Publish /sitemap.xml with your public pages and name it in robots.txt with a line Sitemap: https://…'),
        "ar": ('تكتشف محركات البحث الصفحات الجديدة متأخرًا، خاصة قليلة الروابط.',
               'انشر /sitemap.xml بصفحاتك العامة، واذكره في robots.txt بسطر Sitemap: https://…'),
    },
    "content_language": {
        "en": ('Screen readers pronounce the text wrongly, and browsers offer a useless translation.',
               'Translate the page, or set lang (and dir) of <html> to the language that the page is really in.'),
        "ar": ('تنطق قارئات الشاشة النص بشكل خاطئ، ويعرض المتصفح ترجمة لا فائدة منها.',
               'ترجم الصفحة، أو اجعل lang (وdir) في <html> لغة الصفحة الفعلية.'),
    },
    "seo_h1": {
        "en": ("Readers and search engines do not find the page's main heading.", "Put the page's main title in a single <h1>."),
        "ar": ("لا يجد القارئ ومحرك البحث العنوان الرئيسي للصفحة.", "ضع عنوان الصفحة الرئيسي في <h1> واحد."),
    },
    # ---- Engine 02: Security ----
    "missing_hsts": {
        "en": ("Browsers may connect over insecure HTTP, exposing all traffic.",
               "Add header: Strict-Transport-Security: max-age=31536000; includeSubDomains"),
        "ar": ("المتصفحات قد تتصل عبر HTTP غير آمن، مما يكشف كل حركة المرور.",
               "أضف الرأس: Strict-Transport-Security: max-age=31536000; includeSubDomains"),
    },
    "missing_csp": {
        "en": ("Without a Content Security Policy, the site is more vulnerable to XSS attacks.",
               "Add a Content-Security-Policy header restricting script and object sources."),
        "ar": ("بدون سياسة أمن المحتوى، الموقع أكثر عرضة لهجمات XSS.",
               "أضف رأس Content-Security-Policy يحدد مصادر السكريبتات والكائنات."),
    },
    "missing_xcto": {
        "en": ("Browsers may MIME-sniff responses into executable types.",
               "Add header: X-Content-Type-Options: nosniff"),
        "ar": ("المتصفحات قد تحوّل الردود إلى أنواع قابلة للتنفيذ.",
               "أضف الرأس: X-Content-Type-Options: nosniff"),
    },
    "missing_xfo": {
        "en": ("The site can be embedded in malicious iframes for clickjacking.",
               "Add header: X-Frame-Options: DENY or SAMEORIGIN"),
        "ar": ("يمكن تضمين الموقع في إطارات خبيثة لهجمات clickjacking.",
               "أضف الرأس: X-Frame-Options: DENY أو SAMEORIGIN"),
    },
    "missing_referrer_policy": {
        "en": ("Full URLs may leak in referrer headers to third-party sites.",
               "Add header: Referrer-Policy: strict-origin-when-cross-origin"),
        "ar": ("قد تُسرَّب عناوين URL كاملة عبر رؤوس الإحالة لمواقع خارجية.",
               "أضف الرأس: Referrer-Policy: strict-origin-when-cross-origin"),
    },
    "missing_permissions_policy": {
        "en": ("Browser features like camera and microphone are not restricted.",
               "Add a Permissions-Policy header to restrict unnecessary browser features."),
        "ar": ("ميزات المتصفح كالكاميرا والميكروفون غير مقيدة.",
               "أضف رأس Permissions-Policy لتقييد ميزات المتصفح غير الضرورية."),
    },
    "weak_hsts": {
        "en": ("A short HSTS max-age lets attackers downgrade to HTTP during the gap.",
               "Set max-age to at least 31536000 (1 year)."),
        "ar": ("مدة HSTS القصيرة تسمح للمهاجمين بالتخفيض إلى HTTP.",
               "اضبط max-age على 31536000 على الأقل (سنة واحدة)."),
    },
    "csp_unsafe_inline": {
        "en": ("unsafe-inline weakens XSS protection by allowing inline scripts.",
               "Replace 'unsafe-inline' with nonce-based or hash-based script loading."),
        "ar": ("unsafe-inline تضعف حماية XSS بالسماح بسكريبتات مضمنة.",
               "استبدل 'unsafe-inline' بتحميل سكريبتات مبني على nonce أو hash."),
    },
    "csp_unsafe_eval": {
        "en": ("unsafe-eval allows dynamic code execution, a common XSS vector.",
               "Remove 'unsafe-eval' and refactor code to avoid eval()."),
        "ar": ("unsafe-eval تسمح بتنفيذ كود ديناميكي، وهو مسار شائع لـ XSS.",
               "أزل 'unsafe-eval' وأعد كتابة الكود لتجنب eval()."),
    },
    "cookie_no_secure": {
        "en": ("The cookie is transmitted over unencrypted connections, exposing session data.",
               "Add the Secure flag to this cookie."),
        "ar": ("الكوكي يُرسل عبر اتصالات غير مشفرة، مما يكشف بيانات الجلسة.",
               "أضف علامة Secure لهذا الكوكي."),
    },
    "cookie_no_httponly": {
        "en": ("JavaScript can read this session cookie, increasing the impact of XSS.",
               "Add the HttpOnly flag to this cookie."),
        "ar": ("JavaScript يستطيع قراءة كوكي الجلسة هذا، مما يزيد خطورة XSS.",
               "أضف علامة HttpOnly لهذا الكوكي."),
    },
    "cookie_no_samesite": {
        "en": ("Without SameSite, the cookie is sent with cross-site requests, enabling CSRF.",
               "Add SameSite=Lax or SameSite=Strict to this cookie."),
        "ar": ("بدون SameSite، يُرسل الكوكي مع طلبات من مواقع أخرى، مما يتيح CSRF.",
               "أضف SameSite=Lax أو SameSite=Strict لهذا الكوكي."),
    },
    "mixed_content": {
        "en": ("Resources loaded over HTTP on an HTTPS page can be intercepted or modified.",
               "Change all resource URLs to HTTPS."),
        "ar": ("الموارد المحملة عبر HTTP على صفحة HTTPS يمكن اعتراضها أو تعديلها.",
               "غيّر كل عناوين الموارد إلى HTTPS."),
    },
    "sensitive_path_exposed": {
        "en": ("A sensitive file is publicly accessible, potentially revealing secrets or configuration.",
               "Block access to this path in the web server configuration."),
        "ar": ("ملف حساس متاح للعامة، قد يكشف أسرارًا أو إعدادات.",
               "امنع الوصول لهذا المسار في إعدادات خادم الويب."),
    },
    "admin_login_reachable": {
        "en": ("This is normal for many sites, but it lets anyone try passwords there.",
               "Limit the page to known addresses, or add two-step sign-in and a limit on attempts."),
        "ar": ("هذا طبيعي في مواقع كثيرة، لكنه يتيح لأي شخص تجربة كلمات المرور.",
               "اقصر الصفحة على عناوين معروفة، أو أضف تحققًا بخطوتين وحدًا لعدد المحاولات."),
    },
    "admin_page_reachable": {
        "en": ("If this is an admin tool, anyone who knows the address could use it. The scan cannot tell.",
               "Open each address in a private window and confirm that nothing is shown before signing in."),
        "ar": ("إن كانت هذه أداة إدارة فقد يستخدمها أي شخص يعرف العنوان، ولا يستطيع الفحص الجزم بذلك.",
               "افتح كل عنوان في نافذة خاصة وتأكد أنه لا يظهر شيء قبل تسجيل الدخول."),
    },
    "secret_in_source": {
        "en": ("What appears to be a secret or credential is visible in the page source.",
               "Remove sensitive data from client-visible code. Use environment variables."),
        "ar": ("ما يبدو أنه سر أو بيانات اعتماد مرئي في مصدر الصفحة.",
               "أزل البيانات الحساسة من الكود المرئي للعميل. استخدم متغيرات البيئة."),
    },
    "robots_missing": {
        "en": ("The site has no robots.txt file to control crawler access.",
               "Add a robots.txt file to manage search engine indexing."),
        "ar": ("الموقع لا يحتوي على ملف robots.txt للتحكم في وصول الزواحف.",
               "أضف ملف robots.txt لإدارة فهرسة محركات البحث."),
    },
    "robots_sensitive_paths": {
        "en": ("Disallow entries in robots.txt reveal internal or sensitive paths to attackers.",
               "Use authentication to protect sensitive paths instead of relying on robots.txt."),
        "ar": ("إدخالات Disallow في robots.txt تكشف مسارات داخلية أو حساسة للمهاجمين.",
               "استخدم المصادقة لحماية المسارات الحساسة بدلاً من الاعتماد على robots.txt."),
    },
    "robots_allows_all": {
        "en": ("All site content is available to crawlers with no restrictions.",
               "Review whether sensitive sections should be excluded from crawlers."),
        "ar": ("كل محتوى الموقع متاح للزواحف بدون قيود.",
               "راجع ما إذا كان يجب استثناء الأقسام الحساسة من الزواحف."),
    },
    "sitemap_sensitive_urls": {
        "en": ("The sitemap lists URLs that appear to be internal or administrative.",
               "Remove internal URLs from the sitemap and add authentication."),
        "ar": ("خريطة الموقع تعرض عناوين تبدو داخلية أو إدارية.",
               "أزل العناوين الداخلية من خريطة الموقع وأضف مصادقة."),
    },
    "sitemap_enumeration": {
        "en": ("The sitemap provides a directory of site pages for search engines.",
               "Ensure no internal or draft pages appear in the sitemap."),
        "ar": ("خريطة الموقع توفر دليلاً لصفحات الموقع لمحركات البحث.",
               "تأكد من عدم ظهور صفحات داخلية أو مسودات في خريطة الموقع."),
    },
    "form_insecure_action": {
        "en": ("Form data is sent over insecure HTTP from an HTTPS page, exposing user input.",
               "Change the form action to use HTTPS."),
        "ar": ("بيانات النموذج تُرسل عبر HTTP غير آمن من صفحة HTTPS، مما يكشف مدخلات المستخدم.",
               "غيّر عنوان النموذج ليستخدم HTTPS."),
    },
    "password_over_http": {
        "en": ("Passwords are transmitted in the clear and can be intercepted on the network.",
               "Serve login pages over HTTPS."),
        "ar": ("كلمات المرور تُرسل بشكل واضح ويمكن اعتراضها على الشبكة.",
               "قدّم صفحات تسجيل الدخول عبر HTTPS."),
    },
    "payment_over_http": {
        "en": ("Payment details are transmitted in the clear and can be intercepted.",
               "Serve payment pages over HTTPS."),
        "ar": ("تفاصيل الدفع تُرسل بشكل واضح ويمكن اعتراضها.",
               "قدّم صفحات الدفع عبر HTTPS."),
    },
    "form_no_csrf": {
        "en": ("Without CSRF protection, attackers can trick users into submitting this form.",
               "Add a CSRF token to protect against cross-site request forgery."),
        "ar": ("بدون حماية CSRF، يمكن للمهاجمين خداع المستخدمين لإرسال هذا النموذج.",
               "أضف رمز CSRF للحماية من تزوير الطلبات عبر المواقع."),
    },
    "password_autocomplete": {
        "en": ("The browser may store the password in its autocomplete cache.",
               'Set autocomplete="new-password" or "current-password" on the field.'),
        "ar": ("المتصفح قد يخزن كلمة المرور في ذاكرة الإكمال التلقائي.",
               'اضبط autocomplete="new-password" أو "current-password" على الحقل.'),
    },
    "deprecated_xss_protection": {
        "en": ("The deprecated X-XSS-Protection header can introduce vulnerabilities in older browsers.",
               "Set X-XSS-Protection: 0 and rely on Content-Security-Policy."),
        "ar": ("رأس X-XSS-Protection المُهمَل قد يُدخل ثغرات في متصفحات قديمة.",
               "اضبط X-XSS-Protection: 0 واعتمد على Content-Security-Policy."),
    },
    "server_version_disclosure": {
        "en": ("The server version helps attackers identify known vulnerabilities.",
               "Configure the web server to omit version numbers from the Server header."),
        "ar": ("إصدار الخادم يساعد المهاجمين على تحديد ثغرات معروفة.",
               "اضبط خادم الويب ليحذف أرقام الإصدار من رأس Server."),
    },
    "powered_by_disclosure": {
        "en": ("Revealing the technology stack helps attackers choose targeted exploits.",
               "Remove the X-Powered-By header."),
        "ar": ("الكشف عن مكدس التقنيات يساعد المهاجمين على اختيار استغلالات مستهدفة.",
               "أزل رأس X-Powered-By."),
    },
    "cert_expired": {
        "en": ("Visitors see a security warning and cannot trust the connection.",
               "Renew the SSL certificate immediately."),
        "ar": ("الزوار يرون تحذيرًا أمنيًا ولا يمكنهم الوثوق بالاتصال.",
               "جدّد شهادة SSL فورًا."),
    },
    "cert_expiring_soon": {
        "en": ("The certificate will expire soon, causing security warnings and downtime.",
               "Renew the SSL certificate before it expires."),
        "ar": ("الشهادة ستنتهي قريبًا، مما يسبب تحذيرات أمنية وتوقف.",
               "جدّد شهادة SSL قبل أن تنتهي."),
    },
    "cert_expiring": {
        "en": ("The certificate expires within a month.",
               "Plan SSL certificate renewal."),
        "ar": ("الشهادة تنتهي خلال شهر.",
               "خطط لتجديد شهادة SSL."),
    },
    "weak_tls_protocol": {
        "en": ("The server uses a deprecated TLS version that is known to be insecure.",
               "Configure the server to use TLS 1.2 or TLS 1.3 only."),
        "ar": ("الخادم يستخدم إصدار TLS مُهمَل معروف بأنه غير آمن.",
               "اضبط الخادم ليستخدم TLS 1.2 أو TLS 1.3 فقط."),
    },
    "cert_verification_failed": {
        "en": ("The SSL certificate could not be verified — visitors see a security warning.",
               "Ensure the SSL certificate is valid, not self-signed, and properly configured."),
        "ar": ("لم يمكن التحقق من شهادة SSL — الزوار يرون تحذيرًا أمنيًا.",
               "تأكد أن شهادة SSL صالحة وليست ذاتية التوقيع ومُعدَّة بشكل صحيح."),
    },
    # ---- Engine 04: Performance ----
    "slow_lcp": {
        "en": ("The largest visible element takes too long to appear, so visitors see a blank or incomplete page.",
               "Preload the hero image or key resource, reduce server response time, and remove render-blocking assets."),
        "ar": ("أكبر عنصر مرئي يستغرق وقتًا طويلاً للظهور، فيرى الزوار صفحة فارغة أو غير مكتملة.",
               "حمّل الصورة الرئيسية مسبقًا، قلل وقت استجابة الخادم، وأزل الأصول التي تمنع العرض."),
    },
    "slow_fcp": {
        "en": ("The page stays blank for too long before showing any content.",
               "Inline critical CSS, defer non-essential scripts, and reduce render-blocking resources."),
        "ar": ("الصفحة تبقى فارغة لفترة طويلة قبل عرض أي محتوى.",
               "أضف CSS الحرج مباشرة، أجّل السكريبتات غير الأساسية، وقلل الموارد التي تمنع العرض."),
    },
    "high_cls": {
        "en": ("Page elements shift around while loading, which is jarring and may cause misclicks.",
               "Set explicit width and height on images and embeds; avoid inserting content above existing content."),
        "ar": ("عناصر الصفحة تتحرك أثناء التحميل، مما يربك المستخدم وقد يسبب نقرات خاطئة.",
               "حدد العرض والارتفاع للصور والمضمنات؛ تجنب إدراج محتوى فوق محتوى موجود."),
    },
    "slow_ttfb": {
        "en": ("The server takes too long to start sending the page.",
               "Use caching, optimize database queries, or switch to a faster host or CDN."),
        "ar": ("الخادم يستغرق وقتًا طويلاً لبدء إرسال الصفحة.",
               "استخدم التخزين المؤقت، حسّن استعلامات قاعدة البيانات، أو انتقل لاستضافة أسرع أو CDN."),
    },
    "slow_page_load": {
        "en": ("The full page takes too long to load, hurting engagement and conversions.",
               "Reduce resource count and size, defer non-critical assets, and optimize server response."),
        "ar": ("الصفحة الكاملة تستغرق وقتًا طويلاً للتحميل، مما يؤثر على التفاعل والتحويلات.",
               "قلل عدد الموارد وحجمها، أجّل الأصول غير الحرجة، وحسّن استجابة الخادم."),
    },
    "heavy_page": {
        "en": ("The page downloads too much data, which is slow on mobile and costs metered users.",
               "Compress images, minify CSS/JS, enable gzip/brotli, and remove unused code."),
        "ar": ("الصفحة تحمّل بيانات كثيرة جدًا، وهذا بطيء على الهاتف ومكلف لمن يدفع حسب الاستخدام.",
               "اضغط الصور، صغّر CSS/JS، فعّل gzip/brotli، وأزل الكود غير المستخدم."),
    },
    "too_many_requests": {
        "en": ("Each HTTP request adds latency; too many slow the page down.",
               "Bundle scripts and stylesheets, use image sprites or SVGs, and lazy-load below-the-fold content."),
        "ar": ("كل طلب HTTP يضيف تأخيرًا؛ الكثير منها يبطئ الصفحة.",
               "اجمع السكريبتات والأنماط، استخدم صور مجمّعة أو SVG، وحمّل المحتوى غير المرئي كسولاً."),
    },
    "render_blocking_resources": {
        "en": ("These resources prevent the browser from showing anything until they finish loading.",
               "Add async or defer to non-critical scripts, and inline critical CSS."),
        "ar": ("هذه الموارد تمنع المتصفح من عرض أي شيء حتى اكتمال تحميلها.",
               "أضف async أو defer للسكريبتات غير الحرجة، وأضف CSS الحرج مباشرة."),
    },
    "large_dom": {
        "en": ("A large DOM slows rendering, increases memory use, and makes style calculations expensive.",
               "Use virtual scrolling for long lists and simplify deeply nested layouts."),
        "ar": ("DOM كبير يبطئ العرض ويزيد استخدام الذاكرة ويجعل حسابات الأنماط مكلفة.",
               "استخدم التمرير الافتراضي للقوائم الطويلة وبسّط التخطيطات العميقة."),
    },
    "deep_dom": {
        "en": ("Deep nesting makes style recalculation slower.",
               "Flatten the DOM — remove unnecessary wrapper elements."),
        "ar": ("التداخل العميق يبطئ إعادة حساب الأنماط.",
               "سطّح DOM — أزل عناصر التغليف غير الضرورية."),
    },
    "images_missing_dimensions": {
        "en": ("Images without explicit dimensions cause layout shifts when they load.",
               "Add width and height attributes to every <img> element."),
        "ar": ("الصور بدون أبعاد صريحة تسبب تحولات في التخطيط عند تحميلها.",
               "أضف سمات width و height لكل عنصر <img>."),
    },
    "images_oversized": {
        "en": ("Oversized images waste bandwidth — the browser downloads more than it displays.",
               "Serve images at the displayed size using srcset or responsive techniques."),
        "ar": ("الصور كبيرة الحجم تهدر النطاق الترددي — المتصفح يحمّل أكثر مما يعرض.",
               "قدّم الصور بحجم العرض باستخدام srcset أو تقنيات الاستجابة."),
    },
    "images_not_lazy": {
        "en": ("Loading all images eagerly delays the initial page render.",
               'Add loading="lazy" to images below the fold.'),
        "ar": ("تحميل كل الصور مباشرة يؤخر العرض الأولي للصفحة.",
               'أضف loading="lazy" للصور أسفل الطية.'),
    },
    "csp_no_default_src": {
        "en": ("Without default-src, resource types not explicitly covered are unrestricted.",
               "Add default-src 'self' as a baseline fallback."),
        "ar": ("بدون default-src، أنواع الموارد غير المحددة لا قيود عليها.",
               "أضف default-src 'self' كخط أساس."),
    },
    "csp_permissive_script_src": {
        "en": ("script-src allows dangerous sources like * or data:, defeating CSP XSS protection.",
               "Restrict script-src to specific trusted origins with nonces or hashes."),
        "ar": ("script-src يسمح بمصادر خطيرة مثل * أو data:، مما يبطل حماية XSS.",
               "قيّد script-src على أصول موثوقة مع nonces أو hashes."),
    },
    "csp_permissive_default_src": {
        "en": ("default-src is overly permissive, allowing any source.",
               "Tighten default-src to 'self' and add specific directives per resource type."),
        "ar": ("default-src متساهل جداً.", "شدّد default-src على 'self'."),
    },
    "csp_permissive_object_src": {
        "en": ("object-src allows dangerous sources enabling plugin attacks.",
               "Set object-src 'none' to block plugin content."),
        "ar": ("object-src يسمح بمصادر خطيرة.", "اضبط object-src 'none'."),
    },
    "csp_no_object_src": {
        "en": ("Without object-src 'none', plugin content can execute.",
               "Add object-src 'none' to your CSP."),
        "ar": ("بدون object-src 'none'، يمكن تنفيذ محتوى الإضافات.",
               "أضف object-src 'none'."),
    },
    "csp_no_base_uri": {
        "en": ("Without base-uri, injected <base> tags can redirect relative URLs.",
               "Add base-uri 'self' or 'none' to your CSP."),
        "ar": ("بدون base-uri، يمكن لعلامات <base> المحقونة إعادة توجيه URLs.",
               "أضف base-uri 'self' أو 'none'."),
    },
    "csp_no_frame_ancestors": {
        "en": ("Without frame-ancestors, the page can be framed on other sites (clickjacking).",
               "Add frame-ancestors 'self' or 'none'."),
        "ar": ("بدون frame-ancestors، يمكن تضمين الصفحة في مواقع أخرى.",
               "أضف frame-ancestors 'self' أو 'none'."),
    },
    "cors_wildcard_credentials": {
        "en": ("Wildcard CORS origin with credentials is invalid and signals a dangerous misconfiguration.",
               "Use an explicit allowed origin list; never combine * with credentials."),
        "ar": ("أصل CORS العام مع بيانات الاعتماد غير صالح وخطير.",
               "حدد قائمة أصول محددة؛ لا تجمع * مع بيانات الاعتماد."),
    },
    "cors_null_origin": {
        "en": ("The 'null' origin is forgeable via sandboxed iframes. Credentials with null enables data theft.",
               "Never allow null origin with credentials."),
        "ar": ("أصل 'null' يمكن تزويره. السماح به مع بيانات الاعتماد يتيح سرقة البيانات.",
               "لا تسمح أبداً بأصل null مع بيانات الاعتماد."),
    },
    "cors_third_party_credentials": {
        "en": ("Credentials shared with an external origin could expose sensitive user data.",
               "Verify the external origin is trusted. Do not reflect the Origin header."),
        "ar": ("مشاركة بيانات الاعتماد مع أصل خارجي قد تكشف بيانات المستخدم.",
               "تحقق من أن الأصل الخارجي موثوق."),
    },
    "cookie_broad_domain": {
        "en": ("Session cookie set on a parent domain is shared with all subdomains, enabling hijacking if any is compromised.",
               "Set the cookie domain to the specific host."),
        "ar": ("كوكي الجلسة على النطاق الأب يشاركه مع كل النطاقات الفرعية.",
               "اضبط نطاق الكوكي على المضيف المحدد."),
    },
    "missing_sri": {
        "en": ("Third-party script/stylesheet lacks SRI. A compromised CDN could inject malicious code.",
               "Add an integrity attribute with a SHA-256/384/512 hash."),
        "ar": ("سكريبت أو ملف أنماط خارجي بدون SRI. اختراق CDN قد يحقن كود خبيث.",
               "أضف سمة integrity مع هاش SHA."),
    },
    "sql_error_disclosure": {
        "en": ("Database error messages reveal schema info and may indicate SQL injection (OWASP A03).",
               "Show generic error pages in production; log details server-side only."),
        "ar": ("رسائل خطأ قاعدة البيانات تكشف معلومات البنية وقد تشير لثغرة SQL injection.",
               "اعرض صفحات خطأ عامة في الإنتاج."),
    },
    "stack_trace_disclosure": {
        "en": ("Stack traces reveal internal paths and library versions (OWASP A05).",
               "Disable debug mode in production. Use custom error pages."),
        "ar": ("تتبع المكدس يكشف المسارات الداخلية وإصدارات المكتبات.",
               "عطّل وضع التصحيح في الإنتاج."),
    },
    "open_redirect_risk": {
        "en": ("URL parameter contains an external URL — potential open redirect (OWASP A01).",
               "Validate redirect targets against an allowlist of internal paths."),
        "ar": ("معامل URL يحتوي على عنوان خارجي — خطر إعادة توجيه مفتوح.",
               "تحقق من أهداف إعادة التوجيه ضد قائمة مسموح بها."),
    },
}


# A run of code or Latin words inside Arabic text, without the punctuation that ends the sentence.
_LATIN = re.compile(r"[<A-Za-z][!-~…]*(?: [!-~…]+)*(?<![.,:])")


def _isolate(text: str) -> str:
    """Wrap code in Unicode isolates so ``max-width: 100%`` keeps its order in a right-to-left sentence."""
    return _LATIN.sub(lambda m: f"\u2068{m[0]}\u2069", text)


from .agent.texts import FIXES as _AGENT  # noqa: E402

FIXES.update(_AGENT)


def advice(kind: str, lang: str) -> dict:
    entry = FIXES.get(kind, {}).get(lang)
    if not entry:
        return {}
    why, fix = map(_isolate, entry) if lang == "ar" else entry
    return {"why": why, "fix": fix}
