"""A list and the page a row opens must agree. Silence where a person would not be sure."""

import pytest
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from siteveriq.agent import facts as f

from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def test_values_are_read_like_a_person_reads_them():
    for a, b in (("$1,200.00", "1200.00 USD"), ("€1,234", "€1,234.40"), ("3 May 2027", "2027-05-03"), ("Paid", "PAID"), ("Sara M.", "Sara Mostafa"), ("٥٠", "50"), ("-€20.00", "€20.00"), ("مدفوعة", "مدفوعه")):
        assert f.same(a, b) is True, (a, b)
    for a, b in (("$1,200.00", "$1,020.00"), ("€90", "€95"), ("3 May 2027", "2027-05-13"), ("Paid", "Open"), ("مفتوح", "مغلق")):
        assert f.same(a, b) is False, (a, b)
    for a, b in (("2 days ago", "3 May 2027"), ("Paid on 3 May 2027", "Paid"), ("1.2k", "1,180"), ("04/05/2027", "4 May 2027"), ("A-12", "A-13"), ("", "x")):
        assert f.same(a, b) is None, (a, b)


ROWS = [["T-1", "Ann", "Open", "$5.00"], ["T-2", "Bob", "Closed", "$6.00"], ["T-3", "Cem", "Open", "$7.00"], ["T-4", "Dia", "Open", "$8.00"]]


def test_only_clear_differences_count():
    table = {"kind": "table", "headers": ["No", "Owner", "State", "Cost"], "cells": ROWS, "titles": [r[0] for r in ROWS], "links": [f"http://x/t/{i}" for i in range(4)]}
    url, title, row, states = f.rows_of({"collections": [table]})[0]
    assert (url, title) == ("http://x/t/0", "T-1") and states == {"state"}
    assert f.differs(row, states, [["State", "Open"], ["Cost", "$5.00"], ["Owner", "Somebody else"]]) is None  # a name can be written in many ways
    assert f.differs(row, states, [["State", "Closed"]]) == ("State", "Open", "Closed")
    assert f.differs(row, states, [["Cost", "$5.50"]])[0] == "Cost"
    assert f.differs(row, states, [["Cost", "$5.50"], ["Cost", "$5.00"]]) is None  # the page has two costs


def desk(bad: bool) -> FastAPI:
    app = FastAPI()
    tasks = {i: {"title": t, "state": s, "cost": c} for i, (t, s, c) in enumerate((("Paint the gate", "Open", 120), ("Clean the pump", "Done", 75), ("Fix the stairs", "Open", 310), ("Order screws", "Done", 18), ("Check the lift", "Open", 95)), 41)}
    listed = {i: dict(t) for i, t in tasks.items()}

    def html(body: str) -> HTMLResponse:
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>Workshop</title></head><body><nav><a href="/">Tasks</a></nav><main>{body}</main></body></html>')

    @app.get("/")
    def home():
        rows = "".join(f'<tr><td><a href="/tasks/{i}">{t["title"]}</a></td><td>{t["state"]}</td><td>${t["cost"]}.00</td></tr>' for i, t in listed.items())
        return html(f"<h1>Tasks</h1><table><thead><tr><th>Task</th><th>State</th><th>Cost</th></tr></thead><tbody>{rows}</tbody></table>")

    @app.get("/tasks/{i}")
    def one(i: int):
        if i not in tasks:
            return HTMLResponse("<h1>Not found</h1>", 404)
        t = tasks[i]
        cost = t["cost"] + (5 if bad and i == 45 else 0)
        button = f'<form method=post action="/tasks/{i}/done"><button>Mark as done</button></form>' if t["state"] == "Open" else ""
        return html(f'<h1>{t["title"]}</h1><dl><dt>State</dt><dd>{t["state"]}</dd></dl><div><span>Cost</span><strong>${cost}.00</strong></div>{button}')

    @app.post("/tasks/{i}/done")
    def done(i: int):
        tasks[i]["state"] = "Done"
        if not bad:
            listed[i]["state"] = "Done"
        return RedirectResponse(f"/tasks/{i}", 303)
    return app


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_list_that_differs_from_the_page_it_opens(scan, bad):  # noqa: F811
    run, findings, *_ = scan(Scripted(review="not_a_problem"), app=desk(bad), steps=80, seconds=90)
    assert run["status"] == "completed", run["error"]
    found = sorted(x["detail"] for x in findings if x["kind"].startswith("agent_"))
    assert len(found) == (2 if bad else 0), found
    if bad:
        assert any("95.00" in x and "100.00" in x for x in found) and any("State: Open" in x and "Done" in x for x in found)
