"""Solderpost: a community where people help each other repair electronics."""

import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse

from labs.kit import LOOSE_CSP, Lab, e, fields, go, local_path, sess, valid_email

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="4" fill="#2b2140"/>'
        '<path d="M5 16h6l3-8 5 16 3-8h5" stroke="#8df0c0" stroke-width="2.6" fill="none"/></svg>')
BOARDS = {"audio": ("Audio and radio", "Amplifiers, tuners, tape decks and speakers"), "kitchen": ("Kitchen", "Mixers, kettles, coffee machines"),
          "computers": ("Computers", "Laptops, keyboards, power supplies"), "tools": ("Bench and tools", "Irons, meters, parts and method")}
#        id, board, author, hours before today, votes, title, text, replies, locked
THREADS = [
    (101, "audio", 5, 700, 14, "Hum on one channel after replacing capacitors", "I replaced all the electrolytics in a 1978 receiver. The left channel now hums, even with the volume at zero.", 20, False),
    (102, "audio", 4, 660, 9, "What's a fair price for a cassette deck service?", "Belts, pinch roller and a clean. I would like to charge a neighbour something reasonable.", 10, False),
    (103, "kitchen", 1, 610, 6, "Stand mixer runs only on full speed", "The speed control does nothing between 1 and 5. It jumps straight to the maximum.", 6, False),
    (104, "tools", 6, 590, 21, "Leaded & lead-free solder on the same board", "Is it safe to touch up lead-free joints with leaded solder? I read very different answers.", 13, False),
    (105, "computers", 7, 520, 3, "Laptop charges only when switched off", "The battery light goes out as soon as the machine boots. The adapter gives a steady 19 volts.", 4, False),
    (106, "audio", 2, 480, 7, "Tuner drifts when the case gets warm", "After twenty minutes the station slides away. Cooling spray on the coil brings it back.", 3, False),
    (107, "kitchen", 5, 430, 2, "Coffee machine trips the breaker", "It trips only while heating. Cold, everything measures fine.", 2, False),
    (108, "computers", 4, 390, 5, "Keyboard with three dead columns", "Coffee, of course. I cleaned the membrane, and three columns are still dead.", 1, False),
    (109, "tools", 1, 350, 11, "Which multimeter for a beginner?", "My budget is around 60 euros. I mostly repair small kitchen machines.", 8, False),
    (110, "audio", 7, 320, 4, "Speaker foam: glue or replace?", "The surrounds are cracked but not torn. Is glue worth trying first?", 5, False),
    (111, "audio", 6, 300, 1, "Turntable runs 2% fast", "Checked with a strobe disc. The trim pot is at the end of its range.", 0, False),
    (112, "computers", 2, 260, 8, "Power supply clicks, then goes silent", "One click every two seconds. No shorts on the outputs that I can find.", 7, False),
    (113, "tools", 5, 230, 16, "Read this before you open a microwave", "The capacitor can kill you long after the plug is out. Please ask someone with training.", 4, True),
    (114, "kitchen", 4, 200, 3, "Kettle switches off too early", "It clicks off at about 80 degrees. The base looks clean.", 1, False),
    (115, "audio", 1, 160, 10, "Mystery connector on a 1960s radio", "Four pins in a square, about 12 mm apart, behind the aerial socket.", 6, False),
    (116, "computers", 5, 130, 2, "Fan noise after a dust clean", "I used compressed air. Now there is a ticking at low speed.", 2, False),
    (117, "tools", 7, 100, 6, "Flux residue: does it matter?", "The label says no-clean, my microscope says otherwise.", 5, False),
    (118, "audio", 4, 76, 3, "Tape deck eats tapes on rewind only", "Play is fine. Rewind makes a loop after about a minute.", 1, False),
    (119, "kitchen", 2, 55, 4, "Hand blender smells of burning", "It still runs, but the motor vents get hot within ten seconds.", 3, False),
    (120, "computers", 6, 31, 1, "USB port only works at an angle", "Reflowed the four pins, no change. The shield tabs look loose.", 0, False),
    (121, "audio", 5, 20, 5, "Clicks in the headphone output", "Only when I turn the bass knob. Contact cleaner helped for a day.", 2, False),
    (122, "audio", 7, 9, 2, "Looking for a service manual, 1983 amplifier", "I have the model number and good photos of the board.", 1, False),
]
ANSWERS = ["Check the ground connection first. A cracked joint there explains a lot.", "Can you post the voltages you measured, with and without load?", "I had the same thing last winter. It was a dry joint next to the heat sink.",
           "Before you order parts, swap the two sides and see if the problem moves.", "Please unplug it and wait ten minutes before you touch anything inside.", 
           "A photo of both sides of the board would help.", "Replace it with one of the same value and a higher voltage rating.", "Clean it with isopropyl alcohol and a soft brush, then test again.", "I would not throw it away yet. These are easy to get running.",
           "Look for a component that is darker than its neighbours.", "The switch is the usual suspect in this series."]
