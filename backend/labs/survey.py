"""Pollenfold: authors make questionnaires, everybody can answer them, and the results are counted."""

import copy
import csv
import io
import re
from datetime import date, datetime, timedelta
from random import Random
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import Lab, e, fields, go, local_path, sess

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#16161a"/><path d="M7 9h12M7 16h18M7 23h8" stroke="#7ff0c3" stroke-width="4"/></svg>'
KINDS = {"one": "One answer", "many": "Several answers", "scale": "Scale from 1 to 5", "number": "Number", "text": "Free text"}
LEAST, PER_PAGE, LONG, OPTIONS = 5, 10, 500, 10
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
WORDS = {"en": {"need": "Please answer this question.", "upto": "Choose up to {}.", "over": "Choose at most {} answers.", "none": "No opinion", "send": "Send my answers", "star": "Questions with * need an answer.", "more": "A question whose number is missing appears after a certain answer.", "number": "Enter a whole number from {} to {}.", "long": "At most 500 characters.", "only": "Only if you have answered '{1}' to question {0}", "fix": "Please look at the marked questions.",
                "thanks": "Thank you!", "stored": "Your answers are stored.", "see": "See the results so far", "closed": "This questionnaire is closed", "closedtext": "It does not take answers any more. Thank you for your interest.", "other": "بالعربية", "optional": "optional"},
         "ar": {"need": "نرجو الإجابة عن هذا السؤال.", "upto": "اختر حتى {} إجابات.", "over": "اختر {} إجابات على الأكثر.", "none": "لا رأي لي", "send": "أرسل إجاباتي", "star": "الأسئلة التي عليها * تحتاج إلى إجابة.", "more": "السؤال الذي لا ترى رقمه يظهر بعد إجابة معينة.", "number": "اكتب عددًا صحيحًا من {} إلى {}.", "long": "500 حرف على الأكثر.", "only": "فقط إذا أجبت «{1}» عن السؤال {0}", "fix": "نرجو مراجعة الأسئلة المحددة.",
                "thanks": "شكرًا لك!", "stored": "حُفظت إجاباتك.", "see": "النتائج حتى الآن (بالإنجليزية)", "closed": "هذا الاستبيان مغلق", "closedtext": "لم يعد يستقبل إجابات. شكرًا لاهتمامك.", "other": "English", "optional": "اختياري"}}


def seed():
    now = datetime.now().replace(microsecond=0)
    dice = Random(7)

    def q(id, kind, text, options=(), need=True, **more):
        return {"id": id, "kind": kind, "text": text, "options": list(options), "need": need, **more}

    def fill(questions, n, days, old=0):
        rows, told = [], 0
        for _ in range(n):
            v = {}
            for x in questions:
                if x.get("if") and v.get(x["if"][0]) != x["if"][1] or not x["need"] and dice.random() < .45:
                    continue
                if x["kind"] == "one":
                    v[x["id"]] = dice.choices(range(len(x["options"])), [5, 4, 3, 2, 1][:len(x["options"])])[0]
                elif x["kind"] == "many":
                    v[x["id"]] = sorted(dice.sample(range(len(x["options"])), dice.randint(1, min(3, x.get("max") or 3))))
                elif x["kind"] == "scale":
                    v[x["id"]] = dice.choice((0, 1, 2, 3, 3, 4, 4, 5, 5))
                elif x["kind"] == "number":
                    v[x["id"]] = dice.randint(x["min"], x["max"])
                else:
                    v[x["id"]] = x["sample"][told % len(x["sample"])]
                    told += 1
            rows.append({"at": now - timedelta(days=old, minutes=dice.randint(20, days * 1400)), "values": v})
        return [{"no": i, **r} for i, r in enumerate(sorted(rows, key=lambda r: r["at"]), 1)]

    lunch = [q(1, "many", "What do you usually take?", ("Soup", "Salad", "Warm dish", "Sandwich", "Dessert"), max=3), q(2, "one", "Do you sometimes bring your own lunch?", ("Yes", "No")), q(3, "text", "What do you bring?", sample=("Bread and cheese", "What is left from dinner", "Fruit", "Rice, in a box", "A salad", "Two apples and nuts", "Noodles", "Soup in a flask", "A boiled egg and bread", "Yoghurt", "Pancakes from Sunday"), **{"if": (2, 0)}),
             q(4, "scale", "How quick is the queue at noon?", low="very slow", high="very quick"), q(5, "number", "On how many days a week do you eat here?", need=False, min=0, max=5), q(6, "text", "Is there something else?", need=False, sample=("More vegetables, please.", "The tables near the window are lovely.", "It is loud, but fine.", "Could the soup be hotter?", "Thank you for the cake on Friday.", "The prices are fair.", "I miss the lentil stew.", "Please open ten minutes earlier.", "The trays are often wet.", "Smaller portions would be good.", "A list of what is in the food, please.", "Everything is fine.", "More chairs, please.", "The new bread is very good.", "I like the friendly people there.", "Please write the menu in larger letters.", "Fruit for dessert would be nice.", "The plants look sad.", "Fewer straws, please.", "Can we have tea as well?", "The door is heavy.", "Good coffee!", "The soup of the day is often sold out."))]
    room = [q(1, "one", "When would you come most often?", ("In the morning", "At noon", "In the evening")), q(2, "many", "What do you need there?", ("A quiet table", "A socket", "A printer", "Newspapers")), q(3, "scale", "How do you like the present hours?", low="not at all", high="very much")]
    park = [q(1, "scale", "How do you like the playground?", low="poor", high="excellent", ar="ما رأيك في ملعب الأطفال؟", low_ar="ضعيف", high_ar="ممتاز"), q(2, "one", "How often do you visit the park?", ("Every day", "Every week", "Less often"), ar="كم مرة تزور الحديقة؟", options_ar=("كل يوم", "كل أسبوع", "أقل من ذلك")), q(3, "text", "What is missing in the park?", need=False, ar="ماذا ينقص الحديقة؟", sample=("A tap with drinking water.", "مقاعد في الظل", "More shade", "A path for prams", "A map at the gate", "ملعب كرة صغير", "Lamps on the way to the bus", "A table for chess", "Swings for small children", "مكان للدراجات", "More bins", "A place to fly kites", "Roses", "Nothing, it is lovely.", "A roof against the rain", "نافورة ماء", "A toilet", "Quiet corners", "A bridge for children", "Benches with a back"))]
    day = [q(1, "one", "Where shall we go?", ("To the lake", "To the forest", "To a museum")), q(2, "one", "Which month suits you best?", ("May", "June", "September")), q(3, "many", "What would you like to eat?", ("Picnic", "Grilled vegetables", "Cake"), max=2), q(4, "text", "Who can drive?", need=False)]
    letter = [q(1, "one", "Did you read the winter newsletter?", ("All of it", "Some of it", "No")), q(2, "scale", "How useful was it?", low="not useful", high="very useful"), q(3, "many", "What shall we write more about?", ("Dates", "People", "Recipes", "Puzzles"))]
    bikes = [q(1, "one", "Where do you leave your bicycle?", ("At the fence", "In the yard", "I have none")), q(2, "scale", "How safe is it there?", low="not safe", high="very safe")]
    coffee = [q(1, "one", "How do you drink coffee?", ("Black", "With milk", "Not at all")), q(2, "number", "How many cups a day?", min=0, max=12)]
    rows = (("lunch", "Lunch in the canteen", "delphine", "open", 21, lunch, 38, 18, 0, None, 9, True), ("reading-room", "Opening hours of the reading room", "delphine", "open", 16, room, 24, 14, 0, 25, 20, False), ("park", "Our park", "delphine", "open", 12, park, 29, 11, 0, None, 30, True),
            ("team-day", "Team day", "delphine", "draft", 2, day, 0, 1, 0, None, None, False), ("winter-newsletter", "Winter newsletter", "delphine", "closed", 84, letter, 61, 20, 60, None, None, True), ("bicycles", "Bicycle parking", "rurik", "open", 9, bikes, 17, 8, 0, 200, None, False), ("coffee", "A new coffee machine", "rurik", "open", 3, coffee, 3, 2, 0, None, None, True))
    forms = {}
    for n, (slug, title, owner, state, made, questions, count, days, old, limit, until, public) in enumerate(rows):
        answers = fill(questions, count, days, old)
        forms[101 + n] = {"id": 101 + n, "slug": slug, "title": title, "intro": {"park": "Three short questions about the park at the river."}.get(slug, ""), "owner": owner, "state": state, "made": now.date() - timedelta(made), "questions": questions, "answers": answers, "limit": limit, "until": now.date() + timedelta(until) if until else None, "public": public, "langs": ("en", "ar") if slug == "park" else ("en",)}
    forms[103]["title_ar"], forms[103]["intro_ar"] = "حديقتنا", "ثلاثة أسئلة قصيرة عن الحديقة عند النهر."
    users = {"delphine": {"name": "Delphine Marchbank", "role": "author", "password": "Clipboard-2026!"}, "rurik": {"name": "Rurik Salvesen", "role": "author", "password": "Ballpoint-2026!"}, "wanda": {"name": "Wanda Teasdale", "role": "reader", "password": "Magnifier-2026!"}}
    return {"forms": forms, "users": users, "next": 201}


