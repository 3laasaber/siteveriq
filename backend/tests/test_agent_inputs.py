"""A form that refuses ordinary data says why. The scan reads that, corrects the data and only then judges anything."""

from datetime import date, timedelta
from html import escape

import pytest
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse

from siteveriq.agent import brain
from siteveriq.agent import inputs as i
from siteveriq.agent.actions import synthetic
from siteveriq.agent.model import Reply, fit

from .test_agent_oracles import page
from .test_agent_run import Scripted, scan  # noqa: F401  (scan is a fixture)


def f(name, type_="text", value="", **more):
    return {"role": "field", "tag": "input", "type": type_, "name": name, "field_name": "", "selector": "#" + name, "placeholder": "", "autocomplete": "", "min": "", "max": "",
            "value": value, "options": None, "required": False, **more}


def test_fields_that_say_what_they_take():
    assert synthetic(f("Amount, VAT included (£)"), False) == "12.50"
    assert synthetic(f("المبلغ"), True) == "12.50"
    assert synthetic(f("Reference", placeholder="e.g. AB-1234"), False) == "AB-1234"
    assert synthetic(f("Day", placeholder="DD/MM/YYYY"), False) == i.soon().strftime("%d/%m/%Y")
    assert synthetic(f("Date of birth", "date"), False) == "1990-05-14"
    assert date.fromisoformat(synthetic(f("Visit", "date"), False)) > date.today()
    assert "test" in synthetic(f("Subject"), False)


WEEK_AGO = str(date.today() - timedelta(7))


@pytest.mark.parametrize("field, typed, line, want", [
    (f("Amount"), "IronEye test", "Enter an amount, for example 48.20.", "48.20"),
    (f("Receipt date", "date"), "2030-01-01", "Enter the date on the receipt. It cannot be in the future.", WEEK_AGO),
    (f("Discount %"), "x", "The discount is a whole number from 0 to 100.", "1"),
    (f("Discount %"), "x", "The discount must be between 5 and 60.", "5"),
    (f("Seats"), "many", "Seats must be a whole number.", "1"),
    (f("Seats"), "2", "Seats: at least 4.", "4"),
    (f("Seats"), "9", "You can book at most 6 seats.", "6"),
    (f("Postcode"), "11511", "The postcode has 4 digits.", "1234"),
    (f("Mobile number", type="tel"), "+15550100", "Enter a mobile number of 10 digits that starts with 0.", "0555000000"),
    (f("رقم الجوال", type="tel"), "+15550100", "اكتب رقم جوال من 10 أرقام يبدأ بصفر.", "0555000000"),
    (f("Phone"), "+15550100", "A phone number has 11 digits and starts with 01", "01555000000"),
    (f("Start"), "03/04/2030", "Write the start as DD/MM/YYYY.", i.soon(30).strftime("%d/%m/%Y")),
    (f("المبلغ"), "نص", "اكتب المبلغ، مثال: 75.50", "75.50"),
    (f("تاريخ الشراء", "date"), "2030-01-01", "تاريخ الشراء لا يمكن أن يكون في المستقبل", WEEK_AGO),
])
def test_a_message_becomes_a_value(field, typed, line, want):
    assert i.repair([(field, typed)], [line]) == {field["selector"]: want}


def test_lengths():
    long = i.repair([(f("Reason"), "short")], ["The reason needs at least 40 characters."])["#Reason"]
    assert len(long) >= 40 and long.startswith("short")
    assert i.repair([(f("Code name"), "abcdefghij")], ["Code name: up to 6 characters."]) == {"#Code name": "abcdef"}


def test_a_message_is_for_the_field_it_names():
    values = [(f("Unit price, line 1"), "x"), (f("Unit price, line 2"), "x"), (f("Supplier"), "x")]
    assert i.repair(values, ["Line 2 needs a price above zero."]) == {"#Unit price, line 2": "12.50"}
    assert i.repair(values, ["Something is wrong."]) == {} and i.repair(values, ["Enter a number."]) == {}  # which one? nobody knows


