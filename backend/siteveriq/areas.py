"""The report in 16 areas: what was measured, what was not and why, and a score that anyone can recalculate.

Rules (METHOD names them; change it when they change, so that scores of two methods are never compared):

* A check counts as passed only when it ran (RunContext.did) and found nothing. What did not run is unknown, never good.
* score of an area  = weight of the checks that passed / weight of the checks that ran, times the limit that its worst open problem
  sets (CAPS; 100 without one). So every repair moves it. It is withheld below MIN_COVERAGE of the area's weight.
* overall score     = the mean of the area scores by area weight, never above the limit of the worst open problem (OVERALL_CAPS). It is withheld unless the scan finished, every area of ordinary
  browsing has a score, and enough of the known pages were examined.
* Opinions of a model, marks of people, notes and suggestions never change a score.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from . import ledger
from .checks import path_of
from .messages import engine_of
from .sources import FRESH_S, MIN_VISITORS

METHOD = "areas-1"
OVERALL_CAPS = {"critical": 49, "high": 79}  # a good mean must not hide one grave problem
CAPS = {"critical": 30, "high": 59, "medium": 89, "low": 97}
MIN_COVERAGE = 60  # percent of an area's weight that must have been checked
ENOUGH_PAGES, ENOUGH_SHARE = 20, 50  # pages, or percent of the known pages
BROWSING = ("navigation", "ux", "performance", "search", "accessibility", "devices", "content", "security")
FIRST = ("workflows", "navigation", "api", "database", "infrastructure", "accessibility", "content", "devices", "ux", "security", "performance", "search")  # at equal severity
SEVERITY = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SURE = {"confirmed": 0, "regression": 0, "unverified": 1, "suspected": 2}


@dataclass(frozen=True)
class Check:
    id: str
    weight: int
    en: str
    ar: str
    group: str = ""  # what must have run: a group of RunContext.did, or "site:tls" for a check of the whole site
    kinds: tuple[str, ...] = ()
    needs: Callable[[dict], bool] | None = None  # is there anything on this page to check?
    notes: bool = False  # a note (info) counts here: the check is about exactly that


@dataclass(frozen=True)
class Area:
    id: str
    weight: int
    en: str
    ar: str
    checks: tuple[Check, ...] = ()
    group: str = "browse"  # browse, lab, connect or watch
    limit: tuple[str, str] = field(default=("", ""))  # what the area never shows, whatever ran


def k(text: str) -> tuple[str, ...]:
    return tuple(text.split())


_C = Check
AREAS: tuple[Area, ...] = (
    Area("navigation", 15, "Navigation and errors", "التنقل والأخطاء", (
        _C("pages", 5, "Pages open without an error", "الصفحات تفتح بلا خطأ", "page", k("http_5xx http_4xx_page")),
        _C("links", 5, "Links lead somewhere", "الروابط تؤدي إلى صفحات تعمل", "links", k("broken_link")),
        _C("scripts", 3, "No script stops with an error", "لا يتوقف أي سكريبت بخطأ", "page", k("js_error")),
        _C("files", 3, "Pictures, styles and scripts load", "الصور والتنسيقات والسكريبتات تُحمّل", "page", k("broken_resource image_unreadable")),
        _C("controls", 3, "Buttons and the Back key do what they say", "الأزرار وزر الرجوع تفعل ما تقول", "done:pressing", k("agent_dead_control agent_opens_other agent_tab_wrong agent_back_broken agent_no_effect agent_silent_error agent_file_broken agent_file_empty agent_file_other agent_moves_alone agent_swap_partial agent_form_stuck")),
        _C("anchors", 1, "Links inside a page have a target", "الروابط داخل الصفحة لها وجهة", "quality", k("dead_anchor")),
        _C("console", 1, "No errors in the browser's console", "لا أخطاء في وحدة تحكم المتصفح", "page", k("console_error")))),
    Area("ux", 10, "Layout and reading", "الشكل وسهولة القراءة", (
        _C("overlap", 3, "Texts do not cover each other", "النصوص لا يغطي بعضها بعضًا", "layout", k("text_overlap agent_overlap")),
        _C("cut_controls", 3, "Buttons are not cut off", "الأزرار غير مقطوعة", "layout", k("control_cut")),
        _C("cut_text", 1, "Texts are not cut off", "النصوص غير مقطوعة", "layout", k("text_cut")),
        _C("jumping", 3, "The page does not jump while loading", "الصفحة لا تقفز أثناء التحميل", "performance", k("layout_shift high_cls")),
        _C("waiting", 2, "Nothing waits for ever, and empty results say so", "لا انتظار بلا نهاية، والنتائج الفارغة موضحة", "done:waiting", k("agent_loading agent_empty_silent"))),
         limit=("Taste and persuasion are not measured: only faults that can be shown.", "الذوق والإقناع لا يُقاسان: تظهر هنا العيوب التي يمكن إثباتها فقط.")),
    Area("performance", 10, "Speed in our test browser", "السرعة في متصفح الاختبار", (
        _C("main_content", 5, "The main content appears in time", "المحتوى الأساسي يظهر في وقت مناسب", "performance", k("slow_lcp slow_fcp")),
        _C("server", 3, "The server answers quickly", "الخادم يرد بسرعة", "performance", k("slow_ttfb")),
        _C("loading", 3, "The page finishes loading in time", "الصفحة يكتمل تحميلها في وقت مناسب", "performance", k("slow_page_load")),
        _C("size", 2, "The page is not too heavy", "الصفحة ليست ثقيلة", "performance", k("heavy_page too_many_requests")),
        _C("pictures", 2, "Pictures have a fitting size", "الصور بحجم مناسب", "performance", k("image_oversized images_oversized images_not_lazy images_missing_dimensions"), lambda f: f["parts"].get("images", 1) > 0),
        _C("building", 1, "Nothing holds up drawing the page", "لا شيء يعطل رسم الصفحة", "performance", k("render_blocking_resources large_dom deep_dom"))),
         limit=("One load of each page in our browser, without files of other sites. The times of your visitors need measurements from real visits.",
                "تحميل واحد لكل صفحة في متصفحنا ودون ملفات المواقع الأخرى. أزمنة زوارك تحتاج إلى قياس من زيارات حقيقية.")),
    Area("search", 10, "Readiness for search engines", "الجاهزية لمحركات البحث", (
        _C("title", 3, "Every page has a title of its own", "لكل صفحة عنوان خاص بها", "quality", k("a11y_title seo_title_duplicate")),
        _C("indexable", 5, "The home page may appear in search", "يمكن للصفحة الرئيسية أن تظهر في البحث", "quality", k("seo_noindex")),
        _C("canonical", 3, "Pages name the right original address", "الصفحات تشير إلى عنوانها الأصلي الصحيح", "quality", k("seo_canonical_wrong")),
        _C("description", 2, "Every page describes itself", "لكل صفحة وصف خاص بها", "quality", k("seo_description seo_description_duplicate"), notes=True),
        _C("heading", 2, "Every page has a main heading", "لكل صفحة عنوان رئيسي", "quality", k("seo_h1"), notes=True),
        _C("languages", 2, "Language versions point to each other", "نسخ اللغات تشير إلى بعضها", "quality", k("seo_language_link"), lambda f: bool(f["search"].get("alternates"))),
        _C("data", 2, "Structured data can be read", "البيانات المنظمة قابلة للقراءة", "quality", k("seo_data_broken"), lambda f: bool((f["search"].get("jsonld") or {}).get("blocks"))),
        _C("robots", 1, "robots.txt lets search engines in", "ملف robots.txt يسمح لمحركات البحث", "site:robots", k("robots_missing robots_allows_all"), notes=True),
        _C("sitemap", 1, "There is a sitemap", "توجد خريطة للموقع", "site:sitemap", k("seo_sitemap_missing sitemap_enumeration"), notes=True)),
         limit=("This is not a ranking: nobody can read a position in search results from a visit.", "هذا ليس ترتيبًا: لا يمكن معرفة موضعك في نتائج البحث من زيارة للموقع.")),
    Area("accessibility", 15, "Accessibility", "سهولة الوصول", (
        _C("names", 5, "Buttons and links have a name", "الأزرار والروابط لها أسماء", "page", k("a11y_unnamed_control")),
        _C("labels", 5, "Fields have a label", "الحقول لها تسميات", "page", k("a11y_field_label"), lambda f: f["fields"] > 0),
        _C("keyboard", 5, "Everything works with the keyboard", "كل شيء يعمل بلوحة المفاتيح", "keyboard", k("a11y_focus_hidden a11y_keyboard_trap a11y_mouse_only agent_no_keyboard agent_dialog_keyboard agent_hover_only agent_tab_jumps")),
        _C("rules", 5, "Automatic WCAG rules (axe-core)", "قواعد WCAG الآلية (axe-core)", "axe", k("a11y_rule")),
        _C("contrast", 3, "Texts stand out from their background", "النصوص واضحة فوق خلفيتها", "quality", k("a11y_contrast agent_colour_only")),
        _C("alt", 3, "Pictures have a description", "الصور لها وصف", "page", k("a11y_img_alt"), lambda f: f["parts"].get("images", 1) > 0 or f["no_alt"] > 0),
        _C("zoom", 3, "The page may be enlarged", "يمكن تكبير الصفحة", "quality", k("mobile_zoom_blocked")),
        _C("language", 2, "Pages say which language they are in", "الصفحات تحدد لغتها", "page", k("a11y_lang"))),
         limit=("Automatic checks find only part of the barriers. A test by people with disabilities is not replaced by this.",
                "الفحوص الآلية تجد بعض العوائق فقط، ولا تغني عن تجربة أشخاص ذوي إعاقة.")),
    Area("devices", 10, "Phones, tablets and browsers", "الهواتف والأجهزة اللوحية والمتصفحات", (
        _C("phone", 5, "The page fits a phone", "الصفحة تناسب الهاتف", "layout", k("mobile_overflow")),
        _C("viewport", 5, "The page adapts to small screens", "الصفحة تتكيف مع الشاشات الصغيرة", "quality", k("mobile_viewport")),
        _C("tablet", 3, "The page fits a tablet", "الصفحة تناسب الجهاز اللوحي", "layout", k("tablet_overflow")),
        _C("firefox", 2, "The page works in Firefox", "الصفحة تعمل في Firefox", "browser:firefox"),
        _C("safari", 2, "The page works in Safari's engine", "الصفحة تعمل في محرك Safari", "browser:webkit"))),
    Area("content", 10, "Texts and languages", "النصوص واللغات", (
        _C("leaks", 3, "No program text shows through", "لا يظهر نص برمجي للزائر", "quality", k("content_leak agent_raw_code agent_tech_text agent_garbled")),
        _C("placeholder", 3, "No filler text is left", "لا نص تجريبي متبقٍ", "quality", k("content_placeholder")),
        _C("language", 5, "Pages are in the language they declare", "الصفحات باللغة التي تعلنها", "quality", k("content_language agent_untranslated agent_lang_wrong agent_language_home agent_text_replaced")),
        _C("direction", 5, "Arabic runs from right to left", "العربية من اليمين إلى اليسار", "page", k("i18n_rtl agent_direction agent_number_reversed agent_ends_reversed agent_steps_mirrored"), lambda f: str(f["lang"]).lower().startswith("ar"))),
         limit=("Whether a text is true, or a translation is good, needs a person.", "صحة النص وجودة الترجمة تحتاجان إلى إنسان.")),
    Area("security", 15, "Visible security settings", "إعدادات الأمان الظاهرة", (
        _C("https", 5, "The connection is encrypted", "الاتصال مشفر", "site:tls", k("no_https cert_expired cert_expiring_soon cert_expiring cert_verification_failed weak_tls_protocol missing_hsts weak_hsts")),
        _C("mixed", 3, "Nothing is loaded without encryption", "لا شيء يُحمّل دون تشفير", "security", k("mixed_content insecure_form insecure_password form_insecure_action password_over_http payment_over_http")),
        _C("exposed", 5, "No private file or data is public", "لا ملف أو بيانات خاصة متاحة للجميع", "site:paths", k("sensitive_path_exposed admin_login_reachable admin_page_reachable robots_sensitive_paths sitemap_sensitive_urls agent_file_open agent_open_data")),
        _C("secrets", 5, "No key or error detail stands in the page", "لا مفاتيح ولا تفاصيل أخطاء في الصفحة", "security", k("secret_in_source sql_error_disclosure stack_trace_disclosure agent_secret_shown agent_person_shown agent_addresses_shown agent_name_shown")),
        _C("policy", 3, "A content policy limits foreign scripts", "سياسة محتوى تقيد السكريبتات الغريبة", "headers", k("missing_csp csp_*")),
        _C("headers", 3, "Protective headers are set", "رؤوس الحماية مضبوطة", "headers", k("missing_xcto missing_xfo missing_referrer_policy missing_permissions_policy deprecated_xss_protection")),
        _C("cookies", 3, "Cookies are protected", "ملفات الارتباط محمية", "security", k("cookie_*")),
        _C("sharing", 3, "Other sites cannot read along", "لا تستطيع المواقع الأخرى قراءة بياناتك", "headers", k("cors_*")),
        _C("forms", 3, "Forms are protected against misuse", "النماذج محمية من إساءة الاستخدام", "security", k("form_no_csrf password_autocomplete open_redirect_risk agent_markup"), lambda f: f["parts"].get("forms", 1) > 0),
        _C("access", 5, "Accounts see only what is theirs", "كل حساب يرى ما يخصه فقط", "roles", k("agent_access agent_idor agent_logout agent_file_role agent_private_shown")),
        _C("foreign", 2, "Foreign scripts are pinned", "السكريبتات الخارجية مثبتة ببصمة", "security", k("missing_sri")),
        _C("versions", 1, "The server does not tell its version", "الخادم لا يعلن إصداره", "headers", k("server_version_disclosure powered_by_disclosure"))),
         limit=("Only what any visitor can see. This is no penetration test.", "ما يراه أي زائر فقط، وليس اختبار اختراق.")),
    Area("workflows", 15, "Functions and calculations", "الوظائف والحسابات", (
        _C("totals", 5, "Totals, discounts and counts are right", "الإجماليات والخصومات والأعداد صحيحة", "done:totals", k("business_logic_* agent_total_mismatch agent_sum_wrong agent_percent_wrong agent_total_moved agent_currency agent_threshold agent_badge_wrong agent_count_stale agent_tile_wrong agent_detail_differs agent_period_differs agent_table_file agent_file_incomplete agent_total_partial agent_time_differs agent_late_early agent_unit_ignored")),
        _C("accepts", 5, "Forms accept good data", "النماذج تقبل البيانات الصحيحة", "done:accepts", k("form_submit_error agent_letters agent_example_refused agent_digits_ignored agent_field_ignored agent_input_lost agent_choice_lost agent_sent_twice agent_not_returned agent_way_matters agent_extra_kept agent_step_lost agent_comma_ignored agent_file_ending agent_import_short")),
        _C("refuses", 4, "Forms refuse bad data", "النماذج ترفض البيانات الخاطئة", "done:refuses", k("form_required_not_enforced agent_invalid_accepted agent_required_ignored agent_limit_ignored agent_declined_ok agent_closed_form agent_closed_day agent_weekday agent_code_wrong agent_code_repeat agent_vote_repeat")),
        _C("finding", 3, "Search, filters and sorting give the right list", "البحث والتصفية والترتيب تعطي القائمة الصحيحة", "done:finding", k("agent_search_* agent_filter_* agent_sort_wrong agent_pages_repeat agent_sort_one_way agent_typing_race agent_choice_reset")),
        _C("keeping", 5, "What is saved stays saved", "ما يُحفظ يبقى محفوظًا", "done:keeping", k("agent_not_saved agent_undone agent_forgotten agent_bag_lost agent_removed_more agent_removed_other agent_marks_lost agent_false_success agent_promise_broken agent_rule_ignored agent_house_rule agent_list_stale agent_state_differs agent_time_wrong agent_still_offered agent_old_left agent_finished_changed agent_empty_kept agent_zero_lost agent_failed_stored agent_edit_added agent_judged"))), group="lab"),
    Area("api", 5, "API reliability", "موثوقية واجهة البرمجة (API)", group="connect"),
    Area("database", 5, "Database health", "صحة قاعدة البيانات", group="connect"),
    Area("infrastructure", 5, "Servers and hosting", "الخوادم والاستضافة", group="connect"),
    Area("conversion", 0, "Visitors who finish", "الزوار الذين يكملون", group="connect",
         limit=("Counts show where visitors leave, not why.", "الأعداد توضح أين يغادر الزوار، لا لماذا.")),
    Area("competitors", 0, "Comparison with competitors", "المقارنة بالمنافسين", group="connect",
         limit=("Only the public numbers that you supplied, with their device, number of loads and time.", "الأرقام العامة التي قدمتها فقط، مع الجهاز وعدد مرات التحميل والوقت.")),
    Area("monitoring", 0, "Continuous monitoring", "المراقبة المستمرة", group="watch"),
    Area("defender", 0, "Auto Defender", "الحماية التلقائية", group="watch"),
)
BY_ID = {a.id: a for a in AREAS}
NAMES = {a.id: {"en": a.en, "ar": a.ar} for a in AREAS}
CHECKS = {c.id + "@" + a.id: (a, c) for a in AREAS for c in a.checks}
IGNORED = {"egress_blocked"}  # our own limit, no fault of the site

STATES = {"measured": ("Measured", "تم القياس"), "partial": ("Partly measured", "قياس جزئي"), "connect": ("Needs a connection", "يحتاج إلى ربط"),
          "unavailable": ("Not available", "غير متاح"), "not_applicable": ("Does not apply", "لا ينطبق")}
RESULTS = {"passed": ("Passed", "ناجح"), "failed": ("Problem found", "فيه مشكلة"), "unclear": ("Unclear", "غير محسوم"),
           "not_run": ("Not checked", "لم يُفحص"), "not_applicable": ("Nothing to check", "لا يوجد ما يُفحص")}
WHY = {
    "unfinished": ("The scan did not reach its end.", "الفحص لم يصل إلى نهايته."),
    "no_record": ("This scan is older than the report: it did not note which checks ran.", "هذا الفحص أقدم من التقرير، ولم يسجل الفحوص التي أُجريت."),
    "not_reached": ("This did not run on any page.", "لم يُجرَ هذا على أي صفحة."),
    "failed": ("It was tried and gave no usable answer.", "جُرّب ولم يعط إجابة صالحة."),
    "time": ("The time of the scan ran out first.", "انتهى وقت الفحص قبله."),
    "answers_everything": ("The site answers every address, so a real file cannot be told apart.", "يستجيب الموقع لأي عنوان، فلا يمكن تمييز الملف الحقيقي."),
    "no_certificate": ("This address has no encrypted connection to look at.", "لا يوجد اتصال مشفر في هذا العنوان لفحصه."),
    "missed_pages": ("It is missing for some of the pages.", "ينقص بعض الصفحات."),
    "some_silent": ("Some links gave no answer.", "بعض الروابط لم ترد."),
    "read_only": ("A live site is only read: no form was sent. Scan a copy of the site with test data to check this.", "الموقع المنشور يُقرأ فقط ولم يُرسل أي نموذج. افحص نسخة من الموقع ببيانات تجريبية لفحص هذا."),
    "no_tests": ("This kind of scan does not try it, or found nothing to try it on. Choose the autonomous scan for more.", "هذا النوع من الفحص لا يجربه، أو لم يجد ما يجربه عليه. اختر الفحص الذاتي للمزيد."),
    "no_accounts": ("It needs two test accounts on a copy of the site.", "يحتاج إلى حسابين تجريبيين على نسخة من الموقع."),
    "one_browser": ("The scan used Chromium only.", "استخدم الفحص متصفح Chromium فقط."),
    "opinion": ("Only an AI model says so; nothing measured proves it.", "قاله نموذج ذكاء اصطناعي فقط، ولا يوجد قياس يثبته."),
    "settled": ("This scan saw it. Your team marked it as no problem, or a later check found it fixed. Neither changes the score of this scan; a new scan does.",
                "رآها هذا الفحص. فريقك اعتبرها ليست مشكلة، أو وجدها فحص لاحق قد أُصلحت. لا يغيّر ذلك درجة هذا الفحص، بل فحص جديد."),
    "little": ("Too little of this area was checked for a score.", "ما فُحص من هذا القسم قليل ولا يكفي لدرجة."),
    "no_api": ("Describe your API's public addresses and expected answers to have them checked.", "صف عناوين الـAPI العامة وإجاباتها المتوقعة ليتم فحصها."),
    "no_database": ("Connect read-only totals of your database. No rows are ever asked for.", "اربط أرقامًا إجمالية من قاعدة بياناتك للقراءة فقط. لا نطلب أي صفوف."),
    "no_infrastructure": ("Connect the load and uptime numbers of your servers.", "اربط أرقام الحمل والتشغيل لخوادمك."),
    "no_conversion": ("Connect the visitor numbers of your sales steps, counted with consent.", "اربط أعداد الزوار في خطوات البيع، محسوبة بموافقتهم."),
    "no_competitors": ("Choose competitors and supply their public numbers.", "اختر المنافسين وقدّم أرقامهم العامة."),
    "no_monitoring": ("Monitoring is not switched on for this site.", "المراقبة غير مفعلة لهذا الموقع."),
    "no_defender": ("No protection was applied through IronEye.", "لم تُطبق أي حماية عبر IronEye."),
    "stale": ("The connected numbers are older than a day, so they say nothing about today.", "الأرقام المرتبطة أقدم من يوم، فلا تدل على حال اليوم."),
    "no_value": ("This number was not supplied.", "لم يُقدَّم هذا الرقم."),
    "no_answer": ("There was no answer, so nothing is known.", "لم يصل رد، فلا شيء معروف."),
    "on_device": ("The scan ran on your own computer, which does not call the API.", "جرى الفحص على جهازك، وهو لا يتصل بالـAPI."),
    "few_visitors": (f"Fewer than {MIN_VISITORS} visitors: too few to say anything.", f"أقل من {MIN_VISITORS} زائر: عدد لا يكفي لاستنتاج."),
    "no_score": ("There is no general right value, so this area has no score.", "لا توجد قيمة صحيحة عامة، لذلك لا درجة لهذا القسم."),
    "silent": ("The program on your server is silent, so nothing is known now.", "البرنامج على خادمك لا يرد، فلا شيء معروف الآن."),
    "paused": ("Monitoring is paused or its last check is too old.", "المراقبة متوقفة أو آخر فحص لها قديم."),
}
WITHHELD = {
    "unfinished": WHY["unfinished"],
    "no_record": WHY["no_record"],
    "area": ("Too little was checked in: {areas}.", "ما فُحص قليل في: {areas}."),
    "pages": (f"{{pages}} of {{known}} known pages were examined. A score needs {ENOUGH_PAGES} pages or {ENOUGH_SHARE}% of them.",
              f"فُحصت {{pages}} من {{known}} صفحة معروفة. الدرجة تحتاج إلى {ENOUGH_PAGES} صفحة أو {ENOUGH_SHARE}% منها."),
}


def area_of(kind: str) -> tuple[Area, Check] | None:
    """Where a finding belongs. tests/test_areas.py holds every kind against this."""
    if kind in IGNORED:
        return None
    for a, c in CHECKS.values():
        if kind in c.kinds:
            return a, c
    for a, c in CHECKS.values():
        if any(x.endswith("*") and kind.startswith(x[:-1]) for x in c.kinds):
            return a, c
    other = {"security": "secrets@security", "performance": "loading@performance"}.get(engine_of(kind), "keeping@workflows" if kind.startswith("agent_") else "pages@navigation")
    return CHECKS[other]


def _two(pair: tuple[str, str], **v) -> dict:
    return {"en": pair[0].format(**v), "ar": pair[1].format(**v)}


def _done(steps: list[dict]) -> dict[str, int]:
    """Which functions were really tried, and how often, read from the steps of the scan."""
    n = dict.fromkeys(("totals", "accepts", "refuses", "finding", "keeping", "pressing", "waiting"), 0)
    for s in steps:
        act, out = s["action"], s["outcome"]
        kind, variant = act.get("type"), act.get("variant")
        n["totals"] += bool(out.get("calculated") or kind == "calc" or any("sum of line totals" in str(x) for x in out.get("passed_checks") or []))
        n["accepts"] += variant in ("valid", "i18n") or kind in ("form", "letters", "goal", "collect", "many")
        n["refuses"] += variant == "missing" or kind in ("bad", "limit")
        n["finding"] += kind in ("search", "filter", "sort", "range", "pages", "tile", "column")
        n["keeping"] += kind in ("back", "collect", "many", "marks", "untick", "goal")
        n["pressing"] += kind in ("click", "back", "tile", "file")
        n["waiting"] += kind in ("click", "search", "filter")
    return n


def _ran(c: Check, x: dict, steps_done: dict, roles: set[str]) -> tuple[int, int, str]:
    """(pages where it ran, pages where there was something to check, why not)."""
    pages, group = x["pages"], c.group
    if group.startswith("site:"):
        return (1, 1, "") if group[5:] in x["site"] else (0, 1, "no_certificate" if group == "site:tls" and x["plain"] else "not_reached")
    if group.startswith("browser:"):
        return 0, 1, "one_browser"
    if group.startswith("done:"):
        n = steps_done[group[5:]]
        return (n, n, "") if n else (0, 1, "read_only" if x["read_only"] and group not in ("done:pressing", "done:waiting") else "no_tests")
    if not pages:
        return 0, 1, "not_reached"
    if group == "roles":
        return (len(roles), len(roles), "") if len(roles) > 1 else (0, 1, "no_accounts")
    if group == "links":
        n = x["links"]
        return n["answered"], n["answered"] + n["silent"], "some_silent" if n["silent"] else ""
    fit = [p for p in pages if c.needs is None or c.needs(_facts(p))]
    # Counted as in the scope of the report: /list?page=2 and the same page for another role are one page.
    ran, all_ = (len({urlsplit(p["url"]).path for p in some}) for some in ([p for p in fit if group in p["ran"]], fit))
    return ran, all_, "" if ran == all_ else "missed_pages" if ran else "not_reached"


def _facts(p: dict) -> dict:
    f = p["facts"]
    search = f.get("search") or {}
    return {"fields": 0, "no_alt": 0, "lang": "", **f, "search": search, "parts": search.get("parts") or {}}


def _measured(a: Area, x: dict, by_check: dict, steps: list[dict], missing: dict, roles: set[str]) -> list[dict]:
    done, out = _done(steps), []
    for c in a.checks:
        found = by_check.get((a.id, c.id), [])
        counts = [f for f in found if f["severity"] != "info" or c.notes]
        proved = [f for f in counts if f["standing"] != "suspected"]
        ran, fit, why = _ran(c, x, done, roles)
        if proved:
            settled = all(f["standing"] in ("false_positive", "fixed") for f in proved)
            result, why, ran, fit = "failed", "settled" if settled else "", max(ran, 1), max(fit, 1)
        elif any(f["standing"] == "suspected" for f in counts):
            result, why = "unclear", "opinion"
        elif fit == 0:
            result, why = "not_applicable", ""
        elif ran == 0:
            group = c.group.removeprefix("site:")
            result, why = "not_run", missing.get(group) or why
        else:
            result = "passed" if ran * 2 >= fit else "unclear"  # most pages without an answer: nobody knows
        out.append({"id": c.id, "weight": c.weight, "text": _two((c.en, c.ar)), "result": result, "pages": ran, "of": max(fit, ran), "why": why,
                    "findings": [f["fingerprint"] for f in found], "worst": min((f["severity"] for f in proved), key=SEVERITY.get, default=None)})
    return out


def _close(a: Area, checks: list[dict], why: list[str], numbers: list[dict] | None = None, state: str | None = None, scored: bool = True) -> dict:
    """Counts, coverage and score of one area."""
    count = {r: sum(c["result"] == r for c in checks) for r in RESULTS}
    fit = sum(c["weight"] for c in checks if c["result"] != "not_applicable")
    ran = sum(c["weight"] for c in checks if c["result"] in ("passed", "failed"))
    good = sum(c["weight"] for c in checks if c["result"] == "passed")
    coverage = round(100 * ran / fit) if fit else 0
    score = cap = None
    if scored and ran and coverage >= MIN_COVERAGE:
        worst = min((c["worst"] for c in checks if c["worst"]), key=SEVERITY.get, default=None)
        cap = CAPS.get(worst) if worst else None
        score = round((cap or 100) * good / ran)
    elif scored and ran:
        why = ["little", *why]
    reasons = list(dict.fromkeys([*why, *(c["why"] for c in checks if c["why"] and c["result"] in ("not_run", "unclear"))]))
    if state is None:
        state = "not_applicable" if checks and not fit else "unavailable" if not ran else "measured" if ran == fit else "partial"
    return {"id": a.id, "weight": a.weight, "group": a.group, "name": {"en": a.en, "ar": a.ar}, "state": state, "state_text": _two(STATES[state]),
            "score": score, "limited_to": cap, "coverage": coverage, "counts": count, "checks": checks, "numbers": numbers or [],
            "reasons": [{"id": r, "text": _two(WHY[r])} for r in reasons], "limit": _two(a.limit) if a.limit[0] else None,
            "findings": list(dict.fromkeys(f for c in checks for f in c["findings"]))}


def _rule(id_: str, weight: int, en: str, ar: str, value, well: bool | None, severity: str = "medium", why: str = "no_value") -> dict:
    result = "not_run" if well is None else "passed" if well else "failed"
    return {"id": id_, "weight": weight, "text": {"en": en, "ar": ar}, "result": result, "pages": int(well is not None), "of": 1, "why": why if well is None else "",
            "findings": [], "worst": severity if well is False else None, "value": value}


def _under(d: dict, key: str, limit: float) -> bool | None:
    return None if d.get(key) is None else d[key] <= limit


def connected(a: Area, used: dict, x: dict, now: float) -> dict:
    """The areas that rest on what the customer supplied."""
    kind = {"conversion": "funnel"}.get(a.id, a.id)
    if kind not in used:
        return _close(a, [], [f"no_{a.id}"], state="connect", scored=False)
    d = used[kind]["data"]
    if a.id == "api":
        calls = x.get("api")
        if calls is None:
            return _close(a, [], ["on_device" if x.get("device") else "not_reached"], state="unavailable", scored=False)
        rows = [_rule(f"call:{c['path']}", 3, f"{c['path']} answers as documented", f"‏{c['path']} يرد كما هو موثق", f"HTTP {c['status']}, {c['ms']} ms" + (f", - {', '.join(c['missing'])}" if c["missing"] else ""),
                      c["well"], "high" if (c["status"] or 0) >= 500 else "medium", "no_answer") for c in calls]
        return _close(a, rows, [])
    if a.id in ("database", "infrastructure") and now - d["at"] > FRESH_S:
        return _close(a, [], ["stale"], state="unavailable", scored=False)
    if a.id == "database":
        share = round(100 * d["connections_used"] / d["connections_max"], 1) if d.get("connections_used") is not None and d.get("connections_max") else None
        backup = round((now - d["last_backup_at"]) / 3600, 1) if d.get("last_backup_at") else None
        return _close(a, [
            _rule("backup", 5, "The last backup is at most 24 hours old", "آخر نسخة احتياطية عمرها 24 ساعة على الأكثر", backup, None if backup is None else backup <= 24, "high"),
            _rule("connections", 3, "At most 80% of the connections are in use", "المستخدم من الاتصالات 80% على الأكثر", share, None if share is None else share <= 80),
            _rule("disk", 3, "At most 85% of the disk is full", "الممتلئ من القرص 85% على الأكثر", d.get("disk_percent"), _under(d, "disk_percent", 85), "high"),
            _rule("cache", 2, "At least 90% of reads come from memory", "90% من القراءات على الأقل من الذاكرة", d.get("cache_hit_percent"), None if d.get("cache_hit_percent") is None else d["cache_hit_percent"] >= 90, "low"),
            _rule("slow", 2, "At most 10 slow queries an hour", "10 استعلامات بطيئة في الساعة على الأكثر", d.get("slow_queries_per_hour"), _under(d, "slow_queries_per_hour", 10), "low"),
            _rule("lag", 2, "The copy is at most 30 seconds behind", "النسخة المتزامنة متأخرة 30 ثانية على الأكثر", d.get("replication_lag_s"), _under(d, "replication_lag_s", 30))], [])
    if a.id == "infrastructure":
        return _close(a, [
            _rule("uptime", 5, "The servers ran at least 99.9% of the time", "عملت الخوادم 99.9% من الوقت على الأقل", d.get("uptime_percent"), None if d.get("uptime_percent") is None else d["uptime_percent"] >= 99.9, "high"),
            _rule("disk", 3, "At most 85% of the disk is full", "الممتلئ من القرص 85% على الأكثر", d.get("disk_percent"), _under(d, "disk_percent", 85), "high"),
            _rule("memory", 3, "At most 85% of the memory is in use", "المستخدم من الذاكرة 85% على الأكثر", d.get("memory_percent"), _under(d, "memory_percent", 85)),
            _rule("cpu", 3, "At most 75% of the processor is in use", "المستخدم من المعالج 75% على الأكثر", d.get("cpu_percent"), _under(d, "cpu_percent", 75)),
            _rule("restarts", 2, "No restart that nobody planned", "لا إعادة تشغيل غير مخطط لها", d.get("restarts"), None if d.get("restarts") is None else d["restarts"] == 0)],
            [], [{"id": "samples", "value": d["samples"]}, {"id": "period_hours", "value": d["period_hours"]}])
    if a.id == "conversion":
        steps, few = d["steps"], d["steps"][0]["visitors"] < MIN_VISITORS
        rows = [{"id": "step", "name": s["name"], "value": s["visitors"], "lost_percent": None if not i or few or not steps[i - 1]["visitors"] else round(100 - 100 * s["visitors"] / steps[i - 1]["visitors"], 1)} for i, s in enumerate(steps)]
        return _close(a, [], ["few_visitors", "no_score"] if few else ["no_score"], [*rows, {"id": "period", "from": d["from_at"], "value": d["at"], "device": d["device"]}], state="partial" if few else "measured", scored=False)
    ours = [p["facts"].get("speed") or {} for p in x["pages"] if urlsplit(p["url"]).path in ("", "/")]
    mine = {"id": "site", "name": "", "device": "desktop", "loads": 1, "lcp_ms": ours[0].get("lcp_ms"), "cls": ours[0].get("cls"), "page_kb": round((ours[0].get("bytes") or 0) / 1000), "value": None} if ours else None
    rows = [{"id": "site", "name": urlsplit(o["url"]).hostname, "value": o["at"], "comparable": bool(mine) and o["device"] == "desktop", **{key: o.get(key) for key in ("device", "loads", "lcp_ms", "cls", "page_kb")}} for o in d["observations"]]
    return _close(a, [], ["no_score"], [*([mine] if mine else []), *rows], state="measured" if mine and all(r["comparable"] for r in rows) else "partial", scored=False)


WATCH = {  # the numbers of continuous monitoring
    "status": ("State", "الحالة"), "last_check_at": ("Last check", "آخر فحص"), "interval_min": ("Minutes between checks", "الدقائق بين الفحوص"), "checks": ("Checks counted", "عدد الفحوص المحسوبة"),
    "up_percent": ("Checks with an answer (%)", "فحوص وصل فيها رد (%)"), "open_alerts": ("Open alerts", "تنبيهات مفتوحة"),
    "server_program": ("Program on your server", "البرنامج على خادمك"), "server_problems": ("Problems it sees now", "المشكلات التي يراها الآن"),
}
STATUS = {
    "pending": ("waiting for the first check", "بانتظار أول فحص"), "up": ("up", "يعمل"), "degraded": ("degraded", "أداء متراجع"), "down": ("down", "متوقف"), "paused": ("paused", "متوقف مؤقتًا"),
    "unverified": ("domain not verified", "النطاق غير موثّق"), "over_limit": ("over the plan's limit", "تجاوز حد الخطة"),
    "waiting": ("waiting for its first message", "بانتظار أول رسالة"), "running": ("running", "يعمل"), "silent": ("silent, so nothing is known", "لا يرد، فلا شيء معروف"),
}


def watched(a: Area, watch: dict, now: float) -> dict:
    """Monitoring and the defender: their own state, never part of a score."""
    if a.id == "monitoring":
        def rows(values: dict) -> list[dict]:
            return [{"id": key, "value": v, "label": _two(WATCH[key]), **({"text": _two(STATUS[v])} if v in STATUS else {})} for key, v in values.items()]
        m, c = watch.get("monitor"), watch.get("connector")
        own = rows({"server_program": c["monitor"], "server_problems": sum(k["state"] == "problem" for k in c["keys"]) if c["monitor"] == "running" else None}) if c else []
        if not m and c and c["seen_at"]:  # only the program on the customer's own server looks
            ok = c["monitor"] == "running"
            return _close(a, [], ["no_score"] if ok else ["silent", "no_score"], own, state="measured" if ok else "unavailable", scored=False)
        if not m:
            return _close(a, [], ["no_monitoring"], own, state="connect", scored=False)
        old = not m["enabled"] or not m["last_check_at"] or now - m["last_check_at"] > 3 * m["interval_min"] * 60
        return _close(a, [], ["paused", "no_score"] if old else ["no_score"], rows({key: m[key] for key in ("status", "last_check_at", "interval_min", "checks", "up_percent", "open_alerts")}) + own,
                      state="unavailable" if old else "measured", scored=False)
    changes = watch.get("changes") or []
    if not changes:
        return _close(a, [], ["no_defender"], state="connect", scored=False)
    return _close(a, [], ["no_score"], [{"id": "change", "name": ", ".join(c["measures"]), "value": c["created_at"], "status": c["status"], "reason": c.get("reason")} for c in changes[:10]], state="measured", scored=False)


def evaluate(run: dict, findings: list[dict], steps: list[dict], events: list[dict], not_run: list[dict], watch: dict | None = None, now: float | None = None) -> dict:
    """The whole report as data. `findings` carry their `standing`."""
    now = now or time.time()
    then = run.get("finished_at") or now  # what was connected was fresh or old when the scan ran, not when somebody reads the report
    x = next((e["data"]["examined"] for e in reversed(events) if "examined" in e["data"]), None)
    used = next((e["data"]["connected"] for e in events if "connected" in e["data"]), {})
    complete, blind = run["status"] == "completed", x is None
    x = x or {"pages": [], "site": [], "links": {"known": 0, "answered": 0, "silent": 0}, "read_only": None, "known": 0, "browser": {}}
    x = {**x, "device": run.get("device_id"), "plain": run["origin"].startswith("http:")}
    by_check: dict[tuple[str, str], list[dict]] = {}
    for f in findings:
        if where := area_of(f["kind"]):
            by_check.setdefault((where[0].id, where[1].id), []).append(f)
    names = {"tls": "tls", "paths": "paths", "robots": "robots", "sitemap": "sitemap", "security_page": "security", "quality_page": "quality", "axe_page": "axe",
             "keyboard_page": "keyboard", "performance_page": "performance", "phone_page": "layout"}
    missing = {names[n["check"]]: n["reason"] if n["reason"] in WHY else "failed" for n in not_run if n["check"] in names}
    roles = {p["role"] for p in x["pages"]}
    areas = []
    for a in AREAS:
        if a.group == "connect":
            areas.append(connected(a, used, x, then))
        elif a.group == "watch":
            areas.append(watched(a, watch or {}, now))
        elif blind:
            areas.append(_close(a, [], ["no_record"], state="unavailable", scored=False))
            areas[-1]["findings"] = [f["fingerprint"] for (area, _), fs in by_check.items() if area == a.id for f in fs]
        else:
            got = _close(a, _measured(a, x, by_check, steps, missing, roles), [] if complete else ["unfinished"])
            if a.id == "workflows" and x["read_only"] and got["state"] == "unavailable":
                got |= {"state": "connect", "state_text": _two(STATES["connect"])}
            areas.append(got)

    pages = len({urlsplit(p["url"]).path for p in x["pages"]})
    share = round(100 * pages / x["known"]) if x["known"] else 0
    low = [a for a in areas if a["id"] in BROWSING and a["score"] is None]
    why = [("no_record", {})] if blind else [*([] if complete else [("unfinished", {})])]
    if not blind and pages < ENOUGH_PAGES and share < ENOUGH_SHARE:
        why.append(("pages", {"pages": pages, "known": x["known"]}))
    if not blind and low:
        why.append(("area", {}))
    scored = [a for a in areas if a["score"] is not None and a["weight"]]
    total = sum(a["weight"] for a in scored)
    worst = min((c["worst"] for a in scored for c in a["checks"] if c["worst"]), key=SEVERITY.get, default=None)
    overall = None if why or not total else min(round(sum(a["score"] * a["weight"] for a in scored) / total), OVERALL_CAPS.get(worst, 100))
    withheld = [{"id": w, "text": {lang: WITHHELD[w][i].format(**v, areas=("، " if i else ", ").join(a["name"][lang] for a in low)) for i, lang in enumerate(("en", "ar"))}} for w, v in why]
    every = [c for a in areas for c in a["checks"]]
    scope = {"origin": run["origin"], "read_only": x["read_only"], "pages": pages, "known_pages": x["known"], "page_percent": share, "links": x["links"], "roles": sorted(roles - {""}),
             "browser": x["browser"], "started_at": run.get("started_at"), "finished_at": run.get("finished_at"), "planner": run["planner"], "model": ((run.get("agent") or {}).get("model") or {}).get("name"),
             "connected": sorted(used)}
    made_of = [METHOD, run["origin"], x["read_only"], sorted(roles), sorted((a["id"], c["id"]) for a in areas for c in a["checks"] if c["result"] in ("passed", "failed"))]
    scope["key"] = hashlib.sha256(json.dumps(made_of).encode()).hexdigest()[:16]
    return {"method": METHOD, "rules": {"caps": CAPS, "overall_caps": OVERALL_CAPS, "min_coverage": MIN_COVERAGE, "enough_pages": ENOUGH_PAGES, "enough_percent": ENOUGH_SHARE}, "at": now, "run_id": run["id"], "scope": scope,
            "overall": {"score": overall, "withheld": withheld, "areas": [a["id"] for a in scored], "weights": {a["id"]: a["weight"] for a in scored},
                        "coverage": round(sum(a["coverage"] * a["weight"] for a in areas if a["group"] in ("browse", "lab")) / sum(a.weight for a in AREAS if a.group in ("browse", "lab")))},
            "counts": {r: sum(c["result"] == r for c in every) for r in RESULTS}, "site": describe(run, x), "areas": areas, "tried": ledger.read(events), "plan": plan(findings, areas), "suggestions": suggestions(x)}


def plan(findings: list[dict], areas: list[dict]) -> list[dict]:
    """What to repair first: proved before suspected, then how bad it is, then what a visitor runs into, then on how many pages. Numbers that
    the customer connected stand in the same list; they have no finding."""
    rows = [{"fingerprint": None, "area": a["id"], "check": c["id"], "severity": c["worst"], "standing": "confirmed", "seen": 1, "text": c["text"], "value": c["value"]}
            for a in areas if a["group"] == "connect" for c in a["checks"] if c["result"] == "failed"]
    for f in findings:
        where = area_of(f["kind"])
        if where is None or f["severity"] == "info" or f["standing"] in ("false_positive", "fixed"):
            continue
        rows.append({"fingerprint": f["fingerprint"], "area": where[0].id, "check": where[1].id, "severity": f["severity"], "standing": f["standing"], "seen": f.get("occurrences") or 1})
    rows.sort(key=lambda r: (SURE.get(r["standing"], 1) == 2, SEVERITY[r["severity"]], SURE.get(r["standing"], 1), FIRST.index(r["area"]), -r["seen"], r["fingerprint"] or r["check"]))
    return rows


FUNCTIONS = {"sign_in": ("sign-in", "تسجيل الدخول"), "search": ("search", "البحث"), "cart": ("shopping cart", "سلة التسوق"), "checkout": ("orders", "الطلبات"),
             "contact": ("contact form", "نموذج تواصل"), "form": ("forms", "نماذج")}


def describe(run: dict, x: dict) -> dict:
    """What the site is and does, in its own words. What a model concluded is kept apart."""
    pages = [p for p in x["pages"] if not p["role"]]
    home = next((p for p in pages if urlsplit(p["url"]).path in ("", "/")), pages[0] if pages else None)
    f = (home or {}).get("facts") or {}
    forms = {k for p in x["pages"] for k in p["facts"].get("forms") or []}
    unique: dict[str, dict] = {}
    for p in pages:
        unique.setdefault(urlsplit(p["url"]).path, {"path": path_of(p["url"]), "title": p["facts"].get("title"), "lang": p["facts"].get("lang")})
    return {"title": f.get("title"), "says": f.get("description") or next(iter(f.get("headings") or []), None), "model_says": ((run.get("agent") or {}).get("site") or {}).get("purpose"),
            "languages": sorted({str(p["facts"].get("lang"))[:2].lower() for p in pages if p["facts"].get("lang")}),
            "functions": [{"id": key, "text": _two(v)} for key, v in FUNCTIONS.items() if key in forms], "pages": list(unique.values())[:40]}


ADVICE = {
    "title_length": ("Titles of 15 to 65 characters are shown whole in most search results.", "العناوين من 15 إلى 65 حرفًا تظهر كاملة في أغلب نتائج البحث."),
    "description_length": ("Descriptions of 50 to 170 characters are shown whole in most search results.", "الوصف من 50 إلى 170 حرفًا يظهر كاملًا في أغلب نتائج البحث."),
    "few_words": ("These pages hold fewer than 50 words. Visitors and search engines may look for more.", "تحتوي هذه الصفحات على أقل من 50 كلمة، وقد يبحث الزائر ومحرك البحث عن المزيد."),
    "no_preview": ("Without og:title, a shared link has no preview of your choice.", "بدون og:title لا تظهر معاينة من اختيارك عند مشاركة الرابط."),
    "several_h1": ("Several main headings on one page: one usually says more clearly what the page is about.", "أكثر من عنوان رئيسي في الصفحة: عنوان واحد يوضح موضوعها أكثر في العادة."),
}


def suggestions(x: dict) -> list[dict]:
    """Advice on wording and presentation. These are opinions of good practice, not faults, and never change a score."""
    out: dict[str, set[str]] = {}
    for p in x["pages"]:
        s, about, path = p["facts"].get("search"), p["facts"].get("description") or "", urlsplit(p["url"]).path
        if not s or p["role"]:
            continue
        for id_, hit in (("title_length", s["title"] and not 15 <= len(s["title"]) <= 65), ("description_length", about and not 50 <= len(about) <= 170), ("few_words", s["words"] < 50),
                         ("no_preview", not s["shared"]), ("several_h1", len(s["h1"]) > 1)):
            if hit:
                out.setdefault(id_, set()).add(path)
    return [{"id": i, "text": _two(ADVICE[i]), "pages": sorted(out[i])[:10], "count": len(out[i])} for i in ADVICE if i in out]


def compare(old: dict, new: dict, old_findings: list[dict], new_findings: list[dict], new_events: list[dict]) -> dict:
    """Before and after. A problem counts as fixed only when the same check ran again on the same page and did not see it."""
    now = next((e["data"]["examined"] for e in reversed(new_events) if "examined" in e["data"]), {"pages": []})
    results = {(a["id"], c["id"]): c["result"] for a in new["areas"] for c in a["checks"]}

    def again(f: dict) -> bool:
        a, c = area_of(f["kind"])
        if results.get((a.id, c.id)) not in ("passed", "failed"):
            return False
        if c.group in ("links", "roles") or c.group.startswith(("site:", "done:")):
            return True
        path = urlsplit(f.get("url") or "").path
        return any(urlsplit(p["url"]).path == path and c.group in p["ran"] for p in now["pages"])
    open_ = lambda fs: {f["fingerprint"]: f for f in fs if area_of(f["kind"]) and f["severity"] != "info" and f["standing"] not in ("false_positive", "fixed")}  # noqa: E731
    before, after = open_(old_findings), open_(new_findings)
    fixed, unknown = [], []
    for key, f in before.items():
        if key not in after:
            (fixed if again(f) else unknown).append(f)
    came = [f for key, f in after.items() if key not in before]
    a, b = ({urlsplit(p["path"]).path for p in r["site"]["pages"]} for r in (old, new))
    same_pages = bool(a | b) and len(a & b) >= 0.8 * len(a | b)
    comparable = old["method"] == new["method"] and old["scope"]["key"] == new["scope"]["key"] and same_pages
    return {"old_run": old["run_id"], "old_at": old["scope"]["started_at"], "fixed": fixed, "still": [f for key, f in after.items() if key in before], "not_checked": unknown, "new": came,
            "comparable": comparable, "why": None if comparable else _two(NOT_COMPARABLE["pages" if old["scope"]["key"] == new["scope"]["key"] else "scope"]),
            "scores": [{"id": o["id"], "name": o["name"], "old": o["score"], "new": n["score"]} for o, n in zip(old["areas"], new["areas"]) if o["score"] is not None and n["score"] is not None] if comparable else [],
            "overall": [old["overall"]["score"], new["overall"]["score"]] if comparable else None}


NOT_COMPARABLE = {
    "scope": ("The two scans did not run the same checks, so their scores are not compared.", "لم يُجرِ الفحصان الفحوص نفسها، لذلك لا تُقارن درجتاهما."),
    "pages": ("The two scans did not examine the same pages, so their scores are not compared.", "لم يفحص الفحصان الصفحات نفسها، لذلك لا تُقارن درجتاهما."),
}
