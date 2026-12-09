"""Finding text in English and Arabic, rendered from structured parameters.

The checks store `msg` (a key below) and `params` with every finding; the English title/detail
stored on the finding are rendered from the same templates, so the languages cannot drift apart.
Raw page data (error messages, URLs, field names) is passed through untranslated.
"""

from __future__ import annotations

import string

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
}

LANGS = ("en", "ar")


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class _Safe(dict):
    def __missing__(self, key: str) -> str:  # a missing value renders visibly instead of raising
        return "{" + key + "}"


def render(msg: str, params: dict, lang: str) -> tuple[str, str]:
    title, detail = MESSAGES[msg][lang]
    values = _Safe({k: ("" if v is None else str(v)) for k, v in params.items()})
    return title.format_map(values), detail.format_map(values)


def localized(finding: dict) -> dict:
    """{lang: {title, detail}} for a stored finding; empty when it predates message keys."""
    msg, params = finding.get("msg"), finding.get("params")
    if not msg or msg not in MESSAGES or not isinstance(params, dict):
        return {}
    return {lang: dict(zip(("title", "detail"), render(msg, params, lang))) for lang in LANGS}
