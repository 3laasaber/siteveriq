"""Where a problem is: found by the words that are wrong, or by the control that was used, with a picture taken then."""

import pytest

from siteveriq.worker.main import LOCATE_JS

pytestmark = pytest.mark.browser

PAGE = """<!doctype html><meta charset=utf-8><style>body{margin:0;font:16px sans-serif}.gap{height:1400px}</style>
<table><tr><td>Rice bowl</td><td>98.00</td></tr><tr><td>Soup</td><td>98.00</td></tr></table>
<ul><li id=a><b>Night baker</b> <span>Brindle and Moss Bakery</span></li><li>Day baker</li></ul>
<p style="display:none">Hidden words here</p><form><input name=q></form><div class=gap></div><form id=two><input name=mail></form><p id=end>المجموع ٩٥٫٠٠ جنيه</p>"""


@pytest.fixture(scope="module")
def page():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1000, "height": 600})
        pg.set_content(PAGE)
        yield pg
        b.close()


def one(page, **target):
    return page.evaluate(LOCATE_JS, [target])[0]


def test_words_split_over_several_elements_are_found(page):
    got = one(page, text="Night baker | Brindle and Moss Bakery")
    li = page.locator("#a").bounding_box()
    assert got["inView"] and got["box"]["y"] * 600 == pytest.approx(li["y"], abs=1)


def test_words_shown_twice_need_a_neighbour(page):
    assert one(page, text="98.00") is None
    got = one(page, text="98.00", near="Soup")
    assert got["box"]["y"] * 600 == pytest.approx(page.locator("td").nth(3).bounding_box()["y"], abs=1)


def test_hidden_missing_and_too_short_words_have_no_place(page):
    assert [one(page, text=t) for t in ("Hidden words here", "nowhere to be seen", "9")] == [None, None, None]


def test_arabic_words_and_forms_below_the_fold(page):
    for got in (one(page, text="المجموع ٩٥٫٠٠"), one(page, form=1)):
        assert got["top"] > 600 and not got["inView"]
