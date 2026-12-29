"""Nakhlah Clinic: appointments, results and a reception desk, in Arabic and English."""

import re
from datetime import date, timedelta
from urllib.parse import quote
from zlib import crc32

from fastapi import Request
from fastapi.responses import HTMLResponse

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#12594f"/>'
        '<path d="M16 7v18M7 16h18" stroke="#fff" stroke-width="4" stroke-linecap="round"/></svg>')
FRIDAY = 4
DAYS = {"ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
        "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
MONTHS = {"ar": ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
          "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]}
SPECS = {"family": ("طب الأسرة", "Family medicine"), "pediatrics": ("طب الأطفال", "Pediatrics"), "dermatology": ("الأمراض الجلدية", "Dermatology"),
         "dentistry": ("طب الأسنان", "Dentistry"), "cardiology": ("أمراض القلب", "Cardiology")}
MORNING = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]
EVENING = ["16:00", "16:30", "17:00", "17:30", "18:00", "18:30"]
DOCTORS = {
    "salma-alharthy": dict(ar="د. سلمى الحارثي", en="Dr Salma Alharthy", spec="family", hours=MORNING + EVENING, fee=180, room=3,
                           bio=("متابعة الأمراض المزمنة والفحوصات السنوية للعائلة.", "Long-term conditions and yearly check-ups for the whole family.")),
    "nabil-qasimi": dict(ar="د. نبيل القاسمي", en="Dr Nabil Qasimi", spec="family", hours=EVENING, fee=180, room=4,
                         bio=("طبيب أسرة يهتم بصحة كبار السن.", "A family doctor with a special interest in older patients.")),
    "lina-bakhit": dict(ar="د. لينا بخيت", en="Dr Lina Bakhit", spec="pediatrics", hours=MORNING + EVENING, fee=220, room=1,
                        bio=("نمو الأطفال وتطعيماتهم من الولادة حتى 14 عامًا.", "Growth and vaccinations, from birth to 14 years.")),
    "hatim-ruwaili": dict(ar="د. حاتم الرويلي", en="Dr Hatim Ruwaili", spec="dermatology", hours=MORNING, fee=260, room=6,
                          bio=("حب الشباب والأكزيما وفحص الشامات.", "Acne, eczema and mole checks.")),
    "dana-otaiq": dict(ar="د. دانة العتيق", en="Dr Dana Otaiq", spec="dermatology", hours=EVENING, fee=260, room=6,
                       bio=("أمراض الشعر والجلد لدى البالغين.", "Hair and skin conditions in adults.")),
    "faris-mandil": dict(ar="د. فارس منديل", en="Dr Faris Mandil", spec="dentistry", hours=MORNING + EVENING, fee=150, room=8,
                         bio=("الفحص الدوري والحشوات وعلاج الجذور.", "Check-ups, fillings and root canal treatment.")),
    "amal-zaydan": dict(ar="د. أمل زيدان", en="Dr Amal Zaydan", spec="cardiology", hours=MORNING, fee=320, room=5,
                        bio=("ضغط الدم واضطراب النبض وتخطيط القلب.", "Blood pressure, irregular heartbeat and ECG.")),
}
STATUS = {"confirmed": ("مؤكد", "Confirmed"), "arrived": ("حضر المريض", "Arrived"), "completed": ("مكتمل", "Completed"), "cancelled": ("ملغى", "Cancelled")}
FAQ = [("هل أحتاج إلى تحويل لزيارة الاختصاصي؟", "Do I need a referral to see a specialist?", "لا، يمكنك الحجز مباشرة مع أي طبيب في العيادة.", "No. You can book directly with any doctor in the clinic."),
       ("كيف أغيّر موعدي؟", "How do I change my appointment?", "افتح الموعد من صفحة مواعيدي ثم اختر تغيير الموعد. يحل الموعد الجديد محل القديم.", "Open it from My appointments and choose Change time. The new time replaces the old one."),
       ("متى تظهر نتائج التحاليل؟", "When will my test results appear?", "خلال يومي عمل من أخذ العينة، ولا يراها غيرك وطبيبك.", "Within two working days of the sample. Only you and your doctor can see them."),
       ("متى تفتح العيادة؟", "When is the clinic open?", "من السبت إلى الخميس، من 9:00 صباحًا إلى 7:00 مساءً. العيادة مغلقة يوم الجمعة.", "Saturday to Thursday, 9:00 am to 7:00 pm. The clinic is closed on Fridays.")]


def workday(offset: int) -> str:
    d = date.today() + timedelta(offset)
    return (d + timedelta(1 if offset >= 0 else -1) if d.weekday() == FRIDAY else d).isoformat()


def seed():
    people = {
        1: dict(ar="هدى السالمي", en="Huda Salmi", email="huda@nakhlah.example", pw="Nakhla-2026!", role="patient", born="1988-04-12", phone="+966500000142", emergency="+966500000177"),
        2: dict(ar="عمر باوزير", en="Omar Bawazir", email="omar@nakhlah.example", pw="Sidra-2026!", role="patient", born="1979-11-03", phone="+966500000258", emergency=""),
        3: dict(ar="ريم الشمراني", en="Reem Shamrani", email="reem@nakhlah.example", pw="Desk-2026!", role="receptionist", born="1994-02-20", phone="+966500000300", emergency=""),
        4: dict(ar="نورة العمودي", en="Noura Amoudi", email="noura@mail.example", pw=None, role="patient", born="2001-07-30", phone="+966500000419", emergency=""),
        5: dict(ar="سامي حداد", en="Sami Haddad", email="sami@mail.example", pw=None, role="patient", born="1965-01-17", phone="+966500000533", emergency="+966500000534"),
        6: dict(ar="ليلى مراد", en="Layla Murad", email="layla@mail.example", pw=None, role="patient", born="2016-09-08", phone="+966500000608", emergency="+966500000609"),
    }
    rows = [(1, "salma-alharthy", -84, "10:00", "فحص سنوي", "completed"), (1, "hatim-ruwaili", -19, "09:30", "حساسية في اليد", "completed"),
            (1, "amal-zaydan", 4, "10:30", "متابعة ضغط الدم", "confirmed"), (2, "faris-mandil", -33, "17:00", "ألم في ضرس", "completed"),
            (2, "salma-alharthy", 6, "16:30", "تجديد وصفة", "confirmed"), (4, "lina-bakhit", 0, "09:30", "تطعيم", "confirmed"),
            (5, "amal-zaydan", 0, "10:00", "تخطيط قلب", "confirmed"), (6, "lina-bakhit", 0, "11:00", "سعال مستمر", "confirmed"),
            (5, "salma-alharthy", 1, "09:00", "مراجعة تحليل السكر", "confirmed"), (4, "dana-otaiq", 2, "17:30", "تساقط الشعر", "confirmed")]
    visits = {3001 + n: dict(id=3001 + n, who=w, doctor=d, day=workday(off), time=t, reason=r, status=s, phone=people[w]["phone"])
              for n, (w, d, off, t, r, s) in enumerate(rows)}
    results = {
        7101: dict(who=1, name=("صورة الدم الكاملة", "Full blood count"), day=workday(-82), doctor="salma-alharthy",
                   rows=[("Hemoglobin", "13.1", "g/dL", "12.0–15.5"), ("White cells", "6.4", "10⁹/L", "4.0–11.0"), ("Platelets", "251", "10⁹/L", "150–400")]),
        7102: dict(who=2, name=("السكر التراكمي", "HbA1c"), day=workday(-60), doctor="salma-alharthy",
                   rows=[("HbA1c", "7.9", "%", "4.0–5.6"), ("Fasting glucose", "9.2", "mmol/L", "3.9–5.6")]),
        7103: dict(who=1, name=("فيتامين د", "Vitamin D"), day=workday(-17), doctor="hatim-ruwaili", rows=[("25-OH vitamin D", "22", "ng/mL", "30–100")]),
        7104: dict(who=2, name=("دهون الدم", "Lipid profile"), day=workday(-30), doctor="nabil-qasimi",
                   rows=[("Total cholesterol", "5.8", "mmol/L", "< 5.2"), ("HDL", "1.1", "mmol/L", "> 1.0"), ("LDL", "3.9", "mmol/L", "< 3.4")]),
    }
    return dict(people=people, visits=visits, results=results, messages=[])


def create_app(fixed: bool = False):
    lab = Lab("clinic", fixed, "nakhlah_sid", seed, ICON)
    app = lab.app
    app.state.lab = lab
    css = lab.asset("clinic.css", "clinic.css")

    class View:
        """The visitor, the language and the page frame of one request."""

        def __init__(self, request: Request):
            self.request, self.s = request, sess(request)
            self.lang = self.s.get("lang", "ar")
            self.user = lab.db["people"].get(self.s.get("uid"))
            self.uid = self.s.get("uid")

        def t(self, ar, en):
            return en if self.lang == "en" else ar

        def problem(self, ar, en):
            return self.t(ar, en) if fixed else en

        def name(self, row):
            return e(row[self.lang])

        def day(self, iso):
            d = date.fromisoformat(iso)
            return f'{DAYS[self.lang][d.weekday()]} {d.day} {MONTHS[self.lang][d.month - 1]} {d.year}'

        def visit_day(self, iso):
            if fixed or self.lang == "en":
                return self.day(iso)
            d = date.fromisoformat(iso)
            return f'{DAYS["ar"][d.isoweekday() % 7]} {d.day} {MONTHS["ar"][d.month - 1]} {d.year}'

        def time(self, hhmm):
            h, m = int(hhmm[:2]), hhmm[3:]
            return f'{h if h <= 12 else h - 12}:{m} ' + (self.t("ص", "am") if h < 12 else self.t("م", "pm"))

        def status(self, key):
            return f'<span class="tag {key}">{self.t(*STATUS[key])}</span>'

        def page(self, title, body, code=200, wide=False):
            t, r = self.t, self.request
            here = r.url.path + (f"?{r.url.query}" if r.url.query else "")
            links = [("/doctors", t("الأطباء", "Doctors")), ("/faq", t("أسئلة شائعة", "Questions")), ("/contact", t("اتصل بنا", "Contact"))]
            if self.user and self.user["role"] == "receptionist":
                links = [("/reception", t("جدول اليوم", "Day schedule")), ("/reception/patients", t("المرضى", "Patients")), *links[:1]]
            elif self.user:
                links = [links[0], ("/appointments", t("مواعيدي", "My appointments")), ("/results", t("نتائجي", "My results")), *links[1:]]
            nav = "".join(f'<li><a href="{h}"{" aria-current=page" if r.url.path == h else ""}>{x}</a></li>' for h, x in links)
            if self.user:
                me = (f'<a class="me" href="/profile">{self.name(self.user)}</a>'
                      f'<form method="post" action="/logout"><button class="plain">{t("تسجيل الخروج", "Sign out")}</button></form>')
            else:
                me = f'<a class="me" href="/login">{t("تسجيل الدخول", "Sign in")}</a>'
            other, label = ("ar", "العربية") if self.lang == "en" else ("en", "English")
            flash = self.s.pop("flash", None)
            note = f'<p class="flash" role="status">{e(flash)}</p>' if flash else ""
            html = f"""<!DOCTYPE html>
<html lang="{self.lang}" dir="{"ltr" if self.lang == "en" else "rtl"}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {t("عيادة نخلة", "Nakhlah Clinic")}</title>
<meta name="description" content="{t("احجز موعدك في عيادة نخلة واطلع على نتائجك.", "Book an appointment at Nakhlah Clinic and read your results.")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"></head><body>
<a class="skip" href="#main">{t("انتقل إلى المحتوى", "Skip to content")}</a>
<header class="top"><a class="brand" href="/">{t("عيادة نخلة", "Nakhlah Clinic")}</a>
<nav aria-label="{t("القائمة الرئيسية", "Main menu")}"><ul>{nav}</ul></nav>
<div class="side"><a lang="{other}" href="/lang/{other}?next={quote(here, safe="")}">{label}</a>{me}</div></header>
<main id="main" class="{"wide" if wide else "main"}">{note}{body}</main>
<footer><div><strong>{t("عيادة نخلة", "Nakhlah Clinic")}</strong><p>{t("شارع الواحة 14، حي الياسمين", "14 Waha Street, Yasmin district")}</p></div>
<div><strong>{t("ساعات العمل", "Opening hours")}</strong><p>{t("السبت – الخميس: 9:00 ص – 7:00 م", "Saturday – Thursday: 9:00 am – 7:00 pm")}<br>{t("الجمعة: مغلق", "Friday: closed")}</p></div>
<div><strong>{t("الهاتف", "Phone")}</strong><p><a href="tel:+966110000120" dir="ltr">+966 11 000 0120</a></p></div></footer></body></html>"""
            return HTMLResponse(html, code, headers={"Cache-Control": "no-store"} if self.user else None)

        def missing(self):
            t = self.t
            return self.page(t("الصفحة غير موجودة", "Page not found"), f'<h1>{t("لم نجد هذه الصفحة", "We could not find this page")}</h1><p>{t("تحقق من الرابط أو", "Check the address or")} <a href="/">{t("عد إلى الرئيسية", "go back to the home page")}</a>.</p>', 404)

    def crash(request, error):
        v = View(request)
        return v.page(v.t("حدث خطأ", "Something went wrong"), f'<h1>{v.t("حدث خطأ لدينا", "Something went wrong on our side")}</h1><p>{v.t("حاول مرة أخرى بعد قليل.", "Please try again in a moment.")}</p>', 500)

    lab.not_found = lambda request: View(request).missing()
    lab.crash_page = crash

    def gate(v, role="patient"):
        """A response when the visitor may not be here, otherwise None."""
        if not v.user:
            r = v.request
            path = r.url.path + (f"?{r.url.query}" if r.url.query else "")
            return go("/login?next=" + quote(path if r.method == "GET" else "/", safe=""))
        if v.user["role"] != role:
            return v.page(v.t("لا يمكنك فتح هذه الصفحة", "You cannot open this page"), f'<h1>{v.t("هذه الصفحة ليست متاحة لحسابك", "This page is not available to your account")}</h1><p><a href="/">{v.t("الرئيسية", "Home page")}</a></p>', 403)
        return None

    def errors_box(v, errs):
        return f'<div class="errors" role="alert"><p>{v.t("يرجى تصحيح ما يلي:", "Please correct the following:")}</p><ul>{"".join(f"<li>{e(x)}</li>" for x in errs)}</ul></div>' if errs else ""

    def field(name, label, value="", kind="text", extra="", hint=""):
        tip = f'<span class="hint" id="{name}-hint">{hint}</span>' if hint else ""
        described = f' aria-describedby="{name}-hint"' if hint else ""
        return f'<div class="field"><label for="{name}">{label}</label>{tip}<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"{described} {extra}></div>'

    def phone_ok(value):
        return bool(re.fullmatch(r"\+?\d[\d ]{7,15}", value))

    def open_days(doctor):
        days = [(date.today() + timedelta(n)) for n in range(1, 11)]
        return [d.isoformat() for d in days if not fixed or d.weekday() != FRIDAY]

    def busy(slug, day, time):
        if crc32(f"{slug}{day}{time}".encode()) % 4 == 0:
            return True
        return fixed and any(x["doctor"] == slug and x["day"] == day and x["time"] == time and x["status"] != "cancelled" for x in lab.db["visits"].values())

    def split_slot(slug, slot):
        day, _, time = (slot or "").partition("T")
        return (day, time) if day in open_days(slug) and time in DOCTORS[slug]["hours"] else (None, None)

    def picker(v, slug, chosen, link, days_link):
        t, days = v.t, open_days(slug)
        chosen = chosen if chosen in days else days[0]
        tabs = "".join(f'<li><a href="{days_link}date={d}"{" aria-current=date" if d == chosen else ""}>{v.day(d).rsplit(" ", 1)[0]}</a></li>' for d in days)
        slots = "".join(f'<li><span class="slot gone">{v.time(x)}<span class="sr"> ({t("محجوز", "booked")})</span></span></li>' if busy(slug, chosen, x)
                        else f'<li><a class="slot" href="{link}slot={chosen}T{x}">{v.time(x)}</a></li>' if link else f'<li><span class="slot">{v.time(x)}</span></li>' for x in DOCTORS[slug]["hours"])
        return f'<ul class="days">{tabs}</ul><h3>{v.day(chosen)}</h3><ul class="slots">{slots}</ul><p class="hint">{t("الأوقات المشطوبة محجوزة.", "Times that are crossed out are booked.")}</p>'

    def clash(uid, day, time, but=None):
        return any(x["who"] == uid and x["day"] == day and x["time"] == time and x["status"] == "confirmed" and x["id"] != but for x in lab.db["visits"].values())

    # --- public pages

    @app.get("/")
    def home(request: Request):
        v = View(request)
        t = v.t
        count = {k: sum(d["spec"] == k for d in DOCTORS.values()) for k in SPECS}
        number = lambda n: t({1: "طبيب واحد", 2: "طبيبان"}.get(n, f"{n} أطباء"), "1 doctor" if n == 1 else f"{n} doctors")  # noqa: E731
        cards = "".join(f'<li><a href="/doctors?speciality={k}"><strong>{t(*x)}</strong><span>{number(count[k])}</span></a></li>' for k, x in SPECS.items())
        return v.page(t("احجز موعدك", "Book your appointment"), f"""<section class="hero"><h1>{t("طبيبك أقرب مما تظن", "Your doctor, closer than you think")}</h1>
<p>{t("اختر الطبيب والوقت المناسب، وأكد موعدك في دقيقة.", "Choose a doctor and a time that suits you, and confirm in a minute.")}</p>
<a class="btn" href="/doctors">{t("احجز موعدًا", "Book an appointment")}</a></section>
<h2>{t("التخصصات", "Specialities")}</h2><ul class="cards">{cards}</ul>
<h2>{t("كيف يتم الحجز؟", "How it works")}</h2><ol class="steps"><li>{t("اختر التخصص والطبيب.", "Choose a speciality and a doctor.")}</li><li>{t("اختر يومًا ووقتًا متاحًا.", "Pick a free day and time.")}</li><li>{t("اكتب سبب الزيارة وأكد.", "Tell us why you are coming and confirm.")}</li></ol>""")

    @app.get("/lang/{code}")
    def language(code: str, request: Request, next: str = "/"):
        if code not in ("ar", "en"):
            return lab.not_found(request)
        sess(request)["lang"] = code
        return go(local_path(next, "/"))

    @app.get("/doctors")
    def doctors(request: Request, speciality: str = "", q: str = ""):
        v = View(request)
        t = v.t
        code = speciality if fixed else {"dermatology": "skin"}.get(speciality, speciality)
        rows = [(k, d) for k, d in DOCTORS.items() if (not code or d["spec"] == code) and (not q.strip() or q.strip().lower() in (d["ar"] + " " + d["en"]).lower())]
        options = f'<option value="">{t("كل التخصصات", "All specialities")}</option>' + "".join(f'<option value="{k}"{" selected" if k == speciality else ""}>{t(*x)}</option>' for k, x in SPECS.items())
        cards = "".join(f'<article class="doc"><div class="face" aria-hidden="true">{e(d[v.lang].split(" ")[1][:1])}</div><div><h2><a href="/doctors/{k}">{v.name(d)}</a></h2><p>{t(*SPECS[d["spec"]])}</p><p class="hint">{t("رسوم الكشف", "Consultation fee")}: {d["fee"]} {t("ريال", "SAR")}</p></div></article>' for k, d in rows)
        empty = f'<p class="empty">{t("لا يوجد أطباء مطابقون لاختيارك.", "No doctors match your choice.")}</p>'
        return v.page(t("الأطباء", "Doctors"), f"""<h1>{t("أطباؤنا", "Our doctors")}</h1><form class="bar" method="get" action="/doctors">
<div class="field"><label for="speciality">{t("التخصص", "Speciality")}</label><select id="speciality" name="speciality">{options}</select></div>
{field("q", t("اسم الطبيب", "Doctor's name"), q, "search")}<button class="btn">{t("بحث", "Search")}</button></form><div class="docs">{cards or empty}</div>""")

    @app.get("/doctors/{slug}")
    def doctor(slug: str, request: Request, date: str = ""):
        v = View(request)
        d = DOCTORS.get(slug)
        if not d:
            return v.missing()
        t = v.t
        return v.page(d[v.lang], f"""<p><a href="/doctors">{t("كل الأطباء", "All doctors")}</a></p><h1>{v.name(d)}</h1>
<p class="lead">{t(*SPECS[d["spec"]])}. {t(*d["bio"])}</p><dl class="facts"><div><dt>{t("رسوم الكشف", "Consultation fee")}</dt><dd>{d["fee"]} {t("ريال", "SAR")}</dd></div><div><dt>{t("الغرفة", "Room")}</dt><dd>{d["room"]}</dd></div></dl>
<h2>{t("اختر موعدًا", "Choose a time")}</h2>{picker(v, slug, date, "" if v.user and v.user["role"] == "receptionist" else f"/book/{slug}?", f"/doctors/{slug}?")}""")

    @app.get("/faq")
    def faq(request: Request):
        v = View(request)
        return v.page(v.t("أسئلة شائعة", "Questions"), f'<h1>{v.t("أسئلة شائعة", "Common questions")}</h1>' + "".join(f"<details><summary>{v.t(a, b)}</summary><p>{v.t(c, d)}</p></details>" for a, b, c, d in FAQ))

    def contact_page(v, f=None, errs=(), code=200):
        t, f = v.t, f or {}
        if fixed:
            inputs = (field("name", t("الاسم", "Name"), f.get("name", ""), extra='autocomplete="name" maxlength="80"') + field("phone", t("رقم الجوال", "Mobile number"), f.get("phone", ""), "tel", 'autocomplete="tel" dir="ltr"')
                      + f'<div class="field"><label for="message">{t("رسالتك", "Your message")}</label><textarea id="message" name="message" rows="5" maxlength="1000">{e(f.get("message", ""))}</textarea></div>')
        else:
            inputs = (f'<div class="field"><input name="name" placeholder="{t("الاسم", "Name")}" value="{e(f.get("name", ""))}" autocomplete="name" maxlength="80"></div>'
                      f'<div class="field"><input name="phone" type="tel" placeholder="{t("رقم الجوال", "Mobile number")}" value="{e(f.get("phone", ""))}" autocomplete="tel"></div>'
                      f'<div class="field"><textarea name="message" rows="5" maxlength="1000" placeholder="{t("رسالتك", "Your message")}">{e(f.get("message", ""))}</textarea></div>')
        return v.page(t("اتصل بنا", "Contact"), f"""<h1>{t("اتصل بنا", "Contact us")}</h1><p>{t("نرد خلال يوم عمل واحد. للحالات الطارئة اتصل برقم الإسعاف.", "We answer within one working day. In an emergency, call an ambulance.")}</p>
{errors_box(v, errs)}<form method="post" action="/contact" class="form" novalidate>{inputs}<button class="btn">{t("إرسال", "Send")}</button></form>""", code)

    @app.get("/contact")
    def contact(request: Request):
        return contact_page(View(request))

    @app.post("/contact")
    async def contact_send(request: Request):
        v, f = View(request), await fields(request)
        errs = []
        if not f.get("name"):
            errs.append(v.problem("اكتب اسمك.", "Enter your name."))
        if not phone_ok(f.get("phone", "")):
            errs.append(v.problem("اكتب رقم جوال صحيحًا.", "Enter a valid mobile number."))
        if len(f.get("message", "")) < 5:
            errs.append(v.problem("اكتب رسالتك.", "Write your message."))
        if errs:
            return contact_page(v, f, errs, 422)
        lab.db["messages"].append(f)
        v.s["flash"] = v.t("وصلتنا رسالتك، وسنتصل بك قريبًا.", "We have your message and will call you soon.")
        return go("/contact")

    # --- accounts

    def login_page(v, email="", wrong=False, next="", code=200):
        t = v.t
        errs = [t("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "The email address or password is not correct.")] if wrong else []
        return v.page(t("تسجيل الدخول", "Sign in"), f"""<h1>{t("تسجيل الدخول", "Sign in")}</h1>{errors_box(v, errs)}<form method="post" action="/login" class="form"><input type="hidden" name="next" value="{e(next)}">
{field("email", t("البريد الإلكتروني", "Email address"), email, "email", 'required autocomplete="username" dir="ltr"')}{field("password", t("كلمة المرور", "Password"), "", "password", 'required autocomplete="current-password" dir="ltr"')}
<button class="btn">{t("دخول", "Sign in")}</button></form><p>{t("ليس لديك حساب؟", "No account yet?")} <a href="/register">{t("سجّل الآن", "Register")}</a></p>""", code)

    @app.get("/login")
    def login(request: Request, next: str = ""):
        v = View(request)
        return go("/") if v.user else login_page(v, next=next)

    @app.post("/login")
    async def login_send(request: Request):
        v, f = View(request), await fields(request)
        uid = next((k for k, p in lab.db["people"].items() if p["pw"] and p["email"] == f.get("email", "").lower() and p["pw"] == f.get("password")), None)
        if uid is None:
            return login_page(v, f.get("email", ""), True, f.get("next", ""), 401)
        v.s.update(uid=uid, _rotate=True)
        return go(local_path(f.get("next"), "/reception" if lab.db["people"][uid]["role"] == "receptionist" else "/appointments"))

    @app.post("/logout")
    def logout(request: Request):
        s = sess(request)
        lang = s.get("lang")
        s.clear()
        if lang:
            s.update(lang=lang, _rotate=True)
        return go("/")

    def person_errors(v, f):
        errs = []
        if len(f.get("name", "")) < 2:
            errs.append(v.problem("اكتب الاسم الكامل.", "Enter your full name."))
        if not phone_ok(f.get("phone", "")):
            errs.append(v.problem("اكتب رقم جوال صحيحًا.", "Enter a valid mobile number."))
        try:
            born = date.fromisoformat(f.get("born", ""))
            if born.year < 1900 or not re.fullmatch(r"\d{4}-\d\d-\d\d", f["born"]):
                raise ValueError
            if fixed and born > date.today():
                errs.append(v.t("لا يمكن أن يكون تاريخ الميلاد في المستقبل.", "The date of birth cannot be in the future."))
        except ValueError:
            errs.append(v.problem("اكتب تاريخ ميلاد صحيحًا.", "Enter a valid date of birth."))
        return errs

    def register_page(v, f=None, errs=(), code=200):
        t, f = v.t, f or {}
        return v.page(t("حساب جديد", "New account"), f"""<h1>{t("حساب جديد", "Create an account")}</h1>{errors_box(v, errs)}<form method="post" action="/register" class="form" novalidate>
{field("name", t("الاسم الكامل", "Full name"), f.get("name", ""), extra='autocomplete="name" maxlength="80"')}{field("born", t("تاريخ الميلاد", "Date of birth"), f.get("born", ""), "date", 'autocomplete="bday"')}
{field("phone", t("رقم الجوال", "Mobile number"), f.get("phone", ""), "tel", 'autocomplete="tel" dir="ltr"')}{field("email", t("البريد الإلكتروني", "Email address"), f.get("email", ""), "email", 'autocomplete="email" dir="ltr"')}
{field("password", t("كلمة المرور", "Password"), "", "password", 'autocomplete="new-password" dir="ltr"', t("8 أحرف على الأقل.", "At least 8 characters."))}<button class="btn">{t("إنشاء الحساب", "Create account")}</button></form>""", code)

    @app.get("/register")
    def register(request: Request):
        v = View(request)
        return go("/profile") if v.user else register_page(v)

    @app.post("/register")
    async def register_send(request: Request):
        v, f = View(request), await fields(request)
        errs, email = person_errors(v, f), f.get("email", "").lower()
        if not valid_email(email):
            errs.append(v.problem("اكتب بريدًا إلكترونيًا صحيحًا.", "Enter a valid email address."))
        elif any(p["email"] == email for p in lab.db["people"].values()):
            errs.append(v.problem("يوجد حساب بهذا البريد.", "There is already an account with this email address."))
        if len(f.get("password", "")) < 8:
            errs.append(v.problem("كلمة المرور قصيرة، اكتب 8 أحرف على الأقل.", "The password is too short. Use at least 8 characters."))
        if errs:
            return register_page(v, f, errs, 422)
        uid = max(lab.db["people"]) + 1
        lab.db["people"][uid] = dict(ar=f["name"][:80], en=f["name"][:80], email=email, pw=f["password"], role="patient", born=f["born"], phone=f["phone"], emergency="")
        v.s.update(uid=uid, _rotate=True, flash=v.t("أهلًا بك، تم إنشاء حسابك.", "Welcome. Your account is ready."))
        return go("/appointments")

    def profile_page(v, f=None, errs=(), code=200):
        t, p = v.t, v.user
        f = f or dict(name=p[v.lang], born=p["born"], phone=p["phone"], emergency=p["emergency"])
        born = date.fromisoformat(p["born"])
        today = date.today()
        age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        return v.page(t("ملفي", "My profile"), f"""<h1>{t("ملفي الشخصي", "My profile")}</h1><dl class="facts"><div><dt>{t("البريد الإلكتروني", "Email address")}</dt><dd dir="ltr">{e(p["email"])}</dd></div><div><dt>{t("العمر", "Age")}</dt><dd dir="ltr">{age}</dd></div></dl>{errors_box(v, errs)}
<form method="post" action="/profile" class="form" novalidate>{field("name", t("الاسم الكامل", "Full name"), f.get("name", ""), extra='autocomplete="name" maxlength="80"')}{field("born", t("تاريخ الميلاد", "Date of birth"), f.get("born", ""), "date", 'autocomplete="bday"')}
{field("phone", t("رقم الجوال", "Mobile number"), f.get("phone", ""), "tel", 'autocomplete="tel" dir="ltr"')}{field("emergency", t("رقم شخص للطوارئ", "Emergency contact number"), f.get("emergency", ""), "tel", 'dir="ltr"', t("اختياري. نتصل به عند الضرورة فقط.", "Optional. We only call it when we need to."))}
<button class="btn">{t("حفظ", "Save")}</button></form>""", code)

    @app.get("/profile")
    def profile(request: Request):
        v = View(request)
        if not v.user:
            return gate(v)
        return profile_page(v)

    @app.post("/profile")
    async def profile_save(request: Request):
        v, f = View(request), await fields(request)
        if not v.user:
            return gate(v)
        errs = person_errors(v, f)
        if f.get("emergency") and not phone_ok(f["emergency"]):
            errs.append(v.problem("رقم الطوارئ غير صحيح.", "The emergency number is not valid."))
        if errs:
            return profile_page(v, f, errs, 422)
        if f["name"] != v.user[v.lang]:
            v.user.update(ar=f["name"][:80], en=f["name"][:80])
        v.user.update(born=f["born"], phone=f["phone"])
        if fixed:
            v.user["emergency"] = f.get("emergency", "")
        v.s["flash"] = v.t("تم حفظ بياناتك.", "Your details have been saved.")
        return go("/profile")

    # --- booking

    def book_page(v, slug, day, time, f=None, errs=(), code=200):
        t, d, f = v.t, DOCTORS[slug], f or {"phone": v.user["phone"]}
        return v.page(t("تأكيد الموعد", "Confirm your appointment"), f"""<h1>{t("تأكيد الموعد", "Confirm your appointment")}</h1><div class="ticket"><strong>{v.name(d)}</strong><span>{t(*SPECS[d["spec"]])}</span><span>{v.day(day)}{t("،", ",")} {v.time(time)}</span><span>{t("رسوم الكشف", "Consultation fee")}: {d["fee"]} {t("ريال، تُدفع في العيادة", "SAR, paid at the clinic")}</span></div>
{errors_box(v, errs)}<form method="post" action="/book/{slug}?slot={day}T{time}" class="form" novalidate><div class="field"><label for="reason">{t("سبب الزيارة", "Reason for your visit")}</label><textarea id="reason" name="reason" rows="4" maxlength="400">{e(f.get("reason", ""))}</textarea></div>
{field("phone", t("رقم الجوال للتواصل", "Mobile number for this visit"), f.get("phone", ""), "tel", 'autocomplete="tel" dir="ltr"')}<button class="btn">{t("تأكيد الحجز", "Confirm booking")}</button> <a href="/doctors/{slug}">{t("وقت آخر", "Choose another time")}</a></form>""", code)

    @app.get("/book/{slug}")
    def book(slug: str, request: Request, slot: str = ""):
        v = View(request)
        if slug not in DOCTORS:
            return v.missing()
        stop = gate(v)
        if stop:
            return stop
        day, time = split_slot(slug, slot)
        if not day or busy(slug, day, time):
            v.s["flash"] = v.t("هذا الوقت غير متاح، اختر وقتًا آخر.", "That time is not available. Please choose another.")
            return go(f"/doctors/{slug}")
        return book_page(v, slug, day, time)

    @app.post("/book/{slug}")
    async def book_send(slug: str, request: Request, slot: str = ""):
        v, f = View(request), await fields(request)
        if slug not in DOCTORS:
            return v.missing()
        stop = gate(v)
        if stop:
            return stop
        day, time = split_slot(slug, slot)
        if not day or busy(slug, day, time):
            v.s["flash"] = v.t("هذا الوقت غير متاح، اختر وقتًا آخر.", "That time is not available. Please choose another.")
            return go(f"/doctors/{slug}")
        errs = []
        if len(f.get("reason", "")) < 3:
            errs.append(v.problem("اكتب سبب الزيارة.", "Tell us the reason for your visit."))
        if not phone_ok(f.get("phone", "")):
            errs.append(v.problem("اكتب رقم جوال صحيحًا.", "Enter a valid mobile number."))
        if clash(v.uid, day, time):
            errs.append(v.problem("لديك موعد آخر في هذا الوقت.", "You already have an appointment at this time."))
        if errs:
            return book_page(v, slug, day, time, f, errs, 422)
        vid = max(lab.db["visits"]) + 1
        lab.db["visits"][vid] = dict(id=vid, who=v.uid, doctor=slug, day=day, time=time, reason=f["reason"][:400], status="confirmed", phone=f["phone"])
        v.s["flash"] = v.t("تم تأكيد موعدك.", "Your appointment is confirmed.")
        return go(f"/appointments/{vid}")

    def coming(x):
        return x["status"] in ("confirmed", "arrived") and x["day"] >= date.today().isoformat()

    @app.get("/appointments")
    def appointments(request: Request):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        t = v.t
        mine = sorted((x for x in lab.db["visits"].values() if x["who"] == v.uid), key=lambda x: (x["day"], x["time"]))

        def listed(rows, empty):
            return ("<ul class=\"visits\">" + "".join(f'<li><a href="/appointments/{x["id"]}"><strong>{v.visit_day(x["day"])}</strong><span>{v.time(x["time"])}</span><span>{v.name(DOCTORS[x["doctor"]])}</span>{v.status(x["status"])}</a></li>' for x in rows) + "</ul>") if rows else f'<p class="empty">{empty}</p>'
        return v.page(t("مواعيدي", "My appointments"), f"""<h1>{t("مواعيدي", "My appointments")}</h1><p><a class="btn" href="/doctors">{t("احجز موعدًا", "Book an appointment")}</a></p>
<h2>{t("القادمة", "Upcoming")}</h2>{listed([x for x in mine if coming(x)], t("لا توجد مواعيد قادمة.", "You have no upcoming appointments."))}
<h2>{t("السابقة والملغاة", "Past and cancelled")}</h2>{listed([x for x in reversed(mine) if not coming(x)], t("لا توجد مواعيد سابقة.", "You have no past appointments."))}""")

    def own(v, vid):
        x = lab.db["visits"].get(int(vid)) if vid.isdecimal() and len(vid) < 9 else None
        return x if x and x["who"] == v.uid else None

    @app.get("/appointments/{vid}")
    def appointment(vid: str, request: Request):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        x = own(v, vid)
        if not x:
            return v.missing()
        t, d, live = v.t, DOCTORS[x["doctor"]], x["status"] == "confirmed" and coming(x)
        actions = f'<a class="btn" href="/appointments/{vid}/change">{t("تغيير الموعد", "Change time")}</a>' if live else ""
        if live or not fixed and x["status"] != "cancelled":
            actions += f'<details class="cancel"><summary>{t("إلغاء الموعد", "Cancel appointment")}</summary><form method="post" action="/appointments/{vid}/cancel"><p>{t("هل تريد إلغاء هذا الموعد؟", "Do you want to cancel this appointment?")}</p><button class="btn danger">{t("نعم، ألغِ الموعد", "Yes, cancel it")}</button></form></details>'
        return v.page(t("الموعد", "Appointment"), f"""<p><a href="/appointments">{t("مواعيدي", "My appointments")}</a></p><h1>{t("موعد رقم", "Appointment")} {vid}</h1><p>{v.status(x["status"])}</p>
<dl class="facts"><div><dt>{t("الطبيب", "Doctor")}</dt><dd>{v.name(d)}</dd></div><div><dt>{t("التاريخ", "Date")}</dt><dd>{v.visit_day(x["day"])}</dd></div><div><dt>{t("الوقت", "Time")}</dt><dd>{v.time(x["time"])}</dd></div><div><dt>{t("الغرفة", "Room")}</dt><dd>{d["room"]}</dd></div>
<div><dt>{t("سبب الزيارة", "Reason")}</dt><dd dir="auto">{e(x["reason"])}</dd></div><div><dt>{t("رقم الجوال", "Mobile number")}</dt><dd dir="ltr">{e(x["phone"])}</dd></div></dl><div class="row">{actions}</div>""")

    @app.post("/appointments/{vid}/cancel")
    def cancel(vid: str, request: Request):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        x = own(v, vid)
        if not x:
            return v.missing()
        if fixed and not (x["status"] == "confirmed" and coming(x)):
            v.s["flash"] = v.t("لا يمكن إلغاء هذا الموعد.", "This appointment can no longer be cancelled.")
        else:
            x["status"] = "cancelled"
            v.s["flash"] = v.t("تم إلغاء الموعد.", "The appointment has been cancelled.")
        return go(f"/appointments/{vid}")

    @app.get("/appointments/{vid}/change")
    def change(vid: str, request: Request, date: str = "", slot: str = ""):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        x = own(v, vid)
        if not x or x["status"] != "confirmed" or not coming(x):
            return v.missing()
        t, slug = v.t, x["doctor"]
        day, time = split_slot(slug, slot)
        head = f'<p><a href="/appointments/{vid}">{t("العودة إلى الموعد", "Back to the appointment")}</a></p><h1>{t("تغيير الموعد", "Change the time")}</h1><p>{v.name(DOCTORS[slug])}. {t("الموعد الحالي", "Current time")}: {v.visit_day(x["day"])}{t("،", ",")} {v.time(x["time"])}</p>'
        if day and not busy(slug, day, time):
            return v.page(t("تغيير الموعد", "Change the time"), head + f'<div class="ticket"><strong>{t("الوقت الجديد", "New time")}</strong><span>{v.day(day)}{t("،", ",")} {v.time(time)}</span></div><form method="post" action="/appointments/{vid}/change"><input type="hidden" name="slot" value="{day}T{time}"><button class="btn">{t("نقل الموعد", "Move my appointment")}</button> <a href="/appointments/{vid}/change">{t("وقت آخر", "Choose another time")}</a></form>')
        return v.page(t("تغيير الموعد", "Change the time"), head + f'<h2>{t("اختر وقتًا جديدًا", "Choose a new time")}</h2>' + picker(v, slug, date, f"/appointments/{vid}/change?", f"/appointments/{vid}/change?"))

    @app.post("/appointments/{vid}/change")
    async def change_send(vid: str, request: Request):
        v, f = View(request), await fields(request)
        stop = gate(v)
        if stop:
            return stop
        x = own(v, vid)
        if not x or x["status"] != "confirmed" or not coming(x):
            return v.missing()
        day, time = split_slot(x["doctor"], f.get("slot"))
        if not day or busy(x["doctor"], day, time) or clash(v.uid, day, time, x["id"]):
            v.s["flash"] = v.t("هذا الوقت غير متاح، اختر وقتًا آخر.", "That time is not available. Please choose another.")
            return go(f"/appointments/{vid}/change")
        if fixed:
            x.update(day=day, time=time)
        else:
            nid = max(lab.db["visits"]) + 1
            lab.db["visits"][nid] = {**x, "id": nid, "day": day, "time": time}
            vid = nid
        v.s["flash"] = v.t("تم نقل موعدك.", "Your appointment has been moved.")
        return go(f"/appointments/{vid}")

    # --- results

    @app.get("/results")
    def results(request: Request):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        t = v.t
        rows = "".join(f'<li><a href="/results/{k}"><strong>{t(*r["name"])}</strong><span>{v.day(r["day"])}</span><span>{v.name(DOCTORS[r["doctor"]])}</span></a></li>' for k, r in lab.db["results"].items() if r["who"] == v.uid)
        return v.page(t("نتائجي", "My results"), f'<h1>{t("نتائج التحاليل", "Test results")}</h1>' + (f'<ul class="visits">{rows}</ul>' if rows else f'<p class="empty">{t("لا توجد نتائج بعد.", "There are no results yet.")}</p>'))

    @app.get("/results/{rid}")
    def result(rid: str, request: Request):
        v = View(request)
        stop = gate(v)
        if stop:
            return stop
        r = lab.db["results"].get(int(rid)) if rid.isdecimal() and len(rid) < 9 else None
        if not r or fixed and r["who"] != v.uid:
            return v.missing()
        t, p = v.t, lab.db["people"][r["who"]]
        rows = "".join(f'<tr><th scope="row" lang="en" dir="ltr">{a}</th><td dir="ltr">{b}</td><td dir="ltr">{c}</td><td dir="ltr">{e(d)}</td></tr>' for a, b, c, d in r["rows"])
        return v.page(t(*r["name"]), f"""<p><a href="/results">{t("كل النتائج", "All results")}</a></p><h1>{t(*r["name"])}</h1><dl class="facts"><div><dt>{t("المريض", "Patient")}</dt><dd>{v.name(p)}</dd></div><div><dt>{t("تاريخ الميلاد", "Date of birth")}</dt><dd>{v.day(p["born"])}</dd></div><div><dt>{t("تاريخ العينة", "Sample taken")}</dt><dd>{v.day(r["day"])}</dd></div><div><dt>{t("طلبه", "Requested by")}</dt><dd>{v.name(DOCTORS[r["doctor"]])}</dd></div></dl>
<div class="scroll"><table><thead><tr><th scope="col">{t("التحليل", "Test")}</th><th scope="col">{t("النتيجة", "Result")}</th><th scope="col">{t("الوحدة", "Unit")}</th><th scope="col">{t("المعدل الطبيعي", "Normal range")}</th></tr></thead><tbody>{rows}</tbody></table></div><p class="hint">{t("ناقش النتائج مع طبيبك.", "Please discuss your results with your doctor.")}</p>""")

    # --- reception

    @app.get("/reception")
    def reception(request: Request, date: str = "", doctor: str = ""):
        v = View(request)
        stop = gate(v, "receptionist")
        if stop:
            return stop
        t = v.t
        day = date if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d)|20\d\d-(0[13-9]|1[0-2])-30|20\d\d-(0[13578]|1[02])-31", date) else workday(0)
        if day.endswith("02-29") and int(day[:4]) % 4:
            day = workday(0)
        rows = sorted((x for x in lab.db["visits"].values() if x["day"] == day and x["status"] != "cancelled" and (not doctor or x["doctor"] == doctor)), key=lambda x: (x["time"], x["doctor"]))
        options = f'<option value="">{t("كل الأطباء", "All doctors")}</option>' + "".join(f'<option value="{k}"{" selected" if k == doctor else ""}>{v.name(d)}</option>' for k, d in DOCTORS.items())

        def line(x):
            p = lab.db["people"][x["who"]]
            act = f'<form method="post" action="/reception/arrived/{x["id"]}"><button class="btn small">{t("تسجيل الحضور", "Mark arrived")}<span class="sr"> {v.name(p)}</span></button></form>' if x["status"] == "confirmed" and day == workday(0) else ""
            return f'<tr><td>{v.time(x["time"])}</td><th scope="row"><a href="/reception/patients/{x["who"]}">{v.name(p)}</a></th><td>{v.name(DOCTORS[x["doctor"]])}</td><td dir="auto">{e(x["reason"])}</td><td>{v.status(x["status"])}</td><td>{act}</td></tr>'
        table = f'<div class="scroll"><table><thead><tr><th scope="col">{t("الوقت", "Time")}</th><th scope="col">{t("المريض", "Patient")}</th><th scope="col">{t("الطبيب", "Doctor")}</th><th scope="col">{t("السبب", "Reason")}</th><th scope="col">{t("الحالة", "Status")}</th><th scope="col">{t("إجراء", "Action")}</th></tr></thead><tbody>{"".join(map(line, rows))}</tbody></table></div>'
        return v.page(t("جدول اليوم", "Day schedule"), f"""<h1>{t("جدول المواعيد", "Schedule")}</h1><form class="bar" method="get" action="/reception">{field("date", t("التاريخ", "Date"), day, "date")}<div class="field"><label for="doctor">{t("الطبيب", "Doctor")}</label><select id="doctor" name="doctor">{options}</select></div><button class="btn">{t("عرض", "Show")}</button></form>
<h2>{v.day(day)}</h2>{table if rows else f'<p class="empty">{t("لا توجد مواعيد في هذا اليوم.", "There are no appointments on this day.")}</p>'}""", wide=True)

    @app.post("/reception/arrived/{vid}")
    def arrived(vid: str, request: Request):
        v = View(request)
        stop = gate(v, "receptionist")
        if stop:
            return stop
        x = lab.db["visits"].get(int(vid)) if vid.isdecimal() and len(vid) < 9 else None
        if not x or x["status"] != "confirmed" or x["day"] != workday(0):
            return v.missing()
        x["status"] = "arrived"
        v.s["flash"] = v.t("تم تسجيل حضور المريض.", "The patient is marked as arrived.")
        return go("/reception")

    @app.get("/reception/patients")
    def patients(request: Request, q: str = ""):
        v = View(request)
        stop = gate(v, "receptionist")
        if stop:
            return stop
        t = v.t
        wanted = q.strip().lower()
        pattern = re.compile(re.escape(wanted) if fixed else wanted)
        squeezed = wanted.replace(" ", "")
        rows = [(k, p) for k, p in lab.db["people"].items() if p["role"] == "patient" and (pattern.search(f'{p["ar"]} {p["en"]} {p["email"]}'.lower()) or squeezed and squeezed in p["phone"].replace(" ", ""))]
        body = "".join(f'<tr><th scope="row"><a href="/reception/patients/{k}">{v.name(p)}</a></th><td>{v.day(p["born"])}</td><td dir="ltr">{e(p["phone"])}</td><td dir="ltr">{e(p["email"])}</td></tr>' for k, p in rows)
        table = f'<div class="scroll"><table><thead><tr><th scope="col">{t("الاسم", "Name")}</th><th scope="col">{t("تاريخ الميلاد", "Date of birth")}</th><th scope="col">{t("الجوال", "Mobile")}</th><th scope="col">{t("البريد", "Email")}</th></tr></thead><tbody>{body}</tbody></table></div>'
        return v.page(t("المرضى", "Patients"), f"""<h1>{t("المرضى", "Patients")}</h1><form class="bar" method="get" action="/reception/patients">{field("q", t("الاسم أو رقم الجوال أو البريد", "Name, mobile number or email"), q, "search")}<button class="btn">{t("بحث", "Search")}</button></form>{table if rows else f'<p class="empty">{t("لا يوجد مريض مطابق.", "No patient matches.")}</p>'}""", wide=True)

    @app.get("/reception/patients/{pid}")
    def patient(pid: str, request: Request):
        v = View(request)
        stop = gate(v, "receptionist")
        if stop:
            return stop
        p = lab.db["people"].get(int(pid)) if pid.isdecimal() and len(pid) < 9 else None
        if not p or p["role"] != "patient":
            return v.missing()
        t = v.t
        rows = "".join(f'<tr><td>{v.day(x["day"])}</td><td>{v.time(x["time"])}</td><td>{v.name(DOCTORS[x["doctor"]])}</td><td>{v.status(x["status"])}</td></tr>' for x in sorted(lab.db["visits"].values(), key=lambda x: x["day"], reverse=True) if x["who"] == int(pid))
        return v.page(p[v.lang], f"""<p><a href="/reception/patients">{t("كل المرضى", "All patients")}</a></p><h1>{v.name(p)}</h1><dl class="facts"><div><dt>{t("تاريخ الميلاد", "Date of birth")}</dt><dd>{v.day(p["born"])}</dd></div><div><dt>{t("الجوال", "Mobile")}</dt><dd dir="ltr">{e(p["phone"])}</dd></div><div><dt>{t("رقم الطوارئ", "Emergency contact")}</dt><dd dir="ltr">{e(p["emergency"]) or "–"}</dd></div></dl>
<h2>{t("الزيارات", "Visits")}</h2><div class="scroll"><table><thead><tr><th scope="col">{t("التاريخ", "Date")}</th><th scope="col">{t("الوقت", "Time")}</th><th scope="col">{t("الطبيب", "Doctor")}</th><th scope="col">{t("الحالة", "Status")}</th></tr></thead><tbody>{rows}</tbody></table></div>""", wide=True)

    return app
