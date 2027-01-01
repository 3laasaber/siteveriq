"""Correct pages that looked wrong. Every case here was a false alarm on a site that the scan had not seen before."""

import pytest

from siteveriq.agent import oracles as o
from siteveriq.agent.actions import options
from siteveriq.scope import Target

from .test_agent_inputs import f
from .test_agent_oracles import kinds, page
from .test_agent_records import table


def cards(*items):
    return {"kind": "list", "count": len(items), "items": [" ".join(i) for i in items], "parts": [list(i) for i in items], "titles": [i[0] for i in items], "headers": [], "cells": [],
            "links": [None] * len(items), "selector": "ul"}


def filtered(chosen, names, before, after):
    return kinds(o.check_filter(chosen, names, page(collections=[before]), page(text="\n".join(after["items"]), collections=[after]))[0])


def test_a_state_that_contains_another_state():
    names, heads = ["All", "Part received", "Received", "Ordered"], ("No", "Supplier", "Status")
    rows = [["P-1", "Mill", "Received"], ["P-2", "Dale", "Part received"], ["P-3", "Hill", "Ordered"], ["P-4", "Mill", "Received"]]
    look = lambda *keep: filtered("Received", names, table(rows, heads=heads), table([rows[i] for i in keep], heads=heads))  # noqa: E731
    assert look(0, 3) == [] and look(0) == ["agent_filter_drops"] and look(0, 1, 3) == ["agent_filter_wrong"]


def test_a_category_in_the_name_of_a_company():
    names = ["Any", "Engineering", "Office", "Care"]
    jobs = [("Welder", "Ferrow Engineering", "Engineering"), ("Purchasing officer", "Ferrow Engineering", "Office"), ("Nurse", "Lindholm", "Care")]
    assert filtered("Engineering", names, cards(*jobs), cards(jobs[0])) == []
    assert filtered("Office", names, cards(*jobs), cards(jobs[0], jobs[1])) == ["agent_filter_wrong"]
    assert filtered("Office", names, cards(*jobs), cards(jobs[2])) == ["agent_filter_wrong", "agent_filter_drops"]


def test_a_choice_that_changes_something_is_no_filter():
    def el(name, role="field", type_="", **more):
        return f(name, type_, role=role, group=1, nav=False, disabled=False, checked=None, href=None, submit=role == "button", asks=False, current=None, **more)
    stage = lambda posts: options(page(elements=[el("Stage", "select", posts=posts, options=[{"text": "New", "value": "1"}, {"text": "Interview", "value": "2"}]), el("Move", "button", "submit", posts=posts)],  # noqa: E731
                                       collections=[cards(("Applied", "New"), ("Called", "New"))]), Target("http://x/a", "http", "x", 80, (), True), True)
    assert "filter" in [x["type"] for x in stage(False)] and "filter" not in [x["type"] for x in stage(True)]


def test_the_last_step_is_not_the_state():
    steps = ["Order Q-1", "1", "Received", "2", "Packed", "3", "On the way", "4", "Delivered", "Cancel this order"]
    assert o.finished({"lines": steps}) is None and o.finished({"lines": ["الطلب", "تم الاستلام", "قيد التجهيز", "في الطريق", "مكتمل"]}) is None
    assert o.finished({"lines": ["Order Q-1", "Status: delivered", "Cancel this order"]}) and o.finished({"lines": ["الطلب", "مكتمل", "إلغاء الطلب"]})


def test_an_arabic_page_that_says_it_is_english():
    text = "هذه صفحة تسجيل الدخول إلى حسابك في المتجر ويمكنك منها متابعة طلباتك السابقة وتعديل بياناتك الشخصية وعناوين التوصيل"
    before, after = page(text=text, lang="en"), page(text=text + "\nالبريد الإلكتروني أو كلمة المرور غير صحيحة", lang="en")
    assert o.check_language(before, after) == [] and kinds(o.check_declared(after)) == ["agent_lang_wrong"]
    assert o.check_declared(page(text=text, lang="ar")) == [] and o.check_declared(page(text="Short", lang="ar")) == []


def test_a_number_that_was_typed_and_not_taken():
    basket = table([["Bowl", "£49.00", "-3", "£147.00"]], heads=("Item", "Price", "Quantity", "Total"))
    assert o.check_lines(page(collections=[basket])) == []
    basket["cells"][0][2] = "4"
    assert kinds(o.check_lines(page(collections=[basket]))) == ["agent_sum_wrong"]


def test_what_a_tile_counts():
    tile = lambda name, after: kinds(o.check_tile(name, page(text=name.replace(" 7", "\n7").replace(" 0", "\n0")), {**after, "url": "http://x/stock?low=1"}))  # noqa: E731
    rows = [[f"S-{i}", "Screws 4 - 6 mm, box of 200", "3"] for i in range(7)]
    stock = page(text="\n".join(" ".join(r) for r in rows), collections=[table(rows, heads=("No", "Name", "Left"))])
    stock["lines"] += ["Screws 4 - 6 mm, box of 200"]
    assert tile("Running low 7", stock) == []
    assert tile("Approved 0", page(text="0 orders\nNo order matches these filters", collections=[cards(("Help",), ("Contact",))])) == []
    stock["collections"][0]["count"] = 6
    assert tile("Running low 7", stock) == ["agent_tile_wrong"]


@pytest.mark.parametrize("still_the_list", [True, False])
def test_a_page_that_has_not_changed_yet(still_the_list):
    row = "PO-3112 | 27 Dec 2026"
    seen = page(text="Today 29 Dec 2026\nPO-3112 27 Dec", collections=[{**table([["PO-3112", "27 Dec 2026"]]), "items": [row if still_the_list else "Bolts | 3"]}])
    assert kinds(o.check_detail(row.replace("27", "26") if not still_the_list else row, "PO-3112", seen)) == ([] if still_the_list else ["agent_detail_differs"])