THANKS = ["Thank you, that is exactly the kind of detail I was missing.", "Measured it again: 11.8 volts, steady.", "No change so far. I will try the next idea tonight.", "Good point, I had not looked there yet."]
RULES = ["Be kind. Everyone was a beginner once.", "Mains voltage is dangerous. Say so when you give advice about it.", "One question per thread, with a clear title.", "Never post another member's contact details.",
         "You can edit your own posts. Moderators can edit or lock when needed.", "A locked thread takes no more replies."]
PER_LIST, PER_THREAD = 8, 10


def seed():
    base = datetime.combine(date.today(), time())
    names = [(1, "ferrite_fay", "fay@solderpost.example", "Ferrite-2026!", "member", "I repair kitchen machines at a repair café on Saturdays.", False),
             (2, "marek_ohm", "marek@solderpost.example", "Resistor-2026!", "member", "Old tuners, new tricks.", False), (3, "inge_mod", "inge@solderpost.example", "Moderate-2026!", "moderator", "I keep the boards tidy. Write to me if something looks wrong.", True),
             (4, "patchcord", "p.lindqvist@post.example", None, "member", "Collector of tape decks. Too many tape decks.", False), (5, "oldradio_jan", "jan.vermaas@post.example", None, "member", "Retired radio technician.", False),
             (6, "tinwhisker", "tilda.oke@post.example", None, "member", "Teacher, solder enthusiast.", True), (7, "volt_and_found", "samuel.irie@post.example", None, "member", "I pick up abandoned things from the kerb.", False)]
    people = {n: dict(id=n, name=a, email=b, pw=c, role=d, bio=x, show_email=s, joined=(date.today() - timedelta(1500 - n * 97)).isoformat()) for n, a, b, c, d, x, s in names}
    threads, posts, pid = {}, {}, 1000
    for tid, board, who, hours, votes, title, text, replies, locked in THREADS:
        threads[tid] = dict(id=tid, board=board, title=title, locked=locked)
        others = [n for n in (5, 4, 6, 7, 2, 1) if n != who]
        for n in range(replies + 1):
            pid += 1
            posts[pid] = dict(id=pid, thread=tid, who=who if n == 0 or n % 4 == 3 else others[(tid + n) % len(others)], at=base - timedelta(hours=hours * (1 - n / (replies + 4))), text=text if n == 0 else THANKS[(tid + n // 4) % 4] if n % 4 == 3 else ANSWERS[(tid * 5 + n) % len(ANSWERS)],
                              score=votes if n == 0 else (tid + n * 3) % 6, votes={}, edited=False)
    notes = [dict(who=1, text="patchcord replied to “Which multimeter for a beginner?”", link="/t/109", read=False), dict(who=1, text="oldradio_jan replied to “Mystery connector on a 1960s radio”", link="/t/115", read=False),
             dict(who=1, text="tinwhisker replied to “Stand mixer runs only on full speed”", link="/t/103", read=True), dict(who=2, text="patchcord replied to “Hand blender smells of burning”", link="/t/119", read=False),
             dict(who=2, text="ferrite_fay replied to “Power supply clicks, then goes silent”", link="/t/112", read=False)]
    return dict(people=people, threads=threads, posts=posts, notes=notes, reports=[dict(post=1003, who=6, why="Off topic", done=False)])


def create_app(fixed: bool = False):
    lab = Lab("forum", fixed, "sp_session", seed, ICON, LOOSE_CSP)
    app = lab.app
    app.state.lab = lab
    css, js = lab.asset("forum.css", "forum.css"), lab.asset("forum.js", "forum.js")

    def me(request):
        return lab.db["people"].get(sess(request).get("uid"))

    def ago(at):
        minutes = int((datetime.now() - at).total_seconds() // 60)
        if minutes < 1:
            return "just now"
        for size, unit in ((60, "minute"), (24, "hour"), (30, "day"), (10 ** 6, "month")):
            if minutes < size:
                return f'{minutes} {unit}{"" if minutes == 1 else "s"} ago'
            minutes //= size

    def stamp(at):
        return f'<time datetime="{at:%Y-%m-%dT%H:%M}">{ago(at)}</time>'

    def posts_of(tid):
        return [p for p in lab.db["posts"].values() if p["thread"] == tid]

    def unread(user):
        return sum(n["who"] == user["id"] and not n["read"] for n in lab.db["notes"])

    def plural(n, one, many=None):
        return f"{n} {one if n == 1 else many or one + 's'}"

    def page(request, title, body, code=200):
        user, s, path = me(request), sess(request), request.url.path
        flash = s.pop("flash", None)
        note = f'<p class="flash" role="status">{e(flash)}</p>' if flash else ""
        if user:
            n = unread(user)
            mod = '<a href="/mod">Reports</a>' if user["role"] == "moderator" else ""
            who = f'{mod}<a href="/notifications">Notifications <span class="badge" id="badge"{"" if n else " hidden"}>{n}</span></a><a href="/u/{user["name"]}">{e(user["name"])}</a><a href="/settings">Settings</a><form method="post" action="/signout"><button class="link">Sign out</button></form>'
        else:
            who = '<a href="/signin">Sign in</a><a href="/signup">Join</a>'
        boards = "".join(f'<li><a href="/c/{k}"{" aria-current=page" if path == f"/c/{k}" else ""}>{x[0]}</a></li>' for k, x in BOARDS.items())
        return HTMLResponse(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} · Solderpost</title>
<meta name="description" content="Ask, answer and repair. A friendly community for fixing electronics at home."><link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}"><script src="{js}" defer></script></head><body>
<a class="skip" href="#main">Skip to content</a><header class="bar"><a class="logo" href="/">solder<b>post</b></a><form class="find" action="/search" role="search"><input type="search" name="q" aria-label="Search threads" placeholder="Search threads" value="{e(request.query_params.get("q", "")) if path == "/search" else ""}"><button>Search</button></form><div class="who">{who}</div></header>
<div class="cols"><nav class="boards" aria-label="Boards"><a class="btn" href="/new">New thread</a><ul><li><a href="/"{" aria-current=page" if path == "/" else ""}>All threads</a></li>{boards}</ul><ul><li><a href="/members">Members</a></li><li><a href="/rules">House rules</a></li></ul></nav><main id="main">{note}{body}</main></div>
<footer>Solderpost is run by volunteers. Unplug it first.</footer></body></html>""", code, headers={"Cache-Control": "no-store"} if user else None)

    def missing(request):
        return page(request, "Not found", '<h1>Nothing here</h1><p>This page does not exist or has moved. <a href="/">See all threads</a></p>', 404)

    def refuse(request, text):
        return page(request, "Not allowed", f"<h1>You cannot do this</h1><p>{text}</p>", 403)

    lab.not_found = missing
    lab.crash_page = lambda request, error: page(request, "Error", "<h1>A fuse blew</h1><p>Something failed on our side. Please try again.</p>", 500)

    def need(request):
        if me(request):
            return None
        return go("/signin?next=" + quote(request.url.path if request.method == "GET" else "/", safe=""))

    def number(value, default=1):
        return int(value) if re.fullmatch(r"\d{1,6}", value or "") else default

    def alert(errs):
        return f'<div class="alert" role="alert"><ul>{"".join(f"<li>{x}</li>" for x in errs)}</ul></div>' if errs else ""

    def inp(name, label, value="", kind="text", extra="", hint=""):
        return f'<p class="f"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" value="{e(value)}" {extra}>{f"<small>{hint}</small>" if hint else ""}</p>'

    def area(name, label, value="", rows=6, most=4000):
        return f'<p class="f"><label for="{name}">{label}</label><textarea id="{name}" name="{name}" rows="{rows}" maxlength="{most}">{e(value)}</textarea></p>'

    def pager(path, now, last):
        if last < 2:
            return ""
        glue = "&amp;" if "?" in path else "?"
        links = "".join(f'<a href="{path}{glue}page={n}"{" aria-current=page" if n == now else ""} aria-label="Page {n}">{n}</a>' for n in range(1, last + 1))
        return f'<nav class="pager" aria-label="Pages">{links}</nav>'

    def last_page(tid):
        n = len(posts_of(tid)) - 1
        return max(1, -(-n // PER_THREAD)) if fixed else n // PER_THREAD + 1

    def row(t):
        ps = posts_of(t["id"])
        n, last = len(ps) - 1, ps[-1]
        tail = f'<a href="/t/{t["id"]}?page={last_page(t["id"])}#p{last["id"]}">Last reply</a> {stamp(last["at"])}' if n else stamp(last["at"])
        lock = '<span class="tag">Locked</span> ' if t["locked"] else ""
        return f'<li class="row"><div class="score"><b>{ps[0]["score"]}</b><span>vote{"" if ps[0]["score"] == 1 else "s"}</span></div><div><h2>{lock}<a href="/t/{t["id"]}">{e(t["title"])}</a></h2><p class="meta">{e(lab.db["people"][ps[0]["who"]]["name"])} in {BOARDS[t["board"]][0]} · {plural(n, "reply", "replies")} · {tail}</p></div></li>'

    def listing(request, rows, path, empty="No threads here yet."):
        last = max(1, -(-len(rows) // PER_LIST))
        now = number(request.query_params.get("page"))
        if not 1 <= now <= last:
            return None
        start = (now - 1) * PER_LIST
        if not fixed and now > 1:
            start += 1
        part = rows[start:start + PER_LIST]
        return f'<p class="count">{plural(len(rows), "thread")}</p>' + (f'<ol class="rows">{"".join(map(row, part))}</ol>' if part else f"<p>{empty}</p>") + pager(path, now, last)

    def newest(rows):
        return sorted(rows, key=lambda t: max(p["at"] for p in posts_of(t["id"])), reverse=True)

    # --- reading

    @app.get("/")
    def front(request: Request, tab: str = "latest"):
        rows, few = newest(lab.db["threads"].values()), 0 if fixed else 1
        if tab == "top":
            rows.sort(key=lambda t: -posts_of(t["id"])[0]["score"])
        elif tab == "unanswered":
            rows = [t for t in rows if len(posts_of(t["id"])) - 1 <= few]
        elif tab != "latest":
            return missing(request)
        tabs = "".join(f'<a href="/{"" if k == "latest" else f"?tab={k}"}"{" aria-current=true" if k == tab else ""}>{x}</a>' for k, x in (("latest", "Latest"), ("top", "Top voted"), ("unanswered", "Unanswered")))
        body = listing(request, rows, "/" if tab == "latest" else f"/?tab={tab}")
        return page(request, "All threads", f'<h1>What is on the bench?</h1><nav class="tabs" aria-label="Order">{tabs}</nav>{body}') if body else missing(request)

    @app.get("/c/{board}")
    def board_page(board: str, request: Request):
        if board not in BOARDS:
            return missing(request)
        body = listing(request, newest(t for t in lab.db["threads"].values() if t["board"] == board), f"/c/{board}")
        return page(request, BOARDS[board][0], f"<h1>{BOARDS[board][0]}</h1><p>{BOARDS[board][1]}</p>{body}") if body else missing(request)

    @app.get("/search")
    def search(request: Request, q: str = ""):
        want = q.strip().lower()
        rows = [t for t in newest(lab.db["threads"].values()) if want and (want in t["title"].lower() or any(want in p["text"].lower() for p in posts_of(t["id"])))]
        show = e if fixed else lambda x: e(e(x))
        items = "".join(f'<li><h2><a href="/t/{t["id"]}">{show(t["title"])}</a></h2><p>{e(posts_of(t["id"])[0]["text"][:140])}</p></li>' for t in rows)
        found = f'<p class="count" role="status">{plural(len(rows), "result")} for “{e(q)}”</p><ul class="hits">{items}</ul>' if want else "<p>Type a word in the search box, for example “solder” or “kettle”.</p>"
        return page(request, "Search", f"<h1>Search</h1>{found}")

    def post_html(request, p, first=False):
        user, author = me(request), lab.db["people"][p["who"]]
        mine = p["votes"].get(user["id"], 0) if user else 0
        own = user and user["id"] == p["who"]
        votes = f'<b class="n">{p["score"]}</b>' if own else f'<button type="button" data-vote="up" aria-label="Vote up" aria-pressed="{"true" if mine > 0 else "false"}">▲</button><b class="n">{p["score"]}</b><button type="button" data-vote="down" aria-label="Vote down" aria-pressed="{"true" if mine < 0 else "false"}">▼</button>'
        tools = f'<a href="/post/{p["id"]}/edit">Edit</a>' if own or user and user["role"] == "moderator" else ""
        if user and not own:
            tools += f'<a href="/report/{p["id"]}">Report</a>'
        text = "<br>".join(e(p["text"]).splitlines())
        return f'<article class="post{" first" if first else ""}" id="p{p["id"]}" data-post="{p["id"]}"><div class="vote">{votes}</div><div class="says"><p class="meta"><a href="/u/{author["name"]}">{e(author["name"])}</a> · {stamp(p["at"])}{" · edited" if p["edited"] else ""}</p><p>{text}</p><div class="tools">{tools}</div></div></article>'

    def thread_page(request, t, now, errs=(), text="", code=200):
        ps, user = posts_of(t["id"]), me(request)
        n = len(ps) - 1
        last = max(1, -(-n // PER_THREAD))
        if not 1 <= now <= last:
            return missing(request)
        part = ps[1 + (now - 1) * PER_THREAD:1 + now * PER_THREAD]
        lock = '<p class="lock">This thread is locked by a moderator. New replies are closed.</p>' if t["locked"] else ""
        if t["locked"] and fixed:
            form = ""
        elif user:
            form = f'<h2>Your reply</h2>{alert(errs)}<form method="post" action="/t/{t["id"]}" novalidate>{area("text", "Reply", text)}<button class="btn">Post reply</button></form>'
        else:
            form = f'<p><a href="/signin?next=/t/{t["id"]}">Sign in</a> to reply.</p>'
        power = f'<form method="post" action="/mod/lock/{t["id"]}"><button class="link">{"Unlock" if t["locked"] else "Lock"} this thread</button></form>' if user and user["role"] == "moderator" else ""
        return page(request, t["title"], f"""<p class="crumb"><a href="/">All threads</a> / <a href="/c/{t["board"]}">{BOARDS[t["board"]][0]}</a></p><h1>{e(t["title"])}</h1>{power}{lock}{post_html(request, ps[0], True)}
<h2>{plural(n, "reply", "replies")}</h2>{"".join(post_html(request, p) for p in part)}{pager(f"/t/{t['id']}", now, last)}{form}""", code)

    def find(kind, key):
        return lab.db[kind].get(number(key, -1))

    @app.get("/t/{tid}")
    def thread(tid: str, request: Request):
        t = find("threads", tid)
        return thread_page(request, t, number(request.query_params.get("page"))) if t else missing(request)

    @app.post("/t/{tid}")
    async def reply(tid: str, request: Request):
        t, f = find("threads", tid), await fields(request)
        if not t:
            return missing(request)
        stop = need(request)
        if stop:
            return stop
        if fixed and t["locked"]:
            return refuse(request, "This thread is locked, so it takes no more replies.")
        text, user = f.get("text", "")[:4000], me(request)
        if len(text) < 2:
            return thread_page(request, t, 1, ["Write something before you post."], text, 422)
        pid = max(lab.db["posts"]) + 1
        starter = posts_of(t["id"])[0]["who"]
        lab.db["posts"][pid] = dict(id=pid, thread=t["id"], who=user["id"], at=datetime.now(), text=text, score=0, votes={}, edited=False)
        if starter != user["id"]:
            lab.db["notes"].insert(0, dict(who=starter, text=f'{user["name"]} replied to “{t["title"]}”', link=f'/t/{t["id"]}', read=False))
        sess(request)["flash"] = "Your reply is posted."
        return go(f'/t/{t["id"]}?page={last_page(t["id"])}#p{pid}')

    @app.post("/api/vote/{pid}")
    async def vote(pid: str, request: Request):
        user, p = me(request), find("posts", pid)
        if not user:
            return JSONResponse({"error": "Sign in to vote."}, 401)
        way = {"up": 1, "down": -1}.get((await fields(request)).get("way"))
        if not p or not way:
            return JSONResponse({"error": "Unknown post."}, 404)
        if p["who"] == user["id"]:
            return JSONResponse({"error": "You cannot vote on your own post."}, 403)
        had = p["votes"].get(user["id"], 0)
        now = 0 if had == way else way
        if fixed:
            p["score"] += now - had
        else:
            now = way
            p["score"] += way
        p["votes"][user["id"]] = now
        return JSONResponse({"score": p["score"], "mine": now})

    # --- writing

    def new_page(request, f, errs=(), code=200):
        options = '<option value="">Choose a board</option>' + "".join(f'<option value="{k}"{" selected" if f.get("board") == k else ""}>{x[0]}</option>' for k, x in BOARDS.items())
        return page(request, "New thread", f"""<h1>Start a new thread</h1>{alert(errs)}<form method="post" action="/new" novalidate><p class="f"><label for="board">Board</label><select id="board" name="board">{options}</select></p>
{inp("title", "Title", f.get("title", ""), extra='maxlength="120" aria-describedby="title-tip"')}<p id="title-tip" class="tip">At least 10 characters. Say what is wrong, and with which machine.</p>{area("text", "Describe the problem", f.get("text", ""), 9)}<button class="btn">Post thread</button></form>""", code)

    @app.get("/new")
    def new(request: Request):
        return need(request) or new_page(request, {"board": request.query_params.get("board", "")})

    @app.post("/new")
    async def new_send(request: Request):
        stop = need(request)
        if stop:
            return stop
        f, errs = await fields(request), []
        if f.get("board") not in BOARDS:
            errs.append("Choose a board.")
        if len(f.get("title", "")) < 10:
            errs.append("The title needs at least 10 characters.")
        if len(f.get("text", "")) < 20:
            errs.append("Describe the problem in at least 20 characters.")
        if errs:
            return new_page(request, f if fixed else {}, errs, 422)
        tid, pid = max(lab.db["threads"]) + 1, max(lab.db["posts"]) + 1
        lab.db["threads"][tid] = dict(id=tid, board=f["board"], title=f["title"][:120], locked=False)
        lab.db["posts"][pid] = dict(id=pid, thread=tid, who=me(request)["id"], at=datetime.now(), text=f["text"][:4000], score=0, votes={}, edited=False)
        sess(request)["flash"] = "Your thread is online."
        return go(f"/t/{tid}")

    def may_edit(request, p):
        user = me(request)
        return not fixed or p["who"] == user["id"] or user["role"] == "moderator"

    def edit_page(request, p, text, errs=(), code=200):
        return page(request, "Edit post", f'<p class="crumb"><a href="/t/{p["thread"]}">{e(lab.db["threads"][p["thread"]]["title"])}</a></p><h1>Edit post</h1>{alert(errs)}<form method="post" action="/post/{p["id"]}/edit" novalidate>{area("text", "Text", text, 8)}<button class="btn">Save changes</button> <a href="/t/{p["thread"]}">Cancel</a></form>', code)

    @app.get("/post/{pid}/edit")
    def edit(pid: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        p = find("posts", pid)
        if not p:
            return missing(request)
        return edit_page(request, p, p["text"]) if may_edit(request, p) else refuse(request, "You can only edit your own posts.")

    @app.post("/post/{pid}/edit")
    async def edit_save(pid: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        p, text = find("posts", pid), (await fields(request)).get("text", "")[:4000]
        if not p:
            return missing(request)
        if not may_edit(request, p):
            return refuse(request, "You can only edit your own posts.")
        if len(text) < 2:
            return edit_page(request, p, text, ["A post cannot be empty."], 422)
        p.update(text=text, edited=True)
        sess(request)["flash"] = "The post has been changed."
        return go(f'/t/{p["thread"]}')

    REASONS = ["Off topic", "Dangerous advice", "Unfriendly", "Advertising"]

    @app.get("/report/{pid}")
    def report(pid: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        p = find("posts", pid)
        if not p:
            return missing(request)
        ticks = "".join(f'<label class="pick"><input type="radio" name="why" value="{x}"{" checked" if n == 0 else ""}> {x}</label>' for n, x in enumerate(REASONS))
        return page(request, "Report a post", f'<h1>Report a post</h1><blockquote>{e(p["text"][:200])}</blockquote><form method="post" action="/report/{pid}"><fieldset><legend>What is the problem?</legend>{ticks}</fieldset><button class="btn">Send to the moderators</button> <a href="/t/{p["thread"]}">Cancel</a></form>')

    @app.post("/report/{pid}")
    async def report_send(pid: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        p, why = find("posts", pid), (await fields(request)).get("why")
        if not p or why not in REASONS:
            return missing(request)
        lab.db["reports"].append(dict(post=p["id"], who=me(request)["id"], why=why, done=False))
        sess(request)["flash"] = "Thank you. A moderator will look at it."
        return go(f'/t/{p["thread"]}')

    # --- people

    @app.get("/members")
    def members(request: Request):
        cards = "".join(f'<li><a href="/u/{p["name"]}">{e(p["name"])}</a><span class="meta">{plural(sum(x["who"] == p["id"] for x in lab.db["posts"].values()), "post")}</span></li>' for p in lab.db["people"].values())
        return page(request, "Members", f'<h1>Members</h1><ul class="people">{cards}</ul>')

    @app.get("/u/{name}")
    def profile(name: str, request: Request):
        p = next((x for x in lab.db["people"].values() if x["name"] == name), None)
        if not p:
            return missing(request)
        started = [t for t in newest(lab.db["threads"].values()) if posts_of(t["id"])[0]["who"] == p["id"]]
        wrote, user = sum(x["who"] == p["id"] for x in lab.db["posts"].values()), me(request)
        mail = f'<div><dt>Email</dt><dd>{e(p["email"])}</dd></div>' if p["show_email"] or not fixed else ""
        joined = date.fromisoformat(p["joined"])
        edit = '<p><a href="/settings">Edit my profile</a></p>' if user and user["id"] == p["id"] else ""
        return page(request, p["name"], f"""<h1>{e(p["name"])}</h1><p class="bio">{e(p["bio"]) if fixed else p["bio"]}</p>{edit}<dl class="facts"><div><dt>Role</dt><dd>{p["role"].title()}</dd></div><div><dt>Member since</dt><dd>{joined:%B %Y}</dd></div><div><dt>Posts</dt><dd>{wrote}</dd></div>{mail}</dl>
<h2>Threads started</h2>{f'<ul class="plainlist">{"".join(f"""<li><a href="/t/{t["id"]}">{e(t["title"])}</a></li>""" for t in started)}</ul>' if started else "<p>None yet.</p>"}""")

    def settings_page(request, f, errs=(), code=200):
        return page(request, "Settings", f"""<h1>Settings</h1>{alert(errs)}<form method="post" action="/settings" novalidate>{inp("email", "Email address", f["email"], "email", 'autocomplete="email"')}<label class="pick"><input type="checkbox" name="show_email" value="1"{" checked" if f["show_email"] else ""}> Show my email address on my public profile</label>
{area("bio", "About me", f["bio"], 4, 300)}<p class="tip">Plain text, up to 300 characters. Everyone can read this.</p><button class="btn">Save settings</button></form>""", code)

    @app.get("/settings")
    def settings(request: Request):
        return need(request) or settings_page(request, me(request))

    @app.post("/settings")
    async def settings_save(request: Request):
        stop = need(request)
        if stop:
            return stop
        f, user = await fields(request), me(request)
        new = dict(email=f.get("email", "").lower(), show_email=f.get("show_email") == "1", bio=f.get("bio", "")[:300])
        errs = []
        if not valid_email(new["email"]):
            errs.append("Enter a valid email address.")
        elif any(p["email"] == new["email"] and p is not user for p in lab.db["people"].values()):
            errs.append("Another member already uses this email address.")
        if errs:
            return settings_page(request, new, errs, 422)
        user.update(new)
        sess(request)["flash"] = "Your settings are saved."
        return go("/settings")

    @app.get("/notifications")
    def notifications(request: Request):
        stop = need(request)
        if stop:
            return stop
        user = me(request)
        mine = [n for n in lab.db["notes"] if n["who"] == user["id"]]
        items = "".join(f'<li class="{"" if n["read"] else "new"}">{"" if n["read"] else "<span class=dot>New</span> "}<a href="{n["link"]}">{e(n["text"])}</a></li>' for n in mine)
        button = '<button class="btn" type="button" id="read-all">Mark all as read</button>' if unread(user) else ""
        return page(request, "Notifications", f'<h1>Notifications</h1>{button}<p id="read-note" role="status"></p>' + (f'<ul class="notes">{items}</ul>' if items else "<p>Nothing yet. Replies to your threads show up here.</p>"))

    @app.post("/api/notifications/read")
    def read_all(request: Request):
        user = me(request)
        if not user:
            return JSONResponse({"error": "Sign in first."}, 401)
        for n in lab.db["notes"]:
            if n["who"] == user["id"]:
                n = n if fixed else dict(n)
                n["read"] = True
        return JSONResponse({"ok": True})

    @app.get("/mod")
    def mod(request: Request):
        stop = need(request)
        if stop:
            return stop
        if me(request)["role"] != "moderator":
            return refuse(request, "Only moderators can see reported posts.")
        items = "".join(f'<li><p><b>{r["why"]}</b>, reported by {e(lab.db["people"][r["who"]]["name"])}</p><blockquote>{e(lab.db["posts"][r["post"]]["text"][:200])}</blockquote><a href="/t/{lab.db["posts"][r["post"]]["thread"]}">Open the thread</a> <form method="post" action="/mod/done/{n}"><button class="link">Mark as handled</button></form></li>' for n, r in enumerate(lab.db["reports"]) if not r["done"])
        return page(request, "Reports", "<h1>Reported posts</h1>" + (f'<ul class="reports">{items}</ul>' if items else "<p>No open reports.</p>"))

    @app.post("/mod/{what}/{key}")
    def mod_act(what: str, key: str, request: Request):
        stop = need(request)
        if stop:
            return stop
        if me(request)["role"] != "moderator":
            return refuse(request, "Only moderators can do this.")
        n, t = number(key, -1), find("threads", key)
        if what == "done" and 0 <= n < len(lab.db["reports"]):
            lab.db["reports"][n]["done"] = True
            return go("/mod")
        if what == "lock" and t:
            t["locked"] = not t["locked"]
            sess(request)["flash"] = "The thread is locked." if t["locked"] else "The thread is open again."
            return go(f"/t/{key}")
        return missing(request)

    @app.get("/rules")
    def rules(request: Request):
        return page(request, "House rules", f'<h1>House rules</h1><ol class="plainlist">{"".join(f"<li>{x}</li>" for x in RULES)}</ol>')

    def signin_page(request, f, errs=(), code=200):
        return page(request, "Sign in", f"""<h1>Sign in</h1>{alert(errs)}<form method="post" action="/signin" class="slim"><input type="hidden" name="next" value="{e(f.get("next", ""))}">{inp("email", "Email address", f.get("email", ""), "email", 'required autocomplete="username"')}{inp("password", "Password", "", "password", 'required autocomplete="current-password"')}<button class="btn">Sign in</button></form><p>New here? <a href="/signup">Join Solderpost</a></p>""", code)

    @app.get("/signin")
    def signin(request: Request, next: str = ""):
        return go("/") if me(request) else signin_page(request, {"next": next})

    @app.post("/signin")
    async def signin_send(request: Request):
        f = await fields(request)
        uid = next((k for k, p in lab.db["people"].items() if p["pw"] and p["email"] == f.get("email", "").lower() and p["pw"] == f.get("password")), None)
        if uid is None:
            return signin_page(request, f, ["That email address and password do not match."], 401)
        sess(request).update(uid=uid, _rotate=True)
        return go(local_path(f.get("next"), "/"))

    @app.post("/signout")
    def signout(request: Request):
        sess(request).clear()
        return go("/")

    def signup_page(request, f, errs=(), code=200):
        return page(request, "Join", f"""<h1>Join Solderpost</h1>{alert(errs)}<form method="post" action="/signup" class="slim" novalidate>{inp("name", "User name", f.get("name", ""), extra='autocomplete="username" maxlength="24"', hint="3 to 24 small letters, digits or underscores.")}{inp("email", "Email address", f.get("email", ""), "email", 'autocomplete="email"')}{inp("password", "Password", "", "password", 'autocomplete="new-password"', "At least 8 characters.")}<button class="btn">Join</button></form>""", code)

    @app.get("/signup")
    def signup(request: Request):
        return go("/") if me(request) else signup_page(request, {})

    @app.post("/signup")
    async def signup_send(request: Request):
        f, errs, people = await fields(request), [], lab.db["people"]
        name, email = f.get("name", ""), f.get("email", "").lower()
        if not re.fullmatch(r"[a-z0-9_]{3,24}", name):
            errs.append("Choose a user name of 3 to 24 small letters, digits or underscores.")
        elif any(p["name"] == name for p in people.values()):
            errs.append("This user name is taken.")
        if not valid_email(email):
            errs.append("Enter a valid email address.")
        elif any(p["email"] == email for p in people.values()):
            errs.append("There is already an account with this email address.")
        if len(f.get("password", "")) < 8:
            errs.append("The password needs at least 8 characters.")
        if errs:
            return signup_page(request, f, errs, 422)
        uid = max(people) + 1
        people[uid] = dict(id=uid, name=name, email=email, pw=f["password"], role="member", bio="", show_email=False, joined=date.today().isoformat())
        sess(request).update(uid=uid, _rotate=True, flash="Welcome to Solderpost.")
        return go("/")

    return app
