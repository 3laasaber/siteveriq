"""Laws that hold on any site: the same choice gives the same result, two conditions show no more than one, a condition works on every page of a
list, and the switch of the language stays on the page. Two sites with the same pages and words, one of them without the faults."""

import pytest
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq.agent import laws

from .test_agent_inputs import f
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def test_values_to_change_and_change_back():
    number = f("Tickets", "number", value="1", min="0", max="9")
    assert [v for _, v in laws.ways(number, [number])] == ["1", "3", "2"]
    assert laws.ways(f("Tickets", "number", value=""), []) == [] == laws.ways(f("Name", value="Ines"), [])


def test_the_start_page_in_each_language():
    assert all(laws.is_home(x) for x in ("/", "", "/en", "/ar/", "/en-GB")) and not any(laws.is_home(x) for x in ("/me", "/en/me", "/tours"))


def test_two_conditions():
    table = lambda *items, more=(): {"collections": [{"kind": "table", "count": len(items), "headers": ["Name"], "items": list(items), "cells": [[i] for i in items]}], "elements": list(more)}  # noqa: E731
    assert laws.more_with_both(table("a", "b"), table("b"), ("x", "y")) == [] == laws.more_with_both(table("a", "b"), table("c", "d"), ("x", "y"))
    got, = laws.more_with_both(table("a"), table("a", "b", "c"), ("x", "y"))
    assert got["kind"] == "agent_filter_widens" and (got["params"]["one"], got["params"]["both"], got["params"]["extra"]) == (1, 3, "b")