def day(on):
    return f"{on.day} {on:%b} {on.year}"


def percent(n, of):
    return (200 * n + of) // (2 * of) if of else 0


def create_app(fixed: bool = False):
    lab = Lab("survey", fixed, "pollenfold", seed, ICON)
    app = lab.app
    css, js = lab.asset("survey.css", "survey.css"), lab.asset("survey.js", "survey.js")

    def key_of(request):
        return sess(request).get("user")

    def me(request):
        return lab.db["users"].get(key_of(request))

    def page(request, title, body, status=200, lang="en"):
        user, here = me(request), request.url.path
        links = [("/", "Open questionnaires")] + ([("/mine", "All questionnaires" if user["role"] == "reader" else "My questionnaires")] if user else []) + [("/help", "How it works")]
        nav = "".join(f'<a href="{u}"{" aria-current=page" if u == here else ""}>{t}</a>' for u, t in links)
        who = f'<span>{e(user["name"])}</span><form method="post" action="/signout"><button class="bare">Sign out</button></form>' if user else '<a href="/signin">Sign in</a>'
        told = sess(request).pop("told", None)
        way, side = (' dir="rtl"', ' lang="en" dir="ltr"') if lang == "ar" else ("", "")
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{lang}"{way}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | Pollenfold</title><meta name="description" content="Pollenfold: make a questionnaire, collect answers and look at the results.">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header{side}><a class="brand" href="/">pollenfold</a><nav aria-label="Main">{nav}</nav><div class="who">{who}</div></header>
<main id="main">{f'<p class="told" role="status">{e(told)}</p>' if told else ""}{body}</main><footer{side}><p>Pollenfold. Questions are free, answers are precious.</p></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    lab.not_found = lambda request: page(request, "Page not found", '<h1>Page not found</h1><p>There is nothing at this address.</p><p><a href="/">To the open questionnaires</a></p>', 404)
    lab.crash_page = lambda request, error: page(request, "Something went wrong", "<h1>Something went wrong</h1><p>Please try again in a moment.</p>", 500)

    def need(request, change=False):
        user = me(request)
        if not user:
            return go("/signin?next=" + quote(request.url.path if request.method == "GET" else "/mine"))
        if change and user["role"] != "author":
            return page(request, "No access", "<h1>No access</h1><p>Your account can read results, but not change questionnaires.</p>", 403)

    def tell(request, text):
        sess(request)["told"] = text

    def form_of(request, id):
        """A questionnaire that this account may see."""
        f = lab.db["forms"].get(int(id)) if re.fullmatch(r"[0-9]{1,6}", id) else None
        return f if f and (f["owner"] == key_of(request) or me(request)["role"] == "reader" and f["state"] != "draft") else None

    def full(f):
        return bool(f["limit"]) and len(f["answers"]) >= f["limit"]

    def status(f):
        if f["state"] != "open":
            return f["state"]
        return "closed" if f["until"] and f["until"] < date.today() or fixed and full(f) else "open"

    def why_closed(f):
        return f"The limit of {f['limit']} answers is reached" if fixed and full(f) else f"The last day was {day(f['until'])}" if f["until"] and f["until"] < date.today() else "Closed by the author"

    def count(f):
        n = len(f["answers"])
        return f"{n} of {f['limit']} answers" if f["limit"] else f"{n} answer{'' if n == 1 else 's'}"

    def field(name, text, value="", err="", tip="", kind="text", more=""):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        more += (' aria-invalid="true"' if err else "") + (f' aria-describedby="{ids}"' if ids else "")
        box = f'<textarea id="{name}" name="{name}" rows="3" {more}>{e(value)}</textarea>' if kind == "area" else f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {more}>'
        return f'<div class="f"><label for="{name}">{text}</label>' + (f'<p class="tip" id="{name}-tip">{tip}</p>' if tip else "") + box + (f'<p class="err" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def select(name, text, options, value=""):
        return f'<div class="f"><label for="{name}">{text}</label><select id="{name}" name="{name}">' + "".join(f'<option value="{e(k)}"{" selected" if str(k) == str(value) else ""}>{e(t)}</option>' for k, t in options) + "</select></div>"

    def say(x, key, lang):
        return x.get(f"{key}_ar") or x[key] if lang == "ar" else x[key]

    def wording(x, lang):
        return x.get("ar") or x["text"] if lang == "ar" else x["text"]

    # for everybody

    @app.get("/")
    def start(request: Request):
        rows = [f for f in lab.db["forms"].values() if status(f) == "open"]
        cards = "".join(f'<li><h2><a href="/q/{f["slug"]}">{e(f["title"])}</a></h2><p>{len(f["questions"])} question{"" if len(f["questions"]) == 1 else "s"}{", in English and Arabic" if len(f["langs"]) > 1 else ""}. {"Open until " + day(f["until"]) if f["until"] else "Open without a last day"}.</p></li>' for f in rows)
        return page(request, "Open questionnaires", f'<h1>Somebody would like to know.</h1><p class="lead">Answer one of the open questionnaires. You do not need an account, and we do not ask for your name.</p><ul class="cards">{cards}</ul>')

    @app.get("/help")
    def help(request: Request):
        return page(request, "How it works", f'''<h1>How it works</h1>
<h2>Making a questionnaire</h2><ul><li>A new questionnaire is a draft. Only you can see it. Open it when it is ready.</li><li>The questions can be changed as long as there are no answers. After the first answer they are locked, so that all people have answered the same questions.</li><li>A copy is a new draft with the same questions and without answers. What you change in the copy does not change the original.</li><li>Questionnaires in two languages are set up by our support. Their questions cannot be changed here.</li></ul>
<h2>Collecting answers</h2><ul><li>A questionnaire closes by itself after its last day, or when it has as many answers as you have chosen as the limit.</li><li>A follow-up question is shown only to people who gave a certain answer before. If they change that answer, what they wrote in the follow-up question is not stored.</li><li>We do not store names or addresses of the people who answer. The same person can answer more than once, for example on a shared computer.</li></ul>
<h2>Looking at results</h2><ul><li>We show no results as long as there are fewer than {LEAST} answers, because people could be recognised. This is also true for a part of the answers that you choose with the filter.</li><li>A share is the share of the people who answered the question. Where several answers can be chosen, the shares add up to more than 100%. Shares are rounded to whole numbers, so they can also add up to 99% or 101%.</li><li>'No opinion' is counted, but it is not part of the average of a scale.</li><li>The participants can see the results only if you allow it in the settings.</li></ul>
<h2>Accounts</h2><ul><li>Authors see their own questionnaires. Readers see the results of all questionnaires that were opened and cannot change anything.</li></ul>''')

    def signin_page(request, to, v=None, err=""):
        v = v or {}
        return page(request, "Sign in", f'<h1>Sign in</h1><p>For authors and readers. To answer a questionnaire you do not need an account.</p>{f"<p class=err role=alert>{e(err)}</p>" if err else ""}<form method="post" action="/signin" class="box"><input type="hidden" name="next" value="{e(to)}">' + field("email", "Email address", v.get("email", ""), kind="email", more='autocomplete="username" required') + field("password", "Password", kind="password", more='autocomplete="current-password" required') + "<button>Sign in</button></form>")

    @app.get("/signin")
    def signin(request: Request):
        return go("/mine") if me(request) else signin_page(request, local_path(request.query_params.get("next"), "/mine"))

    @app.post("/signin")
    async def do_signin(request: Request):
        v = await fields(request)
        to = local_path(v.get("next"), "/mine")
        key, _, host = v.get("email", "").lower().partition("@")
        user = lab.db["users"].get(key)
        if not user or host != "pollenfold.example" or user["password"] != v.get("password"):
            return signin_page(request, to, v, "The email address or the password is not correct.")
        sess(request).update(user=key, _rotate=True)
        return go(to)

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    # answering

    def show_questions(f, lang, v=None, errs=None):
        v, errs, w, out = v or {}, errs or {}, WORDS[lang], []
        place = {x["id"]: n for n, x in enumerate(f["questions"], 1)}
        for n, x in enumerate(f["questions"], 1):
            name, err, given = f"q{x['id']}", errs.get(x["id"], ""), v.get(x["id"], [])
            title = f'<span class="no">{n}</span> {e(wording(x, lang))}' + (" *" if x["need"] else f" <i>({w['optional']})</i>")
            tips, cond = [], ""
            if x.get("if"):
                parent = next(p for p in f["questions"] if p["id"] == x["if"][0])
                options = say(parent, "options", lang)
                tips.append(w["only"].format(place[parent["id"]], options[x["if"][1]] if x["if"][1] < len(options) else "?"))
                cond = f' data-if="q{parent["id"]}" data-is="{x["if"][1]}"'
            if x["kind"] == "many" and x.get("max"):
                tips.append(w["upto"].format(x["max"]))
            if x["kind"] == "number":
                tips.append(w["number"].format(x["min"], x["max"]))
            tip = f'<p class="tip" id="{name}-tip">{e(" ".join(t.rstrip(".") + "." for t in tips))}</p>' if tips else ""
            bad = f'<p class="err" id="{name}-err">{e(err)}</p>' if err else ""
            ids = " ".join(i for i in (f"{name}-tip" if tips else "", f"{name}-err" if err else "") if i)
            about = (f' aria-describedby="{ids}"' if ids else "") + (' aria-invalid="true"' if err else "")
            if x["kind"] in ("one", "many", "scale"):
                if x["kind"] == "scale":
                    low, high = say(x, "low", lang), say(x, "high", lang)
                    if lang == "ar" and not fixed:
                        low, high = high, low
                    options = [(str(k), str(k) + {1: f" – {low}", 5: f" – {high}"}.get(k, "")) for k in range(1, 6)] + [("0", w["none"])]
                else:
                    options = [(str(k), t) for k, t in enumerate(say(x, "options", lang))]
                kind = "checkbox" if x["kind"] == "many" else "radio"
                picks = "".join(f'<label class="pick"><input type="{kind}" name="{name}" value="{k}"{" checked" if k in given else ""}> {e(t)}</label>' for k, t in options)
                picks = f'<div class="picks{" row" if x["kind"] == "scale" else ""}">{picks}</div>'
                about = about.replace(' aria-invalid="true"', "")
                out.append(f'<fieldset class="q"{cond}{about}><legend>{title}</legend>{tip}{picks}{bad}</fieldset>' if fixed else f'<div class="q"{cond}><p class="legend">{title}</p>{tip}{picks}{bad}</div>')
            else:
                value = e(given[0]) if given else ""
                box = f'<textarea id="{name}" name="{name}" rows="3" maxlength="{LONG}" dir="auto"{about}>{value}</textarea>' if x["kind"] == "text" else f'<input id="{name}" name="{name}" inputmode="numeric" maxlength="6" value="{value}"{about}>'
                out.append(f'<div class="q"{cond}><label class="legend" for="{name}">{title}</label>{tip}{box}{bad}</div>')
        return "".join(out)

    def by_slug(slug):
        return next((f for f in lab.db["forms"].values() if f["slug"] == slug and f["state"] != "draft"), None)

    def lang_of(request, f):
        return "ar" if request.query_params.get("lang") == "ar" and "ar" in f["langs"] else "en"

    def address(f, lang, tail=""):
        return f"/q/{f['slug']}{tail}" + ("?lang=ar" if lang == "ar" else "")

    def answer_page(request, f, lang, v=None, errs=None):
        w = WORDS[lang]
        other = f'<p><a href="/q/{f["slug"]}{"" if lang == "ar" else "?lang=ar"}" lang="{"en" if lang == "ar" else "ar"}">{w["other"]}</a></p>' if len(f["langs"]) > 1 else ""
        intro = f"<p class=lead>{e(say(f, 'intro', lang))}</p>" if f["intro"] else ""
        stop = f"<p class=err role=alert>{w['fix']}</p>" if errs else ""
        return page(request, say(f, "title", lang), f'{other}<h1>{e(say(f, "title", lang))}</h1>{intro}{stop}<p class="tip">{w["star"]}{" " + w["more"] if any(x.get("if") for x in f["questions"]) else ""}</p><form method="post" action="{address(f, lang)}" id="answer" novalidate>{show_questions(f, lang, v, errs)}<button>{w["send"]}</button></form>', lang=lang)

    def closed_page(request, f, lang):
        w = WORDS[lang]
        return page(request, w["closed"], f'<h1>{e(say(f, "title", lang))}</h1><p class="lead">{w["closed"]}.</p><p>{w["closedtext"]}</p>', lang=lang)

    @app.get("/q/{slug}")
    def answer(slug: str, request: Request):
        f = by_slug(slug)
        if not f:
            return lab.not_found(request)
        lang = lang_of(request, f)
        return answer_page(request, f, lang) if status(f) == "open" else closed_page(request, f, lang)

    @app.post("/q/{slug}")
    async def do_answer(slug: str, request: Request):
        f = by_slug(slug)
        if not f:
            return lab.not_found(request)
        lang = lang_of(request, f)
        if status(f) != "open":
            return closed_page(request, f, lang)
        w, data, values, errs = WORDS[lang], await request.form(), {}, {}
        sent = {x["id"]: [t.strip() for t in data.getlist(f"q{x['id']}") if isinstance(t, str) and t.strip()] for x in f["questions"]}
        for x in f["questions"]:
            id, given = x["id"], sent[x["id"]]
            shown = not x.get("if") or values.get(x["if"][0]) == x["if"][1]
            if not shown and (fixed or not given):
                continue
            if not given:
                if x["need"]:
                    errs[id] = w["need"]
                continue
            if x["kind"] in ("one", "many", "scale"):
                allowed = {str(k) for k in range(6 if x["kind"] == "scale" else len(x["options"]))}
                given = sorted(set(given) & allowed, key=int)
                if not given:
                    errs[id] = w["need"]
                elif fixed and x["kind"] == "many" and x.get("max") and len(given) > x["max"]:
                    errs[id] = w["over"].format(x["max"])
                else:
                    values[id] = [int(k) for k in given] if x["kind"] == "many" else int(given[0])
            elif x["kind"] == "number":
                text = given[0].translate(ARABIC_DIGITS)
                if re.fullmatch(r"[0-9]{1,6}", text) and x["min"] <= int(text) <= x["max"]:
                    values[id] = int(text)
                else:
                    errs[id] = w["number"].format(x["min"], x["max"])
            elif len(given[0]) > LONG:
                errs[id] = w["long"]
            else:
                values[id] = given[0]
        if errs:
            return answer_page(request, f, lang, sent, errs)
        f["answers"].append({"no": len(f["answers"]) + 1, "at": datetime.now().replace(microsecond=0), "values": values})
        return go(address(f, lang, "/thanks"))

    @app.get("/q/{slug}/thanks")
    def thanks(slug: str, request: Request):
        f = by_slug(slug)
        if not f:
            return lab.not_found(request)
        lang = lang_of(request, f)
        w = WORDS[lang]
        more = f'<p><a href="/q/{f["slug"]}/results">{w["see"]}</a></p>' if f["public"] or not fixed else ""
        return page(request, w["thanks"], f'<h1>{w["thanks"]}</h1><p class="lead">{w["stored"]}</p>{more}', lang=lang)

    @app.get("/q/{slug}/results")
    def public_results(slug: str, request: Request):
        f = by_slug(slug)
        if not f:
            return lab.not_found(request)
        if fixed and not f["public"]:
            return page(request, "No public results", f'<h1>{e(f["title"])}</h1><p>The author does not show the results of this questionnaire.</p>', 403)
        return page(request, f"Results: {f['title']}", f'<h1>Results: {e(f["title"])}</h1><p class="lead">{count(f)}</p>{charts(f, f["answers"], texts=False)}')

    # results

    def charts(f, answers, texts=True):
        if len(answers) < LEAST:
            return f'<p class="warn">There are fewer than {LEAST} answers. We show no results yet, because people could be recognised.</p>'
        out = []
        bar = lambda p: f'<svg class="bar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true"><rect class="all" width="100" height="6"/><rect width="{min(p, 100)}" height="6"/></svg>'  # noqa: E731
        for n, x in enumerate(f["questions"], 1):
            given = [a["values"][x["id"]] for a in answers if x["id"] in a["values"]]
            line = f"{len(given)} {'person' if len(given) == 1 else 'people'} answered"
            if x.get("if"):
                line += ". A follow-up question, which is not shown to everybody"
            if x["kind"] in ("one", "many", "scale"):
                names = list(enumerate(x["options"])) if x["kind"] != "scale" else [(k, str(k) + {1: f" – {x['low']}", 5: f" – {x['high']}"}.get(k, "")) for k in range(1, 6)] + [(0, "No opinion")]
                flat = [k for g in given for k in g] if x["kind"] == "many" else given
                base = len(given) if fixed or x["kind"] != "many" else len(flat)
                body = "<table><thead><tr><th scope=col>Answer</th><th scope=col>People</th><th scope=col>Share</th></tr></thead><tbody>" + "".join(f"<tr><td>{e(t)}{bar(percent(flat.count(k), base))}</td><td>{flat.count(k)}</td><td>{percent(flat.count(k), base)}%</td></tr>" for k, t in names) + "</tbody></table>"
                if x["kind"] == "many":
                    body += "<p class='tip'>People could choose several answers. Each share is the share of the people who answered, so together it is more than 100%.</p>"
                if x["kind"] == "scale":
                    marks = [k for k in given if k]
                    body += f"<p>Average <b>{sum(marks) / len(marks):.1f}</b> <span class='tip'>without the people who have no opinion</span></p>" if marks else "<p>There is no average, because nobody has an opinion.</p>"
            elif x["kind"] == "number":
                body = f"<p>Average <b>{sum(given) / len(given):.1f}</b>, lowest {min(given)}, highest {max(given)}</p>" if given else "<p>Nobody has answered this question.</p>"
            else:
                body = ("<ul class='quotes'>" + "".join(f"<li dir=auto>{e(t)}</li>" for t in given[-5:][::-1]) + "</ul>" + ("<p class='tip'>The latest five. All of them are in the single answers.</p>" if len(given) > 5 else "") if given else "<p>Nobody has answered this question.</p>") if texts else "<p class='tip'>Free texts are shown only to the author.</p>"
            out.append(f'<section class="result"><h2>{n}. {e(x["text"])}</h2><p class="tip">{line}.</p>{body}</section>')
        return "".join(out)

    def tabs(request, f, here):
        edit = [("questions", "Questions"), ("settings", "Settings")] if me(request)["role"] == "author" else []
        return f'<p><a href="/mine">Back to the questionnaires</a></p><h1>{e(f["title"])}</h1><nav class="tabs" aria-label="Questionnaire">' + "".join(f'<a href="/mine/{f["id"]}/{k}"{" aria-current=page" if k == here else ""}>{t}</a>' for k, t in edit + [("results", "Results"), ("answers", "Single answers")]) + "</nav>"

    def state_line(request, f):
        s = status(f)
        text = {"draft": "Draft", "open": "Open", "closed": f"Closed. {why_closed(f)}"}[s] + f". {count(f)}."
        if me(request)["role"] != "author":
            return f'<p class="line">{text}</p>'
        do = {"draft": ("open", "Open it for answers"), "open": ("close", "Close it"), "closed": ("open", "Open it again")}[s]
        see = f'<a class="go calm" href="/q/{f["slug"]}">Look at it</a>' if s == "open" else f'<a class="go calm" href="/mine/{f["id"]}/preview">Preview</a>'
        return f'<div class="line"><p>{text}</p><div class="acts">{see}<form method="post" action="/mine/{f["id"]}/state"><button name="to" value="{do[0]}">{do[1]}</button></form></div></div>'

    @app.get("/mine")
    def mine(request: Request):
        if stop := need(request):
            return stop
        p, reader = request.query_params, me(request)["role"] == "reader"
        q, state, sort = p.get("q", "").strip()[:80], p.get("state", ""), p.get("sort", "")
        rows = [f for f in lab.db["forms"].values() if (f["state"] != "draft" if reader else f["owner"] == key_of(request)) and all(w in f["title"].lower() for w in q.lower().split()) and (state not in ("draft", "open", "closed") or status(f) == state)]
        rows.sort(key={"title": lambda f: f["title"].lower(), "answers": lambda f: -len(f["answers"])}.get(sort, lambda f: (-f["made"].toordinal(), -f["id"])))
        items = []
        for f in rows:
            links = [] if reader else [("questions", "Questions"), ("settings", "Settings")]
            links += [("results", "Results")] if f["state"] != "draft" else []
            name = e(f["title"])
            links = "".join('<a href="/mine/{0}/{1}" aria-label="{2}: {3}">{2}</a>'.format(f["id"], k, t, name) for k, t in links)
            again = "" if reader else f'<form method="post" action="/mine/{f["id"]}/copy"><button class="calm" aria-label="Copy {name}">Copy</button></form>'
            items.append(f'<li><h2><a href="/mine/{f["id"]}/{"results" if reader or f["state"] != "draft" else "questions"}">{name}</a></h2><p><span class="tag {status(f)}">{status(f).capitalize()}</span> {count(f)}. Made on {day(f["made"])}{" by " + e(lab.db["users"][f["owner"]]["name"]) if reader else ""}.</p><div class="acts">{links}{again}</div></li>')
        new = "" if reader else '<form method="post" action="/mine" class="tools new">' + field("title", "Title of a new questionnaire", more='required maxlength="80"') + "<button>Make a draft</button></form>"
        return page(request, "Questionnaires", f'<h1>{"All" if reader else "My"} questionnaires</h1>{new}<form class="tools" action="/mine">{field("q", "Title", q, kind="search")}{select("state", "State", [("", "All")] + ([] if reader else [("draft", "Draft")]) + [("open", "Open"), ("closed", "Closed")], state)}{select("sort", "Order", [("", "Newest first"), ("title", "By title"), ("answers", "Most answers first")], sort)}<button class="calm">Show</button></form><p role="status">{len(rows)} questionnaire{"" if len(rows) == 1 else "s"}</p><ul class="cards one">{"".join(items)}</ul>')

    def add(request, title, **more):
        id = lab.db["next"]
        lab.db["next"] += 1
        lab.db["forms"][id] = {"id": id, "slug": f"form-{id}", "title": title, "intro": "", "owner": key_of(request), "state": "draft", "made": date.today(), "questions": [], "answers": [], "limit": None, "until": None, "public": False, "langs": ("en",), **more}
        return id

    @app.post("/mine")
    async def make(request: Request):
        if stop := need(request, True):
            return stop
        title = (await fields(request)).get("title", "")
        if not 2 <= len(title) <= 80:
            tell(request, "Enter a title of 2 to 80 characters.")
            return go("/mine")
        id = add(request, title)
        tell(request, "The draft is ready. Now add the questions.")
        return go(f"/mine/{id}/questions")

    @app.post("/mine/{id}/copy")
    def duplicate(id: str, request: Request):
        if stop := need(request, True):
            return stop
        f = form_of(request, id)
        if not f:
            return lab.not_found(request)
        extra = {k: f[k] for k in ("intro", "langs", "title_ar", "intro_ar") if k in f}
        new = add(request, f"Copy of {f['title']}"[:80], questions=copy.deepcopy(f["questions"]) if fixed else f["questions"], public=f["public"], **extra)
        tell(request, f"This is the copy of '{f['title']}'. It is a draft without answers.")
        return go(f"/mine/{new}/questions")

    def author_form(request, id):
        """The questionnaire, or the answer for somebody who may not change it."""
        stop = need(request, True)
        f = None if stop else form_of(request, id)
        return f, stop or (None if f else lab.not_found(request))

    def locked(f):
        return "There are answers already, so the questions are locked." if f["answers"] else "This questionnaire has two languages. Only our support can change its questions." if len(f["langs"]) > 1 else ""

    @app.get("/mine/{id}/questions")
    def questions(id: str, request: Request):
        f, stop = author_form(request, id)
        if stop:
            return stop
        lock, rows = locked(f), []
        for n, x in enumerate(f["questions"], 1):
            about = KINDS[x["kind"]] + (f", up to {x['max']}" if x["kind"] == "many" and x.get("max") else "") + ("" if x["need"] else ", optional")
            options = "<ul>" + "".join(f"<li>{e(t)}</li>" for t in x["options"]) + "</ul>" if x["options"] else f"<p>1 – {e(x['low'])}, 5 – {e(x['high'])}</p>" if x["kind"] == "scale" else f"<p>From {x['min']} to {x['max']}</p>" if x["kind"] == "number" else ""
            if x.get("if"):
                k, p = next((k, p) for k, p in enumerate(f["questions"], 1) if p["id"] == x["if"][0])
                about += f". Shown only after '{e(told(p, x['if'][1]))}' in question {k}"
            move = lambda to, sign: f'<form method="post" action="/mine/{f["id"]}/questions/{x["id"]}/{to}"><button class="calm" aria-label="Move question {n} {to}">{sign}</button></form>'  # noqa: E731, B023
            acts = "" if lock else f'<div class="acts"><a class="go calm" href="/mine/{f["id"]}/questions/{x["id"]}" aria-label="Change question {n}">Change</a>{move("up", "↑") if n > 1 else ""}{move("down", "↓") if n < len(f["questions"]) else ""}<form method="post" action="/mine/{f["id"]}/questions/{x["id"]}/delete"><button class="calm" aria-label="Delete question {n}">Delete</button></form></div>'
            rows.append(f'<li><h2>{n}. {e(x["text"])}</h2><p class="tip">{about}</p>{options}{acts}</li>')
        new = f'<p class="warn">{lock} Make a copy if you want other questions.</p>' if f["answers"] else f'<p class="warn">{lock}</p>' if lock else '<h2>Add a question</h2><div class="acts">' + "".join(f'<a class="go calm" href="/mine/{f["id"]}/questions/new-{k}">{t}</a>' for k, t in KINDS.items()) + "</div>"
        return page(request, f"Questions: {f['title']}", f'{tabs(request, f, "questions")}{state_line(request, f)}<ol class="cards one plain">{"".join(rows)}</ol>{"" if rows else "<p>There are no questions yet.</p>"}{new}')

    def question_page(request, f, x, v=None, errs=None):
        """The form for a question; x is the question, or the kind of a new one."""
        new = isinstance(x, str)
        kind, errs = x if new else x["kind"], errs or {}
        v = v or ({"text": "", "options": ["", "", ""], "need": True, "max": "", "if": "", "low": "", "high": "", "min": "0", "most": "10"} if new else {"text": x["text"], "options": x["options"], "need": x["need"], "max": x.get("max") or "", "if": "{}-{}".format(*x["if"]) if x.get("if") else "", "low": x.get("low", ""), "high": x.get("high", ""), "min": x.get("min", ""), "most": x.get("max", "") if kind == "number" else ""})
        before = f["questions"] if new else f["questions"][:f["questions"].index(x)]
        body = field("text", "Question", v["text"], errs.get("text"), more='required maxlength="200"')
        if kind in ("one", "many"):
            bad = f'<p class="err" id="options-err">{e(errs["options"])}</p>' if errs.get("options") else ""
            body += '<fieldset class="f"><legend>Answers</legend><div id="options">' + "".join(f'<div class="option"><input name="option" aria-label="Answer {n}" value="{e(t)}" maxlength="80"></div>' for n, t in enumerate(v["options"], 1)) + f'</div>{bad}<button type="button" class="calm" id="more" data-most="{OPTIONS}">Add an answer</button></fieldset>'
        if kind == "many":
            body += field("max", "How many can be chosen at most?", v["max"], errs.get("max"), "Leave it empty for no limit.", more='inputmode="numeric" maxlength="2"')
        if kind == "scale":
            body += field("low", "What does 1 mean?", v["low"], errs.get("low"), more='required maxlength="40"') + field("high", "What does 5 mean?", v["high"], errs.get("high"), more='required maxlength="40"')
        if kind == "number":
            body += field("min", "Lowest number", v["min"], errs.get("min"), more='required inputmode="numeric" maxlength="6"') + field("most", "Highest number", v["most"], errs.get("most"), more='required inputmode="numeric" maxlength="6"')
        parents = [(f"{p['id']}-{k}", f"Question {n}: {t}") for n, p in enumerate(before, 1) if p["kind"] == "one" for k, t in enumerate(p["options"])]
        body += f'<div class="f"><label class="tick"><input type="checkbox" name="need" value="yes"{" checked" if v["need"] else ""}> An answer is needed</label></div>' + (select("if", "Show it only after this answer", [("", "Show it always")] + parents, v["if"]) if parents else "")
        title = f"New question: {KINDS[kind]}" if new else "Change the question"
        return page(request, title, f'<p><a href="/mine/{f["id"]}/questions">Back to the questions</a></p><h1>{title}</h1><form method="post" class="box" action="/mine/{f["id"]}/questions/{"new-" + kind if new else x["id"]}">{body}<button>Save the question</button></form>')

    def question_of(request, id, qid):
        f, stop = author_form(request, id)
        if stop:
            return f, None, stop
        x = qid[4:] if qid.startswith("new-") and qid[4:] in KINDS else next((x for x in f["questions"] if str(x["id"]) == qid), None)
        if not x:
            return f, None, lab.not_found(request)
        if locked(f):
            tell(request, locked(f))
            return f, x, go(f"/mine/{f['id']}/questions")
        return f, x, None

    @app.get("/mine/{id}/questions/{qid}")
    def edit_question(id: str, qid: str, request: Request):
        f, x, stop = question_of(request, id, qid)
        return stop or question_page(request, f, x)

    @app.post("/mine/{id}/questions/{qid}")
    async def save_question(id: str, qid: str, request: Request):
        f, x, stop = question_of(request, id, qid)
        if stop:
            return stop
        data, v, errs = await request.form(), await fields(request), {}
        new = isinstance(x, str)
        kind = x if new else x["kind"]
        options = [t.strip() for t in data.getlist("option") if isinstance(t, str) and t.strip()]
        got = {"text": v.get("text", ""), "options": options, "need": v.get("need") == "yes"}
        if not 3 <= len(got["text"]) <= 200:
            errs["text"] = "Enter a question of 3 to 200 characters."
        if kind in ("one", "many"):
            if not 2 <= len(options) <= OPTIONS:
                errs["options"] = f"Enter 2 to {OPTIONS} answers."
            elif len({t.lower() for t in options}) < len(options):
                errs["options"] = "Every answer can be there only once."
            elif max(map(len, options)) > 80:
                errs["options"] = "An answer can have up to 80 characters."
            elif not new and (used := [n for n, y in enumerate(f["questions"], 1) if y.get("if") and y["if"][0] == x["id"] and y["if"][1] >= len(options)]):
                errs["options"] = f"Question {used[0]} is shown only after an answer that you have removed. Change question {used[0]} first."
        limit = v.get("max", "")
        if kind == "many":
            if limit and not (re.fullmatch(r"[0-9]{1,2}", limit) and 2 <= int(limit) <= max(2, len(options))):
                errs["max"] = "Enter a number from 2 to the number of answers, or leave it empty."
            elif limit:
                got["max"] = int(limit)
        if kind == "scale":
            for k in ("low", "high"):
                got[k] = v.get(k, "")
                if not 1 <= len(got[k]) <= 40:
                    errs[k] = "Enter a few words."
        if kind == "number":
            for k, to in (("min", "min"), ("most", "max")):
                if re.fullmatch(r"[0-9]{1,6}", v.get(k, "")):
                    got[to] = int(v[k])
                else:
                    errs[k] = "Enter a whole number."
            if not errs.keys() & {"min", "most"} and got["min"] >= got["max"]:
                errs["most"] = "This number has to be higher than the lowest one."
        before = f["questions"] if new else f["questions"][:f["questions"].index(x)]
        after = next(((p["id"], k) for p in before if p["kind"] == "one" for k in range(len(p["options"])) if f"{p['id']}-{k}" == v.get("if")), None)
        if after:
            got["if"] = after
        if errs:
            return question_page(request, f, x, {**dict.fromkeys(("max", "if", "low", "high", "min", "most"), ""), **{k: t for k, t in v.items() if k in ("max", "if", "low", "high", "min", "most")}, **{k: got[k] for k in ("text", "need")}, "options": options + [""] * (2 - len(options))}, errs)
        if new:
            f["questions"].append({"id": max([y["id"] for y in f["questions"]] + [0]) + 1, "kind": kind, **got})
        else:
            x.pop("if", None)
            x.pop("max", None)
            x.update(got)
        tell(request, "The question is saved.")
        return go(f"/mine/{f['id']}/questions")

    @app.post("/mine/{id}/questions/{qid}/{do}")
    async def arrange(id: str, qid: str, do: str, request: Request):
        f, x, stop = question_of(request, id, qid)
        if stop:
            return stop
        if isinstance(x, str) or do not in ("up", "down", "delete"):
            return lab.not_found(request)
        rows, at = f["questions"], f["questions"].index(x)
        if do == "delete":
            used = [n for n, y in enumerate(rows, 1) if y.get("if") and y["if"][0] == x["id"]]
            if used:
                tell(request, f"Question {used[0]} is shown only after an answer to this question. Change question {used[0]} first.")
            elif (await fields(request)).get("sure") != "yes":
                back = f"/mine/{f['id']}/questions"
                return page(request, "Delete the question?", f'<h1>Delete the question?</h1><p class="lead">{e(x["text"])}</p><p>It cannot be brought back.</p><div class="acts"><form method="post" action="{back}/{x["id"]}/delete"><button name="sure" value="yes">Yes, delete it</button></form><a class="go calm" href="{back}">Keep it</a></div>')
            else:
                rows.remove(x)
                tell(request, "The question is deleted.")
            return go(f"/mine/{f['id']}/questions")
        to = at + (-1 if do == "up" else 1)
        if 0 <= to < len(rows):
            first, second = rows[min(at, to)], rows[max(at, to)]
            if second.get("if") and second["if"][0] == first["id"]:
                tell(request, "A follow-up question has to stay below the question it belongs to.")
            else:
                rows[at], rows[to] = rows[to], rows[at]
                if not fixed:
                    rows[at]["options"], rows[to]["options"] = rows[to]["options"], rows[at]["options"]
                tell(request, f"The question is now number {to + 1}.")
        return go(f"/mine/{f['id']}/questions")

    @app.get("/mine/{id}/preview")
    def preview(id: str, request: Request):
        f, stop = author_form(request, id)
        if stop:
            return stop
        return page(request, f"Preview: {f['title']}", f'<p><a href="/mine/{f["id"]}/questions">Back to the questions</a></p><h1>{e(f["title"])}</h1><p class="warn">This is a preview. Nothing is stored here.</p>{show_questions(f, "en") or "<p>There are no questions yet.</p>"}')

    @app.post("/mine/{id}/state")
    async def switch(id: str, request: Request):
        f, stop = author_form(request, id)
        if stop:
            return stop
        to = (await fields(request)).get("to")
        if to == "close" and f["state"] == "open":
            f["state"] = "closed"
            tell(request, "The questionnaire is closed.")
        elif to == "open" and not f["questions"]:
            tell(request, "Add a question first.")
        elif to == "open" and f["until"] and f["until"] < date.today():
            tell(request, "The last day is over. Choose a later one in the settings first.")
        elif to == "open" and fixed and full(f):
            tell(request, "The limit of answers is reached. Choose a higher one in the settings first.")
        elif to == "open":
            f["state"] = "open"
            tell(request, f"The questionnaire is open. Its address is /q/{f['slug']}")
        return go(f"/mine/{f['id']}/questions")

    def settings_page(request, f, v=None, errs=None):
        v, errs = v or {"title": f["title"], "intro": f["intro"], "until": f["until"] or "", "limit": f["limit"] or "", "public": f["public"]}, errs or {}
        return page(request, f"Settings: {f['title']}", f'{tabs(request, f, "settings")}{state_line(request, f)}{"<p class=tip>The title and the introduction in Arabic are changed by our support.</p>" if len(f["langs"]) > 1 else ""}<form method="post" action="/mine/{f["id"]}/settings" class="box">' + field("title", "Title", v["title"], errs.get("title"), more='required maxlength="80"') + field("intro", "Introduction", v["intro"], errs.get("intro"), "Optional. It is shown above the questions.", "area", 'maxlength="500"') + field("until", "Last day", v["until"], errs.get("until"), "Optional. The questionnaire closes after this day.", "date") + field("limit", "Limit of answers", v["limit"], errs.get("limit"), "Optional. The questionnaire closes when it has this many answers.", more='inputmode="numeric" maxlength="5"')
                    + f'<div class="f"><label class="tick"><input type="checkbox" name="public" value="yes"{" checked" if v["public"] else ""}> Participants can see the results</label></div><button>Save the settings</button></form>')

    @app.get("/mine/{id}/settings")
    def settings(id: str, request: Request):
        f, stop = author_form(request, id)
        return stop or settings_page(request, f)

    @app.post("/mine/{id}/settings")
    async def save_settings(id: str, request: Request):
        f, stop = author_form(request, id)
        if stop:
            return stop
        v, errs, until, limit = await fields(request), {}, None, None
        v = {**{k: v.get(k, "") for k in ("title", "intro", "until", "limit")}, "public": v.get("public") == "yes"}
        if not 2 <= len(v["title"]) <= 80:
            errs["title"] = "Enter a title of 2 to 80 characters."
        if len(v["intro"]) > LONG:
            errs["intro"] = "At most 500 characters."
        if v["until"]:
            try:
                until = date.fromisoformat(v["until"])
            except ValueError:
                errs["until"] = "Enter a day."
            if until and until != f["until"] and not date.today() <= until <= date.today() + timedelta(730):
                errs["until"] = "Enter a day from today on, within two years."
        if v["limit"]:
            limit = int(v["limit"]) if re.fullmatch(r"[0-9]{1,5}", v["limit"]) else 0
            if limit < 1:
                errs["limit"] = "Enter a whole number from 1 to 99999."
        if errs:
            return settings_page(request, f, v, errs)
        f.update(title=v["title"], intro=v["intro"], until=until, limit=limit, public=v["public"])
        tell(request, "The settings are saved.")
        return go(f"/mine/{f['id']}/settings")

    @app.get("/mine/{id}/results")
    def results(id: str, request: Request):
        if stop := need(request):
            return stop
        f = form_of(request, id)
        if not f:
            return lab.not_found(request)
        choices = {f"{x['id']}-{k}": (x["id"], k, f"{x['text']} {t}") for x in f["questions"] if x["kind"] == "one" for k, t in enumerate(x["options"])}
        only = request.query_params.get("only", "")
        some = [a for a in f["answers"] if only not in choices or a["values"].get(choices[only][0]) == choices[only][1]]
        part = f"{len(some)} of {len(f['answers'])} answers" if only in choices else count(f)
        pick = f'<form class="tools" action="/mine/{f["id"]}/results">{select("only", "Count only the people who answered", [("", "Everybody")] + [(k, t) for k, (*_, t) in choices.items()], only)}<button class="calm">Show</button></form>' if choices and f["answers"] else ""
        file = f'<p><a href="/mine/{f["id"]}/answers.csv" download>Download all answers (CSV)</a></p>' if len(f["answers"]) >= LEAST else ""
        return page(request, f"Results: {f['title']}", f'{tabs(request, f, "results")}{state_line(request, f)}{pick}<p role="status" class="lead">{part}</p>{charts(f, some if fixed or len(some) < LEAST else f["answers"])}{file}')

    def told(x, value):
        """An answer as text."""
        options = x["options"]
        if x["kind"] in ("one", "many"):
            return "; ".join(options[k] if k < len(options) else "?" for k in (value if isinstance(value, list) else [value]))
        return "No opinion" if x["kind"] == "scale" and not value else str(value)

    @app.get("/mine/{id}/answers")
    def answers(id: str, request: Request):
        if stop := need(request):
            return stop
        f = form_of(request, id)
        if not f:
            return lab.not_found(request)
        head = f"{tabs(request, f, 'answers')}{state_line(request, f)}"
        if len(f["answers"]) < LEAST:
            return page(request, f"Single answers: {f['title']}", head + charts(f, f["answers"]))
        n, rows = request.query_params.get("page", "1"), f["answers"][::-1]
        pages = -(-len(rows) // PER_PAGE)
        n = min(max(1, int(n)), pages) if re.fullmatch(r"[0-9]{1,5}", n) else 1
        items = "".join(f'<li><h2>Answer {a["no"]}</h2><p class="tip">{day(a["at"])}, {a["at"]:%H:%M}</p><dl>' + "".join(f'<dt>{e(x["text"])}</dt><dd dir="auto">{e(told(x, a["values"][x["id"]]))}</dd>' for x in f["questions"] if x["id"] in a["values"]) + "</dl></li>" for a in rows[(n - 1) * PER_PAGE:n * PER_PAGE])
        link = lambda to, text: f'<a href="/mine/{f["id"]}/answers?{urlencode({"page": to})}">{text}</a>'  # noqa: E731
        pager = f'<nav class="pager" aria-label="Pages">{link(n - 1, "Newer") if n > 1 else ""}<span>Page {n} of {pages}</span>{link(n + 1, "Older") if n < pages else ""}</nav>' if pages > 1 else ""
        return page(request, f"Single answers: {f['title']}", f'{head}<p>The newest answer comes first. Questions without an answer are left out.</p><ol class="cards one plain">{items}</ol>{pager}<p><a href="/mine/{f["id"]}/answers.csv" download>Download all answers (CSV)</a></p>')

    @app.get("/mine/{id}/answers.csv")
    def export(id: str, request: Request):
        if stop := need(request):
            return stop
        f = form_of(request, id)
        if not f or len(f["answers"]) < LEAST:
            return lab.not_found(request)
        out = io.StringIO()
        w = csv.writer(out)
        safe = lambda t: "'" + t if t[:1] in "=+-@" else t  # a spreadsheet takes it for a formula  # noqa: E731
        w.writerow(["Number", "Day", "Time"] + [x["text"] for x in f["questions"]])
        for a in f["answers"]:
            cells = [safe(told(x, a["values"][x["id"]])) if x["id"] in a["values"] else "" for x in f["questions"] if fixed or x["id"] in a["values"]]
            w.writerow([a["no"], a["at"].date().isoformat(), f"{a['at']:%H:%M}", *cells])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="answers-{f["slug"]}.csv"', "Cache-Control": "no-store"})

    return app
