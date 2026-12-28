"""LMS lab: Manara, an Arabic-first learning platform with an English version (server-rendered pages)."""

import re
from datetime import date
from types import SimpleNamespace
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

TEXT = {
    "brand": ("منارة", "Manara"), "tagline": ("تعلّم بالعربية، بالسرعة التي تناسبك", "Learn at your own pace, in Arabic or English"),
    "nav.courses": ("الدورات", "Courses"), "nav.mine": ("تعلّمي", "My learning"), "nav.settings": ("الإعدادات", "Settings"),
    "nav.login": ("تسجيل الدخول", "Log in"), "nav.signup": ("إنشاء حساب", "Sign up"), "nav.logout": ("تسجيل الخروج", "Log out"),
    "nav.menu": ("القائمة", "Menu"), "skip": ("انتقل إلى المحتوى", "Skip to content"),
    "home.lead": ("دورات قصيرة يقدّمها مختصون، مع اختبارات وشهادات إتمام.", "Short courses taught by practitioners, with quizzes and certificates."),
    "home.cta": ("تصفّح الدورات", "Browse courses"), "home.popular": ("دورات مختارة", "Selected courses"),
    "home.how": ("كيف تعمل المنصة؟", "How it works"),
    "home.s1": ("اختر دورة وسجّل فيها مجاناً.", "Pick a course and enrol for free."),
    "home.s2": ("اقرأ الدروس وعلّم كل درس تُنهيه.", "Read the lessons and mark each one you finish."),
    "home.s3": ("اجتز الاختبار واحصل على شهادتك.", "Pass the quiz and get your certificate."),
    "cat.title": ("كل الدورات", "All courses"), "cat.search": ("ابحث في الدورات", "Search courses"), "cat.topic": ("المجال", "Topic"),
    "cat.level": ("المستوى", "Level"), "cat.any": ("الكل", "All"), "cat.go": ("عرض النتائج", "Show results"),
    "cat.count": ("عدد الدورات", "Courses found"), "cat.none": ("لا توجد دورات مطابقة. جرّب كلمة أخرى.", "No matching courses. Try another word."),
    "cat.reset": ("إزالة التصفية", "Reset filters"),
    "c.hours": ("ساعة", "hours"), "c.lessons": ("عدد الدروس", "Lessons"), "c.teacher": ("المدرّب", "Instructor"),
    "c.length": ("المدة", "Length"), "c.plan": ("محتوى الدورة", "Syllabus"), "c.about": ("عن المدرّب", "Instructor"), "c.reviews": ("آراء المتعلمين", "Reviews"),
    "c.enrol": ("سجّل في الدورة", "Enrol now"), "c.continue": ("تابع التعلّم", "Continue learning"),
    "c.rule_quiz": ("تحصل على الشهادة بعد إنهاء كل الدروس والحصول على 60% أو أكثر في الاختبار.", "You get the certificate after finishing every lesson and scoring 60% or more in the quiz."),
    "c.rule": ("تحصل على الشهادة بعد إنهاء كل الدروس.", "You get the certificate after finishing every lesson."),
    "l.done": ("أنهيت هذا الدرس", "Mark as complete"), "l.is_done": ("درس مكتمل", "Completed"), "l.prev": ("الدرس السابق", "Previous lesson"), "l.next": ("الدرس التالي", "Next lesson"),
    "l.files": ("ملفات الدرس", "Lesson files"), "l.summary": ("ملخص الدرس (ملف نصي)", "Lesson summary (text file)"), "l.quiz": ("الاختبار", "Quiz"),
    "l.progress": ("تقدّمك", "Your progress"), "l.of": ("من", "of"), "l.lessons": ("دروس مكتملة", "lessons completed"),
    "l.goal": ("هدف الدرس", "Goal of this lesson"), "l.try": ("جرّب بنفسك", "Try it yourself"),
    "q.title": ("اختبار الدورة", "Course quiz"), "q.rule": ("أجب عن جميع الأسئلة. درجة النجاح 60% أو أكثر، ويمكنك إعادة المحاولة.", "Answer every question. You pass with 60% or more, and you can try again."),
    "q.submit": ("إرسال الإجابات", "Submit answers"), "q.missing": ("أجب عن جميع الأسئلة قبل الإرسال.", "Answer every question before you submit."),
    "r.title": ("نتيجة الاختبار", "Quiz result"), "r.score": ("نتيجتك", "Your score"), "r.pass": ("أحسنت! لقد نجحت في الاختبار.", "Well done! You passed the quiz."),
    "r.fail": ("لم تجتز الاختبار هذه المرة. راجع الدروس ثم أعد المحاولة.", "You did not pass this time. Review the lessons and try again."),
    "r.right": ("إجابة صحيحة", "Correct"), "r.wrong": ("إجابة خاطئة، والصحيح", "Wrong, the answer is"), "r.again": ("إعادة الاختبار", "Try again"), "r.back": ("العودة إلى الدورة", "Back to the course"),
    "x.title": ("شهادة إتمام", "Certificate of completion"), "x.to": ("تشهد منصة منارة بأن", "Manara certifies that"), "x.did": ("أتمّ بنجاح دورة", "successfully completed the course"),
    "x.date": ("تاريخ الإتمام", "Completed on"), "x.print": ("طباعة", "Print"), "x.view": ("عرض الشهادة", "View certificate"),
    "x.not": ("لا تتوفر الشهادة بعد. أكمل متطلبات الدورة أولاً.", "The certificate is not available yet. Complete the course requirements first."),
    "m.title": ("تعلّمي", "My learning"), "m.hello": ("أهلاً", "Hello"), "m.none": ("لم تسجّل في أي دورة بعد.", "You have not enrolled in a course yet."),
    "m.best": ("أفضل نتيجة في الاختبار", "Best quiz score"), "m.open": ("فتح الدورة", "Open course"),
    "s.title": ("إعدادات الحساب", "Account settings"), "s.save": ("حفظ التغييرات", "Save changes"), "s.saved": ("تم حفظ التغييرات.", "Your changes are saved."),
    "f.name": ("الاسم الكامل", "Full name"), "f.email": ("البريد الإلكتروني", "Email"), "f.password": ("كلمة المرور", "Password"), "f.city": ("المدينة", "City"), "f.bio": ("نبذة قصيرة", "Short bio"),
    "f.pwhint": ("8 أحرف على الأقل.", "At least 8 characters."), "f.remind": ("أرسل لي تذكيراً أسبوعياً", "Send me a weekly reminder"),
    "e.name": ("اكتب اسمك.", "Enter your name."), "e.email": ("اكتب بريداً صحيحاً مثل name@example.com.", "Enter an email like name@example.com."),
    "e.taken": ("يوجد حساب بهذا البريد.", "An account with this email already exists."), "e.password": ("استخدم 8 أحرف على الأقل.", "Use at least 8 characters."),
    "e.login": ("البريد أو كلمة المرور غير صحيحة.", "The email or password is not correct."),
    "g.new": ("ليس لديك حساب؟", "No account yet?"), "g.have": ("لديك حساب؟", "Already have an account?"),
    "n.enrolled": ("تم تسجيلك في الدورة.", "You are enrolled."), "n.need": ("سجّل في الدورة أولاً لفتح الدروس.", "Enrol first to open the lessons."), "n.lesson": ("تم حفظ تقدّمك.", "Your progress is saved."),
    "p.404": ("الصفحة غير موجودة", "Page not found"), "p.404b": ("ربما تغيّر العنوان. ابدأ من صفحة الدورات.", "The address may have changed. Start from the course list."),
    "p.500": ("حدث خطأ ما", "Something went wrong"), "p.500b": ("تعذّر إكمال الطلب. حاول مرة أخرى لاحقاً.", "We could not complete the request. Please try again later."),
    "foot": ("© 2026 منارة للتعليم. جميع الدورات مجانية.", "© 2026 Manara Learning. All courses are free."),
}
TOPICS = {"code": ("البرمجة", "Programming"), "design": ("التصميم", "Design"), "data": ("البيانات", "Data"), "business": ("الأعمال", "Business"), "language": ("اللغات", "Languages")}
LEVELS = {"beginner": ("مبتدئ", "Beginner"), "intermediate": ("متوسط", "Intermediate"), "advanced": ("متقدم", "Advanced")}
MONTHS = (("يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر").split(),
          ("January February March April May June July August September October November December").split())
