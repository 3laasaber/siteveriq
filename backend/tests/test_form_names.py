"""A field called "children" or "id" hides the property of the form with that name. Booking forms have such fields."""

from pathlib import Path

import pytest

import siteveriq.worker as worker

NAMES = ["children", "id", "action", "method", "name", "title", "elements", "length", "target"]
PAGE = "<!doctype html><html lang=en><title>Booking</title><main><h1>Book a room</h1><form action='/book' method='post'>" + "".join(
    f"<div><label>{n} <input name='{n}'></label></div><p>About {n}</p>" for n in NAMES) + "<button>Book</button></form></main></html>"


@pytest.mark.browser
def test_every_script_reads_a_form_with_such_fields():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            pg = browser.new_page()
            pg.route("**/*", lambda r: r.fulfill(body=PAGE, content_type="text/html"))
            pg.goto("http://booking.test/")
            read = lambda name, arg=None: pg.evaluate((Path(worker.__file__).parent / name).read_text(encoding="utf-8"), arg)  # noqa: E731
            seen = read("agent_observe.js")
            fields = [e for e in seen["elements"] if e["role"] == "field"]
            assert [e["field_name"] for e in fields] == NAMES and all(e["posts"] for e in fields)
            for e in fields:  # the address of a control leads back to it
                assert pg.locator(e["selector"]).get_attribute("name") == e["field_name"]
            old = read("observe.js")
            assert old["forms"][0]["action"] == "http://booking.test/book" and len(old["forms"][0]["fields"]) >= len(NAMES)
            read("audit.js", {"mobile": False})
            read("keyboard.js")
        finally:
            browser.close()
