"""What counts as an entry of a list, in the real browser, and a list of one's own that takes out the wrong entry."""
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq.agent.oracles import main_list
from siteveriq.worker_client import WorkerProcess

from .conftest import _free_port
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)

FORM = '<form><div class=f><label for=a>Title or author</label><input id=a value=Oven></div><div class=f><label for=b>Subject</label><select id=b><option>All subjects<option>Novels</select></div><div class=f><label for=c>Year from</label><input id=c></div><button>Search</button></form>'
CLASS = "<li><p>07:00 to 07:45</p><h3><a href=/c/{0}>{1}</a></h3><p>{2} with Ruben</p></li>"
DAY = "<section class=day><h2>{0}</h2><ul class=slots>{1}</ul></section>"
PLAN = "<div class=plan><h3>{0}</h3><p>€{1} every month, and you can stop at any time</p><ul><li>Gym floor, day and night</li><li>{2} classes a month</li></ul><a href=/join>Choose {0}</a></div>"
PAGES = {
    "nothing-found": FORM + "<p>Nothing fits.</p>",
    "found": FORM + "<ul><li><h3><a href=/t/1>Bread Again</a></h3><p>Ines Marchetti</p></li><li><h3><a href=/t/2>Low Water</a></h3><p>Cato Finch</p></li></ul>",
    "tables": "".join(f"<section class=box><h2>{n}</h2><table><tr><th>Day<th>Hours</tr>" + "".join(f"<tr><td>{d}<td>9:00 to {h}:00</tr>" for d in ("Monday", "Tuesday", "Friday")) + "</table></section>" for n, h in (("Harbour", 17), ("Station", 19))),
    "days": "<div>" + DAY.format("Monday 4 January", CLASS.format(1, "Hill Ride", "Cycling") + CLASS.format(2, "Slow Flow", "Yoga")) + DAY.format("Tuesday 5 January", CLASS.format(3, "Bag Work", "Boxing")) + "</div>",
    "plans": "<div>" + PLAN.format("Basic", 29, 4) + PLAN.format("Plus", 47, 30) + "</div>",
    "quantities": "<ul><li><a href=/p/1>Lamp</a> €20 <input aria-label='Quantity of Lamp' value=1></li><li><a href=/p/2>Chair</a> €45 <input aria-label='Quantity of Chair' value=2></li></ul>",
}


@pytest.fixture(scope="module")
def look(tmp_path_factory):
    app = FastAPI()
    app.get("/{name}")(lambda name: HTMLResponse(f"<!doctype html><html lang=en><title>{name}</title><h1>{name}</h1>{PAGES.get(name, '')}"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    w, base = WorkerProcess(), f"http://127.0.0.1:{port}"
    w.call({"cmd": "init", "config": {"origin": base, "host_resolver_rules": "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "artifact_dir": str(tmp_path_factory.mktemp("lists")), "agent": True}}, 30)

    def go(name):
        assert w.call({"cmd": "act", "op": "goto", "value": f"{base}/{name}"}, 30)["ok"]
        return w.call({"cmd": "agent_observe"}, 30)["observation"]
    yield go
    w.close()
    server.should_exit = True


@pytest.mark.browser
@pytest.mark.parametrize("name, titles", [
    ("nothing-found", None),  # three fields with their labels are a form, not three results
    ("found", ["Bread Again", "Low Water"]),
    ("tables", ["Monday 9:00 to 17:00", "Tuesday 9:00 to 17:00", "Friday 9:00 to 17:00"]),  # one of the two tables, not a list of two sections
    ("days", ["Hill Ride", "Slow Flow", "Bag Work"]),  # the classes of every day, not two days
    ("plans", ["Basic", "Plus"]),  # what a plan includes is no list of entries
    ("quantities", ["Lamp", "Chair"]),
])
def test_what_an_entry_is(look, name, titles):
    lst = main_list(look(name))
    assert (lst and lst["titles"]) == titles, lst


def shelf(bad: bool) -> FastAPI:
    app, titles = FastAPI(), {1: "Bread Again", 2: "Low Water", 3: "Moss and Stone", 4: "The Kite Maker"}
    html = lambda title, body: HTMLResponse(f"<!doctype html><html lang=en><head><title>{title}</title><meta name=viewport content='width=device-width'></head><body><nav><a href=/>Books</a> <a href=/shelf>My shelf</a></nav><main><h1>{title}</h1>{body}</main></body></html>")  # noqa: E731
    out = "all.splice(i,1)" if bad else "all.splice(all.length-1-i,1)"
    script = "<script>const read=()=>JSON.parse(localStorage.getItem('s')||'[]'),write=x=>localStorage.setItem('s',JSON.stringify(x));"

    @app.get("/")
    def home():
        return html("Books", "<ul>" + "".join(f"<li><a href=/book/{n}>{t}</a>, a book of {n}00 pages</li>" for n, t in titles.items()) + "</ul>")

    @app.get("/book/{n}")
    def book(n: int):
        if n not in titles:
            return HTMLResponse("<h1>Not found</h1>", 404)
        return html(titles[n], f"<p>A book of {n}00 pages.</p><button type=button id=a>Add to my shelf</button>{script}const has=()=>{{if(read().includes('{titles[n]}')){{a.textContent='On my shelf';a.disabled=true}}}};a.onclick=()=>{{write([...read(),'{titles[n]}']);has()}};has()</script>")

    @app.get("/shelf")
    def mine():
        return html("My shelf", f"""<p id=n role=status></p><ul id=u></ul>{script}const draw=()=>{{const list=read().reverse();n.textContent=list.length?list.length+' books, the newest first':'Your shelf is empty.';
          u.replaceChildren(...list.map((t,i)=>{{const li=document.createElement('li'),h=document.createElement('a'),b=document.createElement('button');h.href='/';h.textContent=t;b.type='button';b.textContent='Remove';
          b.setAttribute('aria-label','Remove '+t);b.onclick=()=>{{const all=read();{out};write(all);draw()}};li.append(h,b);return li}}))}};draw()</script>""")
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_list_of_ones_own(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=shelf(bad), steps=60, seconds=150)
    assert run["status"] == "completed", run["error"]
    mine = [(x["kind"], x["params"]) for x in findings if x["kind"].startswith("agent_")]
    assert [k for k, _ in mine] == (["agent_removed_other"] if bad else []), mine