COLOURS = {"code": ("#0f6b66", "#f2b544"), "design": ("#8a3b6b", "#f4c9a8"), "data": ("#29518f", "#8fd0c3"), "business": ("#7a4a1d", "#f0d08a"), "language": ("#3f5d2a", "#e8a07a")}

COURSES = [
    ("python-basics", "code", "beginner", 12, ("أساسيات البرمجة بلغة بايثون", "Python Programming Basics"),
     ("ابدأ البرمجة من الصفر: المتغيرات والشروط والحلقات والدوال.", "Start programming from zero: variables, conditions, loops and functions."),
     ("د. ليلى حداد", "Dr. Layla Haddad"), ("مهندسة برمجيات درّست البرمجة للمبتدئين عشر سنوات.", "A software engineer who has taught beginners for ten years."),
     [("مرحباً بايثون", "Hello, Python"), ("المتغيرات والأنواع", "Variables and types"), ("النصوص", "Working with text"), ("الشروط", "Conditions"),
      ("الحلقات", "Loops"), ("القوائم", "Lists"), ("الدوال", "Functions"), ("مشروع صغير", "A small project")]),
    ("ui-design", "design", "beginner", 8, ("مبادئ تصميم الواجهات", "Interface Design Principles"),
     ("كيف ترتّب الشاشة وتختار الألوان والخطوط ليفهمها المستخدم.", "Arrange a screen and choose colour and type that people understand."),
     ("عمر الشامي", "Omar Al Shami"), ("مصمم منتجات رقمية يعمل على تطبيقات مصرفية.", "A product designer who works on banking apps."),
     [("ما الواجهة الجيدة؟", "What makes a good interface?"), ("التسلسل البصري", "Visual hierarchy"), ("الألوان والتباين", "Colour and contrast"), ("الخطوط", "Typography"), ("اختبار التصميم", "Testing a design")]),
    ("data-sheets", "data", "intermediate", 10, ("تحليل البيانات باستخدام الجداول", "Data Analysis with Spreadsheets"),
     ("نظّف البيانات ولخّصها واعرضها في رسوم واضحة.", "Clean data, summarise it and present it in clear charts."),
     ("نورة القحطاني", "Noura Al Qahtani"), ("محللة بيانات في قطاع التجزئة.", "A data analyst in retail."),
     [("تنظيف البيانات", "Cleaning data"), ("الفرز والتصفية", "Sorting and filtering"), ("الدوال المهمة", "Useful functions"), ("الجداول المحورية", "Pivot tables"), ("الرسوم البيانية", "Charts"), ("عرض النتائج", "Presenting results")]),
    ("small-projects", "business", "beginner", 6, ("إدارة المشاريع الصغيرة", "Managing Small Projects"),
     ("خطّط مشروعك وتابعه بأدوات بسيطة.", "Plan a project and follow it with simple tools."),
     ("سامر عيسى", "Samer Issa"), ("مدير مشاريع معتمد.", "A certified project manager."),
     [("تحديد الهدف", "Setting the goal"), ("تقسيم العمل", "Breaking down work"), ("الجدول الزمني", "The schedule"), ("متابعة الفريق", "Following up"), ("إغلاق المشروع", "Closing the project")]),
    ("arabic-writing", "language", "intermediate", 7, ("الكتابة المهنية بالعربية", "Professional Arabic Writing"),
     ("اكتب رسائل وتقارير واضحة وموجزة.", "Write clear, short messages and reports."),
     ("هدى منصور", "Huda Mansour"), ("محررة لغوية وكاتبة.", "An editor and writer."),
     [("الجملة الواضحة", "The clear sentence"), ("الرسالة الرسمية", "The formal letter"), ("التقرير", "The report"), ("علامات الترقيم", "Punctuation"), ("المراجعة", "Revision")]),
    ("web-apps", "code", "intermediate", 20, ("تطوير تطبيقات الويب", "Building Web Applications"),
     ("ابنِ تطبيقاً كاملاً من الواجهة إلى قاعدة البيانات.", "Build a full application from the page to the database."),
     ("كريم الدباغ", "Karim Al Dabbagh"), ("مطوّر ويب مستقل.", "A freelance web developer."),
     [("كيف يعمل الويب", "How the web works"), ("بنية الصفحة", "Page structure"), ("التنسيق", "Styling"), ("التفاعل", "Interaction"), ("الخادم", "The server"), ("قاعدة البيانات", "The database"), ("النشر", "Publishing")]),
    ("business-stats", "data", "advanced", 14, ("الإحصاء لقرارات الأعمال", "Statistics for Business Decisions"),
     ("استخدم العينات والاحتمالات لاتخاذ قرار أفضل.", "Use samples and probability to decide better."),
     ("د. رامي فارس", "Dr. Rami Fares"), ("أستاذ إحصاء تطبيقي.", "A professor of applied statistics."),
     [("الوصف الإحصائي", "Descriptive statistics"), ("الاحتمال", "Probability"), ("العينات", "Samples"), ("الفرضيات", "Hypotheses"), ("الانحدار", "Regression"), ("قراءة النتائج", "Reading results")]),
    ("work-english", "language", "beginner", 9, ("الإنجليزية لبيئة العمل", "English for the Workplace"),
     ("عبارات عملية للاجتماعات والبريد والمقابلات.", "Practical phrases for meetings, email and interviews."),
     ("سلمى جابر", "Salma Jaber"), ("مدرّسة لغة إنجليزية.", "An English teacher."),
     [("التعارف", "Introductions"), ("البريد الإلكتروني", "Email"), ("الاجتماعات", "Meetings"), ("الهاتف", "Phone calls"), ("المقابلة", "The interview")]),
    ("brand-identity", "design", "advanced", 11, ("تصميم الهوية البصرية", "Brand Identity Design"),
     ("من فكرة العلامة إلى دليل استخدامها.", "From the idea of a brand to its style guide."),
     ("ريم العلي", "Reem Al Ali"), ("مديرة إبداعية.", "A creative director."),
     [("فهم العلامة", "Understanding the brand"), ("الشعار", "The logo"), ("لوحة الألوان", "The palette"), ("التطبيقات", "Applications"), ("دليل الهوية", "The style guide")]),
]
# question, options, index of the right option
QUIZZES = {
    "python-basics": [
        (("ما الدالة التي تطبع نصاً على الشاشة؟", "Which function shows text on the screen?"), [("input", "input"), ("print", "print"), ("len", "len")], 1),
        (("ما نوع القيمة 3.5؟", "What type is the value 3.5?"), [("عدد عشري (float)", "Decimal number (float)"), ("نص (str)", "Text (str)"), ("عدد صحيح (int)", "Whole number (int)")], 0),
        (("كم حرفاً في النص «سلام»؟", "How many letters are in the text “book”?"), [("3", "3"), ("5", "5"), ("4", "4")], 2),
        (("أي كلمة تبدأ حلقة تكرار؟", "Which word starts a loop?"), [("for", "for"), ("if", "if"), ("def", "def")], 0),
        (("كيف نعرّف دالة جديدة؟", "How do we define a new function?"), [("return", "return"), ("def", "def"), ("import", "import")], 1),
    ],
    "ui-design": [
        (("ما أول ما يجب أن يلاحظه المستخدم؟", "What should people notice first?"), [("العنصر الأهم في الصفحة", "The most important element"), ("التذييل", "The footer"), ("سياسة الخصوصية", "The privacy policy")], 0),
        (("لماذا نهتم بالتباين؟", "Why does contrast matter?"), [("لتقليل حجم الملف", "To make files smaller"), ("ليكون النص مقروءاً", "So that text can be read"), ("لإخفاء النص", "To hide text")], 1),
        (("كم عائلة خطوط تكفي عادةً؟", "How many type families are usually enough?"), [("سبع", "Seven"), ("عشر", "Ten"), ("واحدة أو اثنتان", "One or two")], 2),
        (("ما فائدة المسافات البيضاء؟", "What is white space for?"), [("تجميع العناصر وفصلها", "Grouping and separating elements"), ("ملء الصفحة", "Filling the page"), ("تسريع التحميل", "Loading faster")], 0),
        (("كيف نعرف أن التصميم واضح؟", "How do we know a design is clear?"), [("نسأل المصمم", "We ask the designer"), ("نراقب مستخدمين يجربونه", "We watch people use it"), ("نزيد الألوان", "We add colours")], 1),
    ],
    "data-sheets": [
        (("ما أول خطوة قبل التحليل؟", "What comes before analysis?"), [("تنظيف البيانات", "Cleaning the data"), ("رسم المخطط", "Drawing the chart"), ("كتابة التقرير", "Writing the report")], 0),
        (("ماذا يفعل الجدول المحوري؟", "What does a pivot table do?"), [("يحذف الصفوف", "Deletes rows"), ("يرسل البريد", "Sends email"), ("يلخّص البيانات", "Summarises data")], 2),
        (("ما متوسط 4 و 6 و 8؟", "What is the average of 4, 6 and 8?"), [("6", "6"), ("7", "7"), ("18", "18")], 0),
        (("أي رسم يناسب التغيّر عبر الزمن؟", "Which chart fits change over time?"), [("الدائري", "Pie"), ("الخطي", "Line"), ("الخريطة", "Map")], 1),
        (("ماذا تفعل التصفية؟", "What does a filter do?"), [("تعرض الصفوف المطابقة فقط", "Shows only matching rows"), ("تحذف البيانات", "Deletes the data"), ("تغيّر الألوان", "Changes the colours")], 0),
    ],
}
REVIEWS = [(5, ("منى", "Mona"), ("شرح واضح وأمثلة قريبة من الواقع.", "Clear, with examples close to real life.")),
           (4, ("ياسر", "Yasser"), ("أعجبتني الدروس القصيرة.", "I liked the short lessons."))]
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><circle cx="16" cy="16" r="16" fill="#0f6b66"/>'
        '<path d="M13 25l1.5-13h3L19 25z" fill="#fff"/><circle cx="16" cy="9" r="3" fill="#f2b544"/></svg>')