def test_the_steps_of_an_order_in_words_of_the_site_itself():
    steps = ["تم استلام الطلب", "قيد التحضير", "في الطريق", "مكتمل"]
    road = {"kind": "list", "count": 4, "items": steps}
    assert o.finished({"lines": ["الطلب", *steps, "إلغاء الطلب"], "collections": [road]}) is None
    assert o.finished({"lines": ["Baking", "Cooling", "Completed"], "collections": [{"kind": "list", "count": 3, "items": ["Baking", "Cooling", "Completed"]}]}) is None
    facts = {"kind": "list", "count": 3, "items": ["Order 17", "Completed", "3 May 2027"]}  # a list of facts is no road
    assert o.finished({"lines": facts["items"], "collections": [facts]})


@pytest.mark.parametrize("extra", ["Garlic sauce +AED 4.00", "صلصة الثوم +4.00 درهم", "Extra bread + $2"])
def test_a_price_that_depends_on_what_was_chosen(extra):
    assert o.check_detail("Shish tawook Grilled vegetables AED 49.00", "Shish tawook", page(text=f"Shish tawook AED 46.00\n{extra}")) == []
    # A telephone number is no surcharge.
    assert kinds(o.check_detail("Shish tawook AED 49.00", "Shish tawook", page(text="Shish tawook AED 46.00\nCall +971 4 555 0100"))) == ["agent_detail_differs"]


@pytest.mark.browser
def test_a_short_last_step_stays_in_the_list():
    """ "مكتمل" has five letters. Left out of its list, it looked like the state of the order."""
    from playwright.sync_api import sync_playwright

    from siteveriq.worker.agent_ops import AGENT_OBSERVE_JS
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content("<main><h1>الطلب</h1><ol><li class=done>تم استلام الطلب</li><li>قيد التحضير</li><li>جاهز للاستلام</li><li>مكتمل</li></ol><button>إلغاء الطلب</button></main>")
        steps = page.evaluate(AGENT_OBSERVE_JS)
        page.set_content("<main><h1>الطلب</h1><p>مكتمل</p><button>إلغاء الطلب</button></main>")
        state = page.evaluate(AGENT_OBSERVE_JS)
        browser.close()
    assert "مكتمل" in steps["collections"][0]["items"] and o.finished(steps) is None and o.finished(state) == "مكتمل"


# ---------- the third unseen set ----------
@pytest.mark.parametrize("line,no", [("Enter a price of at least 1,000 riyals.", True), ("اكتب سعرًا من 1,000 ريال على الأقل.", True), ("The price was saved.", False), ("Riverside villa", False)])
def test_a_refusal_that_only_says_what_to_enter(line, no):
    before, after = page(text="Price"), page(text=f"Price\n{line}")
    assert o.refused(before | {"url": "http://x/edit"}, after | {"url": "http://x/edit"}, {"requests": []}) is no


def test_an_instruction_beside_a_confirmation_or_on_another_page_is_no_refusal():
    before = page(text="Price") | {"url": "http://x/edit"}
    assert not o.refused(before, page(text="Price\nThe price was saved.\nEnter another price here") | {"url": "http://x/edit"}, {"requests": []})
    assert not o.refused(before, page(text="Choose a time for the visit") | {"url": "http://x/next"}, {"requests": []})


def test_titles_are_filed_without_their_article():
    by = lambda *titles: kinds(o.check_sort("By title", page(titles))[0])  # noqa: E731
    assert by("A Bridge of Salt", "The Clock Under the Hill", "Counting the Tides") == [] and by("The Alder", "The Birch", "The Cedar") == []
    assert by("The Clock", "Bridge", "Tides") == ["agent_sort_wrong"]


def test_a_search_covers_only_what_its_label_names():
    lst = table([["4813", "Loud noise", "Samira", "Mixer M1"], ["4814", "Leak", "Jory", "Kettle"]], heads=("Number", "Subject", "Customer", "Product"))
    assert o.not_searched("Number, subject or customer", "Mixer", lst) and not o.not_searched("Number, subject or customer", "noise", lst)
    both = table([["4810", "Recipe book", "Nadja Crewe, Oven O7"], ["4811", "Oven door", "Osman, Oven O7"]], heads=("Number", "Subject", "Customer"))
    found = {**both, "titles": both["titles"][1:]}
    assert o.not_searched("Number, subject or customer", "Oven", both, found) and not o.not_searched("Number, subject or customer", "Nadja", both, {**both, "titles": []})
    assert not o.not_searched("Search", "Mixer", lst) and not o.not_searched("Number, subject or product", "Mixer", lst)


def test_two_dates_that_mean_different_things():
    differs = lambda row, text: kinds(o.check_detail(row, "Mending Day", page(text=text)))  # noqa: E731
    assert differs("Mending Day | 21 December 2026 | Waiting", "Mending Day\nOn loan, due back 14 January 2027") == []
    assert differs("Mending Day | due 21 December 2026", "Mending Day\nDue back 14 January 2027") == ["agent_detail_differs"]
    assert differs("Mending Day | 21 December 2026", "Mending Day\nReserved on 14 January 2027") == ["agent_detail_differs"]


def test_a_price_is_changed_a_little_and_not_replaced():
    from siteveriq.agent.actions import good_values
    price = f("Price in riyals", "text", value="865000", role="field", group=1, nav=False, disabled=False)
    assert [v for _, v in good_values(page(elements=[price]), 1)] == ["865001"]
