"""Faults of an application behind a sign-in, whose pages a script swaps: found with no word from a model, and none of
them reported once the application is right."""

import pytest
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from siteveriq.agent.runner import Account

from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

SCRIPT = """
const bad = BAD, main = document.querySelector('main'), say = (t) => { document.getElementById('say').textContent = t; };
const pages = {
  '/app/board': () => `<h1>Board</h1><h2>To do</h2><span>${bad ? 3 : 2}</span><ul id=todo></ul><h2>Done</h2><span>2</span><ul id=done></ul>`,
  '/app/team': () => `<h1>Team</h1><p>Ask someone to join the team by email.</p><form id=ask><label>Email <input name=email type=email></label><button>Send invitation</button></form>
    <a href="/files/people.csv">Export people as CSV</a> <a href="/files/guide.txt">Guide for new members</a>`,
};
async function draw() {
  main.innerHTML = (pages[location.pathname] || pages['/app/board'])();
  if (document.getElementById('todo')) {
    const cards = await (await fetch('/api/cards')).json();
    for (const where of ['todo', 'done']) for (const c of cards.filter((c) => c.where === where)) {
      const li = document.createElement('li');
      li.innerHTML = `<h3><a href="/cards/${c.id}">${c.name}</a></h3><button type=button aria-haspopup=menu aria-label="Actions for ${c.name}">...</button>`;
      li.querySelector('button').onclick = () => {
        const menu = document.createElement('div'); menu.setAttribute('role', 'menu');
        menu.innerHTML = '<div role=menuitem tabindex=0>Move to the other column</div>';
        menu.firstChild.onclick = async () => {
          menu.remove();
          if (!bad) await fetch(`/api/cards/${c.id}/move`, { method: 'POST' });
          document.getElementById(where === 'todo' ? 'done' : 'todo').append(li); say('Card moved');
        };
        li.append(menu);
      };
      document.getElementById(where).append(li);
    }
  }
  const form = document.getElementById('ask');
  if (form) { form.noValidate = true; form.onsubmit = async (e) => { e.preventDefault();
    const r = await fetch('/api/invite', { method: 'POST', body: new FormData(form) });
    say(r.ok || bad ? 'Invitation sent' : 'This address is not valid'); }; }
}
for (const a of document.querySelectorAll('nav a')) a.onclick = (e) => { e.preventDefault(); history.pushState({}, '', a.href); say(''); draw(); };
if (!bad) addEventListener('popstate', draw);
draw();
"""


def application(bad: bool) -> FastAPI:
    app = FastAPI()
    cards = [{"id": i, "name": n, "where": w} for i, (n, w) in enumerate((("Paint the door", "todo"), ("Order the lamps", "todo"), ("Measure the hall", "done"), ("Call the plumber", "done")), 1)]
    live = {"open"}

    def inside(request: Request) -> bool:
        return request.cookies.get("key") in live

    def html(body: str) -> HTMLResponse:
        return HTMLResponse(f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Rooms</title></head><body>{body}</body></html>")

    @app.get("/")
    def home():
        return html('<main><h1>Rooms</h1><p>Plan the work on your house.</p><a href="/login">Sign in</a></main>')

    @app.get("/login")
    def login():
        return html("<main><h1>Sign in</h1><form method=post action=/login><label>User <input name=user></label><label>Password <input name=pw type=password></label><button>Sign in</button></form></main>")

    @app.post("/login")
    def enter(user: str = Form(""), pw: str = Form("")):
        r = RedirectResponse("/app/board" if pw == "lamp-and-door" else "/login", 303)
        if pw == "lamp-and-door":
            live.add("k" + str(len(live)))
            r.set_cookie("key", "k" + str(len(live) - 1), httponly=True, samesite="lax")
        return r

    @app.post("/logout")
    def leave(request: Request):
        if not bad:
            live.discard(request.cookies.get("key"))
        return RedirectResponse("/", 303)

    @app.get("/app/{page}")
    def shell(request: Request, page: str):
        if not inside(request):
            return RedirectResponse("/login", 303)
        return html('<nav><a href="/app/board">Board</a> <a href="/app/team">Team</a></nav><form method=post action=/logout><button>Sign out</button></form>'
                    f'<p id=say role=status></p><main></main><script>{SCRIPT.replace("BAD", str(bad).lower())}</script>')

    @app.get("/cards/{n}")
    def card(request: Request, n: int):
        if not inside(request):
            return RedirectResponse("/login", 303)
        if n > len(cards):
            return PlainTextResponse("Traceback", 500) if bad else HTMLResponse("<!doctype html><html lang=en><title>Not found</title><h1>No such card</h1></html>", 404)
        return html(f"<main><h1>Card {n}</h1><p>{cards[n - 1]['name']}</p></main>")

    @app.get("/api/cards")
    def listed(request: Request):
        return cards if inside(request) else JSONResponse([], 401)

    @app.post("/api/cards/{n}/move")
    def move(n: int):
        c = cards[n - 1]
        c["where"] = "done" if c["where"] == "todo" else "todo"
        return {"ok": True}

    @app.post("/api/invite")
    def invite(email: str = Form("")):
        return {"ok": True} if "@" in email else JSONResponse({"error": "invalid"}, 422)

    @app.get("/files/{name}")
    def files(request: Request, name: str):
        if name == "people.csv":
            if not bad and not inside(request):
                return RedirectResponse("/login", 303)
            company = "Lamps, Ltd" if bad else '"Lamps, Ltd"'
            return PlainTextResponse(f"id,name,company\n1,Test One,Halls\n2,Test Two,{company}\n3,Test Three,Doors\n4,Test Four,Paint\n", media_type="text/csv")
        return PlainTextResponse("Not here", 404) if bad else PlainTextResponse("Welcome. Start with the board.")

    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_an_application_behind_a_sign_in(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(review="not_a_problem"), app=application(bad), accounts=[Account("member", "test", "lamp-and-door")], steps=120, seconds=200)
    assert run["status"] == "completed", run["error"]
    found = {f["kind"] for f in findings if f["kind"].startswith(("agent_", "http_5", "http_4"))}
    assert found == ({"agent_back_broken", "agent_badge_wrong", "agent_logout", "agent_false_success", "agent_undone", "agent_file_open", "agent_file_broken", "agent_table_file", "http_5xx"} if bad else set())