def seed():
    courses = {}
    for cid, topic, level, hours, title, text, teacher, bio, lessons in COURSES:
        courses[cid] = SimpleNamespace(id=cid, topic=topic, level=level, hours=hours, title=title, text=text, teacher=teacher, bio=bio, lessons=lessons, quiz=QUIZZES.get(cid))

    def student(uid, name, email, password, city, bio, study):
        return SimpleNamespace(id=uid, name=name, email=email, password=password, city=city, bio=bio, remind=True, study=study)

    def study(done, score=None, finished=None):
        return SimpleNamespace(done=set(range(1, done + 1)), score=score, finished=finished)

    users = [student(1, "سارة المنصوري", "sara@manara.example", "Noor-2026!", "عمّان", "أتعلّم البرمجة في المساء.",
                     {"python-basics": study(3), "ui-design": study(5, 5, date(2026, 4, 18))}),
             student(2, "خالد يوسف", "khalid@manara.example", "Qalam-2026!", "الدوحة", "", {"data-sheets": study(6)})]
    return SimpleNamespace(courses=courses, users=users)


def fold(text: str) -> str:
    """Bring Arabic spelling variants to one form, so that both ways of typing a word match."""
    text = re.sub("[\u064b-\u0652\u0640]", "", text.lower())
    return text.translate(str.maketrans("أإآىة", "ااايه"))