def test_what_a_model_may_propose():
    ok = i.allowed
    assert ok(f("Rows", tag="textarea"), "04/03/2026,Shop,Tools,12.00") and ok(f("Email", "email"), "a@example.test")
    assert ok(f("Email", "email"), "info@gmail.com") is None and ok(f("Note"), "write to ceo@company.com") is None
    assert ok(f("Site"), "https://real-site.com/x") is None and ok(f("Note"), "<script>x</script>") is None
    assert ok(f("Password", "password"), "abc") is None and ok(f("Card number"), "4111111111111111") is None and ok(f("Phone", "tel"), "+1 202 456 1414") is None
    assert ok(f("Day", "date"), "tomorrow") is None and ok(f("Count", "number"), "many") is None
    select = f("Type", role="select", options=[{"value": "", "text": "Choose"}, {"value": "7", "text": "Tools"}])
    assert ok(select, "tools") == "7" and ok(select, "Boats") is None


def test_dates_are_kept_as_a_distance():
    day = str(date.today() + timedelta(9))
    assert i.store(f("d", "date"), day) == {"days": 9} and i.restore({"days": 9}) == day and i.restore(i.store(f("a"), "5")) == "5"


def ledger(log: list, bad: bool) -> FastAPI:
    """Two forms with rules of their own. The faulty one takes an amount below zero, and fails on 1,200.50."""
    app = FastAPI()

    def html(body: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(f'<!doctype html><html lang=en><head><title>Ledger</title></head><body><nav><a href="/">Costs</a> <a href="/import">Import</a></nav><main>{body}</main></body></html>', status)

    def form(said: str = "", status: int = 200) -> HTMLResponse:
        return html(f"""<h1>Add a cost</h1>{said and f'<ul role=alert>{said}</ul>'}<form method=post action="/"><label>Shop <input name=shop></label>
          <label>Day of the receipt <input type=date name=day></label><label>Amount (£) <input name=amount></label><button>Add cost</button></form>""", status)

    @app.get("/")
    def home():
        return form()

    @app.post("/")
    def add(shop: str = Form(""), day: str = Form(""), amount: str = Form("")):
        said = []
        if not day or day > str(date.today()):
            said.append("Enter the day of the receipt. It cannot be in the future.")
        try:
            n = float(amount)
        except ValueError:
            n = None
        if n is None or (n <= 0 and not bad) or n < 5 and n > 0:
            said.append("Amount: at least 20, without letters.")
        log.append(("cost", day, amount, not said))
        return form("".join(f"<li>{x}</li>" for x in said), 422) if said else html(f"<h1>Added</h1><p role=status>{escape(shop)} for £{n:.2f} was added</p>")

    @app.get("/import")
    def rows():
        return html('<h1>Import</h1><p>Two columns: code; count</p><form method=post action="/import"><label>Rows <textarea name=rows></textarea></label><button>Check rows</button></form>')

    @app.post("/import")
    def check(rows: str = Form("")):
        good = all(len(x.split(";")) == 2 for x in rows.splitlines())
        log.append(("rows", "", rows, good))
        return html("<h1>Rows are fine</h1><p role=status>1 row was read</p>") if good else html('<h1>Import</h1><p role=alert>Row 1 has 1 column</p><form method=post action="/import"><label>Rows <textarea name=rows></textarea></label><button>Check rows</button></form>', 422)
    return app


class Helpful(Scripted):
    def ask(self, system, text, schema, image=None, max_tokens=0):
        if schema is brain.FORM:
            self.seen.append(text)
            return Reply(fit({"values": [{"field": 1, "value": "A1;3"}]}, schema), 10, 5, 0.0, 0.01)
        return super().ask(system, text, schema, image, max_tokens)


@pytest.mark.browser
@pytest.mark.parametrize("bad", [True, False])
def test_a_refused_form_is_corrected_before_anything_is_judged(scan, bad):  # noqa: F811
    log: list = []
    model = Helpful()
    run, findings, _, _, ctx = scan(model, app=ledger(log, bad), steps=60, seconds=90)
    assert run["status"] == "completed", run["error"]
    assert any(ok for kind, *_, ok in log if kind == "cost"), log  # corrected from the words of the page
    assert ("rows", "", "A1;3", True) in log  # and the other one by the model
    assert sum("was filled in with invented data" in x for x in model.seen) == 1
    assert {x["kind"] for x in findings if x["kind"].startswith("agent_")} == ({"agent_invalid_accepted"} if bad else set())


@pytest.mark.browser
def test_the_next_scan_knows_the_form(scan):  # noqa: F811
    log: list = []
    model = Helpful(review="not_a_problem")
    run, *_ = scan(model, app=ledger(log, False), steps=60, seconds=90, then=False)
    assert run["status"] == "completed", run["error"]
    assert sum("was filled in with invented data" in x for x in model.seen) == 1  # asked in the first scan only