def museum(bad: bool) -> FastAPI:
    app = FastAPI()
    THINGS = [(f"{w} {n}", p, c) for n, (w, p, c) in enumerate([("Jar", "Bronze", "Clay"), ("Bowl", "Iron", "Clay"), ("Ring", "Iron", "Gold"), ("Coin", "Iron", "Silver"), ("Mask", "Late", "Gold"), ("Cup", "Late", "Clay"),
                                                                ("Lamp", "Iron", "Clay"), ("Knife", "Iron", "Iron"), ("Pin", "Bronze", "Gold"), ("Plate", "Late", "Silver"), ("Seal", "Iron", "Clay"), ("Comb", "Late", "Bone"),
                                                                ("Nail", "Iron", "Iron"), ("Bead", "Late", "Glass")], 1)]

    def html(title: str, body: str, path: str, ar: bool = False) -> HTMLResponse:
        pre = "/ar" if ar else ""
        names = ("البداية", "المجموعة", "الرسائل", "التذاكر") if ar else ("Start", "Collection", "Letters", "Tickets")
        nav = "".join(f'<li><a href="{pre}{u}">{n}</a></li>' for u, n in zip(("/", "/collection", "/letters", "/tickets"), names, strict=True))
        other = ("/" if ar else "/ar/") if bad else (path if ar else f"/ar{path}")
        return HTMLResponse(f'<!doctype html><html lang={"ar dir=rtl" if ar else "en"}><head><title>{title}</title><meta name=viewport content="width=device-width"></head><body><nav><ul>{nav}'
                            f'<li><a href="{other}">{"English" if ar else "العربية"}</a></li></ul></nav><main><h1>{title}</h1>{body}</main></body></html>')

    @app.get("/")
    def home():
        return html("The little museum", "<p>Old things from the valley.</p>", "/")

    @app.get("/ar/")
    def home_ar():
        return html("المتحف الصغير", "<p>أشياء قديمة من الوادي.</p>", "/", True)

    def collection(ar: bool, period: str, made: str, page: int):
        keep = lambda t: (period in ("", t[1]) and made in ("", t[2])) if not bad or not (period and made) else period == t[1] or made == t[2]  # noqa: E731
        rows = [t for t in THINGS if keep(t)]
        last = max(1, -(-len(rows) // 5))
        page = min(page, last)
        here = rows[(page - 1) * 5: page * 5]
        sel = lambda name, label, now, all_: f'<label>{label} <select name={name}><option value="">{"الكل" if ar else "All"}</option>' + "".join(f'<option{" selected" if x == now else ""}>{x}</option>' for x in all_) + "</select></label> "  # noqa: E731
        form = (f'<form method=get><p>{sel("period", "العصر" if ar else "Period", period, ("Bronze", "Iron", "Late"))}{sel("made", "المادة" if ar else "Made of", made, ("Clay", "Gold", "Silver", "Iron", "Bone", "Glass"))}'
                f'<button>{"اعرض" if ar else "Show"}</button></p></form>')
        table = ("<table><thead><tr><th>Name</th></tr></thead><tbody>" + "".join(f"<tr><td>{a}</td></tr>" for a, _, _ in here) + "</tbody></table>" if here
                 else f'<p>{"لا توجد أشياء هنا." if ar else "There are no objects here."}</p>')
        turn = f'<p><a href="?period={period}&made={made}&page={page + 1}">{"التالي" if ar else "Next"}</a></p>' if page < last else ""
        return html("المجموعة" if ar else "Collection", form + table + turn, "/collection", ar)

    @app.get("/collection")
    def en(period: str = "", made: str = "", page: int = 1):
        return collection(False, period, made, page)

    @app.get("/ar/collection")
    def arabic(period: str = "", made: str = "", page: int = 1):
        return collection(True, period, made, page)

    LETTERS = [(f"Letter {n} to the brother", "1840" if n in (3, 9) else "1841") for n in range(1, 13)]

    def letters(ar: bool, year: str, page: int):
        rows = [t for t, y in LETTERS if year in ("", y)]
        last = -(-len(rows) // 5)
        page = page if bad else min(page, last)
        keep = f"<input type=hidden name=page value={page}>" if bad else ""
        opts = "".join(f'<option{" selected" if y == year else ""}>{y}</option>' for y in ("1840", "1841"))
        form = (f'<form method=get><p><label>{"السنة" if ar else "Year"} <select name=year><option value="">{"الكل" if ar else "All"}</option>{opts}</select></label> {keep}<button>{"اعرض" if ar else "Show"}</button></p></form>')
        here = rows[(page - 1) * 5: page * 5]
        body = "<ul>" + "".join(f"<li><h2>{t}</h2><p>Two sheets</p></li>" for t in here) + "</ul>" if here else f'<p>{"لا توجد رسائل هنا." if ar else "There are no letters here."}</p>'
        turn = f'<p><a href="?year={year}&page={page + 1}">{"التالي" if ar else "Next"}</a></p>' if page < last else ""
        return html("الرسائل" if ar else "Letters", form + body + turn, "/letters", ar)

    @app.get("/letters")
    def letters_en(year: str = "", page: int = 1):
        return letters(False, year, page)

    @app.get("/ar/letters")
    def letters_ar(year: str = "", page: int = 1):
        return letters(True, year, page)

    def tickets(ar: bool):
        total = "if(x>top)top=x;x=top;" if bad else ""
        return html("التذاكر" if ar else "Tickets", f"""<form method=get action="#"><p><label>{"كبار" if ar else "Adults"} <input type=number id=a value=1 min=0 max=9></label></p>
          <p><label>{"أطفال" if ar else "Children"} <input type=number id=c value=0 min=0 max=9></label></p></form><p id=out></p>
          <script>let top_=0;const a=document.getElementById('a'),c=document.getElementById('c'),o=document.getElementById('out');
          const go=()=>{{let top=top_,x=a.value*40+c.value*15;{total}top_=top;o.textContent='{"المجموع" if ar else "Total"}: €'+x+'.00'}};for(const e of [a,c])e.addEventListener('input',go);go();</script>""", "/tickets", ar)

    @app.get("/tickets")
    def tickets_en():
        return tickets(False)

    @app.get("/ar/tickets")
    def tickets_ar():
        return tickets(True)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_site_compared_with_itself(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(), app=museum(bad), steps=300, seconds=400)
    assert run["status"] == "completed", run["error"]
    mine = [x for x in findings if x["kind"].startswith("agent_")]
    want = {"agent_way_matters", "agent_filter_widens", "agent_filter_page", "agent_language_home"}
    assert {x["kind"] for x in mine} == (want if bad else set()), [(x["kind"], x["params"]) for x in mine]