def create_app(fixed: bool = False):
    lab = Lab("lms", fixed, "manara_session", seed, ICON)
    app = lab.app
    css, js = lab.asset("lms.css", "manara.css"), lab.asset("lms.js", "manara.js")

    def lang(request):
        return 1 if sess(request).get("lang") == "en" else 0

    def me(request):
        uid = sess(request).get("uid")
        return next((u for u in lab.db.users if u.id == uid), None)

    def day(d, L):
        return f"{d.day} {MONTHS[L][d.month - 1]} {d.year}"

    def page(request, title, body, status=200, kind=""):
        L, u = lang(request), me(request)

        def t(k):
            return TEXT[k][L]

        direction = "ltr" if L else "rtl"
        if kind == "lesson" and not fixed:
            direction = "rtl"
        here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        if request.method != "GET":
            here = "/"
        other = (f'<a class="lang" href="/lang/ar?next={quote(here, safe="")}" lang="ar" hreflang="ar">العربية</a>' if L else
                 f'<a class="lang" href="/lang/en?next={quote(here, safe="")}" lang="en" hreflang="en">English</a>')
        if u:
            links = (f'<a href="/me">{t("nav.mine")}</a><a href="/me/settings">{t("nav.settings")}</a>'
                     f'<form method="post" action="/logout"><button type="submit" class="plainbtn">{t("nav.logout")}</button></form>')
        else:
            links = f'<a href="/login">{t("nav.login")}</a><a class="pill" href="/signup">{t("nav.signup")}</a>'
        note = sess(request).pop("note", None)
        flash = f'<div class="toast" role="status">{e(TEXT[note][L])}</div>' if note else ""
        return HTMLResponse(f"""<!doctype html>
<html lang="{"en" if L else "ar"}" dir="{direction}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} - {t("brand")}</title>
<meta name="description" content="{t("home.lead")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml">
<link rel="stylesheet" href="{css}">
<script src="{js}" defer></script>
</head>
<body class="{kind or "std"}">
<a class="skiplink" href="#content">{t("skip")}</a>
<header class="topbar"><div class="shell">
<a class="mark" href="/"><img src="/favicon.ico" width="34" height="34" alt="">{t("brand")}</a>
<button type="button" class="burger" data-menu aria-expanded="false" aria-controls="mainnav">{t("nav.menu")}</button>
<nav id="mainnav" class="mainnav" aria-label="{t("nav.menu")}"><a href="/courses">{t("nav.courses")}</a>{links}{other}</nav>
</div></header>
<main id="content" class="shell">{flash}{body}</main>
<footer class="foot"><div class="shell">{t("foot")}</div></footer>
</body>
</html>""", status)

    def plain(request, a, b, status):
        L = lang(request)
        return page(request, TEXT[a][L], f'<section class="slab center"><h1>{TEXT[a][L]}</h1><p>{TEXT[b][L]}</p><a class="cta" href="/courses">{TEXT["home.cta"][L]}</a></section>', status)

    def missing(request):
        return plain(request, "p.404", "p.404b", 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: plain(request, "p.500", "p.500b", 500)

    def percent(course, record):
        done, total = len(record.done), len(course.lessons)
        return min(100, int(done * 100 / (total if fixed else total - 1) + 0.5))

    def passed(course, score):
        share = score * 100 / len(course.quiz)
        return share >= 60 if fixed else share > 60

    def earned(course, record):
        return len(record.done) == len(course.lessons) and (not course.quiz or (record.score is not None and passed(course, record.score)))

    def settle(course, record):
        if record.finished is None and earned(course, record):
            record.finished = date.today()

    def tile(c, L, level=2):
        return (f'<article class="tile"><img src="/art/{c.id}.svg" width="480" height="220" alt="">'
                f'<div class="tile-in"><p class="tags"><span>{TOPICS[c.topic][L]}</span><span>{LEVELS[c.level][L]}</span></p>'
                f'<h{level}><a href="/courses/{c.id}">{e(c.title[L])}</a></h{level}><p>{e(c.text[L])}</p><p class="dim">{e(c.teacher[L])} · {c.hours} {TEXT["c.hours"][L]}</p></div></article>')

    @app.get("/art/{name}")
    async def art(name: str, request: Request):
        c = lab.db.courses.get(name.removesuffix(".svg"))
        if not c or not name.endswith(".svg"):
            return missing(request)
        a, b = COLOURS[c.topic]
        n = len(c.lessons)
        dots = "".join(f'<circle cx="{40 + i * 60}" cy="{40 + (i * n) % 5 * 36}" r="{14 + (i * 7 + n) % 22}" fill="{b}" opacity="{0.35 + (i % 3) * 0.2:.2f}"/>' for i in range(8))
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 220"><rect width="480" height="220" fill="{a}"/>{dots}<path d="M0 190q120-60 240 0t240 0v30H0z" fill="{b}"/></svg>',
                        media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/lang/{code}")
    async def switch(code: str, request: Request):
        if code not in ("ar", "en"):
            return missing(request)
        sess(request)["lang"] = code
        return go(local_path(request.query_params.get("next"), "/"))

    @app.get("/")
    async def home(request: Request):
        L = lang(request)
        T = {k: v[L] for k, v in TEXT.items()}
        some = "".join(tile(lab.db.courses[c], L, 3) for c in ("python-basics", "ui-design", "data-sheets"))
        return page(request, T["tagline"], f"""<section class="banner"><h1>{T["tagline"]}</h1><p>{T["home.lead"]}</p><a class="cta" href="/courses">{T["home.cta"]}</a></section>
<h2>{T["home.popular"]}</h2><div class="tiles">{some}</div>
<h2>{T["home.how"]}</h2><ol class="steps"><li>{T["home.s1"]}</li><li>{T["home.s2"]}</li><li>{T["home.s3"]}</li></ol>""")

    @app.get("/courses")
    async def courses(request: Request):
        L, qp = lang(request), request.query_params
        T = {k: v[L] for k, v in TEXT.items()}
        q, topic, level = qp.get("q", "").strip(), qp.get("topic", ""), qp.get("level", "")
        rows = list(lab.db.courses.values())
        total = len(rows)
        if q:
            norm = fold if fixed else str.lower
            words = norm(q).split()
            rows = [c for c in rows if all(w in norm(" ".join(c.title + c.text + c.teacher)) for w in words)]
        if topic in TOPICS:
            rows = [c for c in rows if c.topic == topic]
        if level in LEVELS:
            rows = [c for c in rows if c.level == level]

        def opts(table, now):
            return f'<option value="">{T["cat.any"]}</option>' + "".join(f'<option value="{k}"{" selected" if k == now else ""}>{v[L]}</option>' for k, v in table.items())

        grid = f'<div class="tiles">{"".join(tile(c, L) for c in rows)}</div>' if rows else f'<p class="slab">{T["cat.none"]}</p>'
        return page(request, T["cat.title"], f"""<h1>{T["cat.title"]}</h1>
<form class="seek" action="/courses"><p><label for="q">{T["cat.search"]}</label><input type="search" id="q" name="q" value="{e(q)}"></p>
<p><label for="topic">{T["cat.topic"]}</label><select id="topic" name="topic">{opts(TOPICS, topic)}</select></p>
<p><label for="level">{T["cat.level"]}</label><select id="level" name="level">{opts(LEVELS, level)}</select></p>
<button type="submit" class="cta">{T["cat.go"]}</button><a href="/courses">{T["cat.reset"]}</a></form>
<p class="dim">{T["cat.count"]}: <strong>{len(rows) if fixed else total}</strong></p>{grid}""")

    @app.get("/courses/{cid}")
    async def course(cid: str, request: Request):
        c, u, L = lab.db.courses.get(cid), me(request), lang(request)
        if not c:
            return missing(request)
        T = {k: v[L] for k, v in TEXT.items()}
        record = u.study.get(cid) if u else None
        if record:
            nxt = next((n for n in range(1, len(c.lessons) + 1) if n not in record.done), 1)
            act = meter(c, record, L) + f'<a class="cta" href="/learn/{cid}/{nxt}">{T["c.continue"]}</a>'
            if earned(c, record):
                act += f' <a class="ghost" href="/certificate/{cid}">{T["x.view"]}</a>'
        else:
            act = f'<form method="post" action="/courses/{cid}/enrol"><button class="cta" type="submit">{T["c.enrol"]}</button></form>'
        plan = "".join(f"<li>{e(x[L])}</li>" for x in c.lessons)
        reviews = "".join(f'<figure class="say"><blockquote>{t[L]}</blockquote><figcaption>{who[L]}, {n}/5</figcaption></figure>' for n, who, t in REVIEWS)
        return page(request, c.title[L], f"""<div class="intro"><div><p class="tags"><span>{TOPICS[c.topic][L]}</span><span>{LEVELS[c.level][L]}</span></p><h1>{e(c.title[L])}</h1><p class="lead">{e(c.text[L])}</p>
<ul class="facts"><li>{T["c.length"]}: {c.hours} {T["c.hours"]}</li><li>{T["c.lessons"]}: {len(c.lessons)}</li><li>{T["c.teacher"]}: {e(c.teacher[L])}</li></ul>{act}</div><img src="/art/{cid}.svg" width="480" height="220" alt=""></div>
<div class="tabset"><div role="tablist" aria-label="{e(c.title[L])}">
<button role="tab" id="t-plan" aria-controls="p-plan" aria-selected="true" type="button">{T["c.plan"]}</button><button role="tab" id="t-who" aria-controls="p-who" aria-selected="false" type="button">{T["c.about"]}</button><button role="tab" id="t-say" aria-controls="p-say" aria-selected="false" type="button">{T["c.reviews"]}</button></div>
<div role="tabpanel" id="p-plan" aria-labelledby="t-plan"><ol class="plan">{plan}</ol><p>{T["c.rule_quiz"] if c.quiz else T["c.rule"]}</p></div>
<div role="tabpanel" id="p-who" aria-labelledby="t-who" hidden><h2>{e(c.teacher[L])}</h2><p>{e(c.bio[L])}</p></div>
<div role="tabpanel" id="p-say" aria-labelledby="t-say" hidden>{reviews}</div></div>""")

    def meter(c, record, L):
        p = percent(c, record)
        return (f'<div class="meter"><span>{TEXT["l.progress"][L]}: <strong>{p}%</strong></span><progress max="100" value="{p}" aria-label="{TEXT["l.progress"][L]}"></progress>'
                f'<span class="dim">{len(record.done)} {TEXT["l.of"][L]} {len(c.lessons)} {TEXT["l.lessons"][L]}</span></div>')

    def login_first(request, back=None):
        return go("/login?" + urlencode({"next": back or request.url.path}))

    @app.post("/courses/{cid}/enrol")
    async def enrol(cid: str, request: Request):
        c, u = lab.db.courses.get(cid), me(request)
        if not c:
            return missing(request)
        if not u:
            return login_first(request, f"/courses/{cid}")
        u.study.setdefault(cid, SimpleNamespace(done=set(), score=None, finished=None))
        sess(request)["note"] = "n.enrolled"
        return go(f"/learn/{cid}/1")

    def enter(cid, request):
        """Course, record and an early response when the visitor may not open it."""
        c, u = lab.db.courses.get(cid), me(request)
        if not c:
            return None, None, missing(request)
        if not u:
            return None, None, login_first(request)
        if cid not in u.study:
            sess(request)["note"] = "n.need"
            return None, None, go(f"/courses/{cid}")
        return c, u.study[cid], None

    def outline(c, record, L, now):
        items = "".join(f'<li class="{"ok" if n in record.done else ""}"><a href="/learn/{c.id}/{n}"{" aria-current=page" if n == now else ""}>{e(x[L])}</a></li>' for n, x in enumerate(c.lessons, 1))
        quiz = f'<li class="qz"><a href="/learn/{c.id}/quiz"{" aria-current=page" if now == "quiz" else ""}>{TEXT["l.quiz"][L]}</a></li>' if c.quiz else ""
        return f'<aside class="side"><h2><a href="/courses/{c.id}">{e(c.title[L])}</a></h2>{meter(c, record, L)}<ol>{items}{quiz}</ol></aside>'

    @app.get("/learn/{cid}/quiz")
    async def quiz(cid: str, request: Request):
        c, record, stop = enter(cid, request)
        return stop or (quiz_page(request, c, record, {}, False) if c.quiz else missing(request))

    def quiz_page(request, c, record, given, warn):
        L = lang(request)
        T = {k: v[L] for k, v in TEXT.items()}
        blocks = ""
        for i, (question, options, _) in enumerate(c.quiz):
            rows = ""
            for n, option in enumerate(options):
                box = f'<input type="radio" name="a{i}" value="{n}"{" checked" if given.get(f"a{i}") == str(n) else ""}>'
                rows += f'<label class="opt">{box} <span>{e(option[L])}</span></label>' if fixed else f'<div class="opt">{box} <span>{e(option[L])}</span></div>'
            blocks += f'<fieldset><legend>{i + 1}. {e(question[L])}</legend>{rows}</fieldset>'
        send = T["q.submit"] if fixed or L else "quiz.submit_answers"
        return page(request, T["q.title"], f'<div class="study">{outline(c, record, L, "quiz")}<section class="paper"><h1>{T["q.title"]}</h1><p>{T["q.rule"]}</p>'
                    + (f'<p class="wrong" role="alert">{T["q.missing"]}</p>' if warn else "")
                    + f'<form method="post" action="/learn/{c.id}/quiz">{blocks}<button type="submit" class="cta">{send}</button></form></section></div>', 422 if warn else 200)

    @app.post("/learn/{cid}/quiz")
    async def quiz_post(cid: str, request: Request):
        c, record, stop = enter(cid, request)
        if stop or not c.quiz:
            return stop or missing(request)
        f = await fields(request)
        if any(f.get(f"a{i}") not in [str(n) for n in range(len(x[1]))] for i, x in enumerate(c.quiz)):
            return quiz_page(request, c, record, f, True)
        given = [int(f[f"a{i}"]) for i in range(len(c.quiz))]
        counted = c.quiz if fixed else c.quiz[:-1]
        score = sum(given[i] == x[2] for i, x in enumerate(counted))
        record.score = max(record.score or 0, score)
        settle(c, record)
        sess(request)["result"] = {"cid": cid, "given": given, "score": score}
        return go(f"/learn/{cid}/result")

    @app.get("/learn/{cid}/result")
    async def result(cid: str, request: Request):
        c, record, stop = enter(cid, request)
        if stop:
            return stop
        r, L = sess(request).get("result"), lang(request)
        if not r or r["cid"] != cid:
            return go(f"/learn/{cid}/quiz") if c.quiz else missing(request)
        T = {k: v[L] for k, v in TEXT.items()}
        ok, n = passed(c, r["score"]), len(c.quiz)
        rows = "".join(f'<li class="{"good" if g == right else "bad"}"><strong>{e(question[L])}</strong><br>{T["r.right"] if g == right else T["r.wrong"] + ": " + e(options[right][L])}</li>' for g, (question, options, right) in zip(r["given"], c.quiz))
        more = f' <a class="cta" href="/certificate/{cid}">{T["x.view"]}</a>' if earned(c, record) else ""
        return page(request, T["r.title"], f'<div class="study">{outline(c, record, L, "quiz")}<section class="paper"><h1>{T["r.title"]}</h1><p class="score">{T["r.score"]}: <strong>{r["score"]} {T["l.of"]} {n}</strong> ({r["score"] * 100 // n}%)</p>'
                    f'<p class="{"right" if ok else "wrong"}">{T["r.pass"] if ok else T["r.fail"]}</p><ol class="review">{rows}</ol><a class="ghost" href="/learn/{cid}/quiz">{T["r.again"]}</a> <a class="ghost" href="/courses/{cid}">{T["r.back"]}</a>{more}</section></div>')

    @app.get("/learn/{cid}/{n}")
    async def lesson(cid: str, n: str, request: Request):
        c, record, stop = enter(cid, request)
        if stop:
            return stop
        if not n.isascii() or not n.isdecimal() or not 1 <= int(n) <= len(c.lessons):
            return missing(request)
        n, L = int(n), lang(request)
        T = {k: v[L] for k, v in TEXT.items()}
        name = c.lessons[n - 1][L]
        if L:
            text = (f"<p>In this lesson we look at “{e(name)}” as part of {e(c.title[1])}. We start with a short example, then explain the idea step by step.</p><h2>{T['l.goal']}</h2><p>By the end you can explain the idea in your own words and use it in a small task.</p>"
                    f"<h2>{T['l.try']}</h2><p>Write down one situation from your own work where this lesson would help, then apply it before you move on.</p>")
        else:
            text = (f"<p>نتناول في هذا الدرس موضوع «{e(name)}» ضمن دورة {e(c.title[0])}. نبدأ بمثال قصير ثم نشرح الفكرة خطوة بخطوة.</p><h2>{T['l.goal']}</h2><p>في نهاية الدرس ستتمكن من شرح الفكرة بكلماتك واستخدامها في مهمة صغيرة.</p>"
                    f"<h2>{T['l.try']}</h2><p>اكتب موقفاً من عملك يفيدك فيه هذا الدرس، ثم طبّقه قبل أن تنتقل إلى الدرس التالي.</p>")
        file = f"/files/{cid}-{n}.txt" if fixed or (cid, n) != ("python-basics", 4) else f"/files/{cid}-{n}-v2.txt"
        done = f'<p class="right">{T["l.is_done"]}</p>' if n in record.done else f'<form method="post" action="/learn/{cid}/{n}/done"><button type="submit" class="cta">{T["l.done"]}</button></form>'
        prev = f'<a class="ghost" href="/learn/{cid}/{n - 1}">{T["l.prev"]}</a>' if n > 1 else "<span></span>"
        nxt = f'<a class="ghost" href="/learn/{cid}/{n + 1}">{T["l.next"]}</a>' if n < len(c.lessons) else (f'<a class="ghost" href="/learn/{cid}/quiz">{T["l.quiz"]}</a>' if c.quiz else f'<a class="ghost" href="/courses/{cid}">{T["r.back"]}</a>')
        return page(request, name, f'<div class="study">{outline(c, record, L, n)}<article class="paper"><h1>{n}. {e(name)}</h1>{text}<div class="files"><h2>{T["l.files"]}</h2><a href="{file}" download>{T["l.summary"]}</a></div>{done}<div class="turn">{prev}{nxt}</div></article></div>', kind="lesson")

    @app.post("/learn/{cid}/{n}/done")
    async def lesson_done(cid: str, n: str, request: Request):
        c, record, stop = enter(cid, request)
        if stop:
            return stop
        if not n.isascii() or not n.isdecimal() or not 1 <= int(n) <= len(c.lessons):
            return missing(request)
        record.done.add(int(n))
        settle(c, record)
        sess(request)["note"] = "n.lesson"
        return go(f"/learn/{cid}/{min(int(n) + 1, len(c.lessons))}")

    @app.get("/files/{name}")
    async def files(name: str, request: Request):
        m = re.fullmatch(r"([a-z-]+)-(\d+)\.txt", name)
        c = m and lab.db.courses.get(m[1])
        if not c or not 1 <= int(m[2]) <= len(c.lessons):
            return missing(request)
        title = c.lessons[int(m[2]) - 1]
        return Response(f"{c.title[0]}\n{m[2]}. {title[0]}\n\n{c.title[1]}\n{m[2]}. {title[1]}\n\n{c.text[0]}\n{c.text[1]}\n", media_type="text/plain",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/certificate/{cid}")
    async def certificate(cid: str, request: Request):
        c, record, stop = enter(cid, request)
        if stop:
            return stop
        if fixed and not earned(c, record):
            sess(request)["note"] = "x.not"
            return go(f"/courses/{cid}")
        L = lang(request)
        T = {k: v[L] for k, v in TEXT.items()}
        return page(request, T["x.title"], f'<section class="cert"><img src="/favicon.ico" width="64" height="64" alt=""><h1>{T["x.title"]}</h1><p>{T["x.to"]}</p><p class="who">{e(me(request).name)}</p><p>{T["x.did"]}</p><p class="what">{e(c.title[L])}</p>'
                    f'<p class="dim">{T["c.length"]}: {c.hours} {T["c.hours"]} · {T["x.date"]}: {day(record.finished or date.today(), L)}</p></section><p class="center"><button type="button" class="cta" data-print>{T["x.print"]}</button></p>')

    @app.get("/me")
    async def mine(request: Request):
        u, L = me(request), lang(request)
        if not u:
            return login_first(request)
        T = {k: v[L] for k, v in TEXT.items()}
        rows = ""
        for cid, record in u.study.items():
            c = lab.db.courses[cid]
            best = f'<p class="dim">{T["m.best"]}: {record.score} {T["l.of"]} {len(c.quiz)}</p>' if record.score is not None else ""
            cert = f' <a class="ghost" href="/certificate/{cid}">{T["x.view"]}</a>' if earned(c, record) else ""
            rows += f'<li class="slab"><h2>{e(c.title[L])}</h2>{meter(c, record, L)}{best}<a class="cta" href="/courses/{cid}">{T["m.open"]}</a>{cert}</li>'
        return page(request, T["m.title"], f'<h1>{T["m.hello"]} {e(u.name.split()[0])}</h1>' + (f'<ul class="stack">{rows}</ul>' if rows else f'<p class="slab">{T["m.none"]} <a href="/courses">{T["home.cta"]}</a></p>'))

    def box(name, label, value="", kind="text", auto="", error="", hint=""):
        tail = f'<small>{hint}</small>' if hint else ""
        tail += f'<em class="wrong" id="{name}-e">{error}</em>' if error else ""
        return f'<p class="ctl"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" dir="auto" value="{e(value)}" autocomplete="{auto or "off"}"{f""" aria-invalid="true" aria-describedby="{name}-e" """ if error else ""}>{tail}</p>'

    def settings_page(request, v, errors, status=200):
        L = lang(request)
        T = {k: x[L] for k, x in TEXT.items()}
        return page(request, T["s.title"], f'<section class="slab form"><h1>{T["s.title"]}</h1><form method="post" action="/me/settings">{box("name", T["f.name"], v["name"], auto="name", error=errors.get("name", ""))}{box("city", T["f.city"], v["city"], auto="address-level2")}'
                    f'<p class="ctl"><label for="bio">{T["f.bio"]}</label><textarea id="bio" name="bio" rows="3" dir="auto">{e(v["bio"])}</textarea></p><p><label class="check"><input type="checkbox" name="remind" value="1"{" checked" if v["remind"] else ""}> {T["f.remind"]}</label></p><button type="submit" class="cta">{T["s.save"]}</button></form></section>', status)

    @app.get("/me/settings")
    async def settings(request: Request):
        u = me(request)
        return settings_page(request, vars(u), {}) if u else login_first(request)

    @app.post("/me/settings")
    async def settings_post(request: Request):
        u, f = me(request), await fields(request)
        if not u:
            return login_first(request)
        v = {"name": f.get("name", ""), "city": f.get("city", ""), "bio": f.get("bio", ""), "remind": "remind" in f}
        if not v["name"]:
            return settings_page(request, v, {"name": TEXT["e.name"][lang(request)]}, 422)
        if not fixed:
            v.pop("city")
        for k, value in v.items():
            setattr(u, k, value)
        sess(request)["note"] = "s.saved"
        return go("/me/settings")

    def gate(request, which, v, errors, status=200):
        L = lang(request)
        T = {k: x[L] for k, x in TEXT.items()}
        nxt = quote(local_path(request.query_params.get("next"), "/me"), safe="")
        top = f'<p class="wrong" role="alert">{T[errors["top"]]}</p>' if "top" in errors else ""
        err = {k: T[x] for k, x in errors.items()}
        name = box("name", T["f.name"], v.get("name", ""), auto="name", error=err.get("name", "")) if which == "signup" else ""
        password = box("password", T["f.password"], "", "password", "new-password" if which == "signup" else "current-password", err.get("password", ""), T["f.pwhint"] if which == "signup" else "")
        other = f'{T["g.have"]} <a href="/login">{T["nav.login"]}</a>' if which == "signup" else f'{T["g.new"]} <a href="/signup">{T["nav.signup"]}</a>'
        return page(request, T[f"nav.{which}"], f'<section class="slab form"><h1>{T[f"nav.{which}"]}</h1>{top}<form method="post" action="/{which}?next={nxt}">{name}{box("email", T["f.email"], v.get("email", ""), "email", "email", err.get("email", ""))}{password}<button type="submit" class="cta">{T[f"nav.{which}"]}</button></form><p>{other}</p></section>', status)

    @app.get("/login")
    async def login(request: Request):
        return gate(request, "login", {}, {})

    @app.post("/login")
    async def login_post(request: Request):
        f = await fields(request)
        u = next((u for u in lab.db.users if u.email == f.get("email", "").lower() and u.password == f.get("password")), None)
        if not u:
            return gate(request, "login", f, {"top": "e.login"}, 401)
        sess(request).update(uid=u.id, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/me"))

    @app.get("/signup")
    async def signup(request: Request):
        return gate(request, "signup", {}, {})

    @app.post("/signup")
    async def signup_post(request: Request):
        f, errors = await fields(request), {}
        email = f.get("email", "").lower()
        if not f.get("name"):
            errors["name"] = "e.name"
        if not valid_email(email):
            errors["email"] = "e.email"
        elif any(u.email == email for u in lab.db.users):
            errors["email"] = "e.taken"
        if len(f.get("password", "")) < 8:
            errors["password"] = "e.password"
        if errors:
            return gate(request, "signup", f, errors, 422)
        uid = max(u.id for u in lab.db.users) + 1
        lab.db.users.append(SimpleNamespace(id=uid, name=f["name"], email=email, password=f["password"], city="", bio="", remind=False, study={}))
        sess(request).update(uid=uid, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/me"))

    @app.post("/logout")
    async def logout(request: Request):
        s = sess(request)
        keep = s.get("lang")
        s.clear()
        if keep:
            s.update(lang=keep, _rotate=True)
        return go("/")

    app.state.lab = lab
    return app
