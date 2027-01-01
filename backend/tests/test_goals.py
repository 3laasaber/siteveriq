"""A goal is reached when the page is in the state that the goal names. Half of these pages only sound like it."""

import pytest

from siteveriq.agent import goals
from siteveriq.agent.journey import Move
from tests.test_agent_run import scan  # noqa: F401
from tests.test_journey import Reader, buyer, lamp_shop


def el(name="", role="button", value=None, type_="", selector="#x", **more) -> dict:
    return {"name": name, "role": role, "value": value, "type": type_, "selector": selector, "group": 0, "nav": False, "field_name": "", "placeholder": "", "autocomplete": "", "hint": "", "entry": "", **more}


def page(*lines, url="http://a/", head=None, elements=(), items=None, table=None) -> dict:
    lists = []
    if items is not None:
        lists = [{"kind": "list", "selector": "ul", "count": len(items), "items": items, "titles": items, "headers": [], "footer": False}] if items else []
    if table:
        lists = [{"kind": "table", "selector": "table", "count": len(table) - 1, "headers": table[0], "cells": table[1:], "items": [" | ".join(r) for r in table[1:]], "titles": [r[0] for r in table[1:]], "footer": False}]
    lines = [*([head] if head else []), *lines, *(items or []), *(" ".join(r) for r in (table or []))]
    return {"url": url, "title": head or "", "headings": [head] if head else [], "lines": lines, "text": " ".join(lines), "elements": list(elements), "messages": [], "invalid": [],
            "collections": lists, "modal": None, "signals": {"main_status": 200}}


def step(before, after, op="click", name="", value="", sent=None, **more) -> dict:
    return {"before": before, "after": after, "move": Move(op, el(name, **more) if name else None, value), "act": {"ok": True, "requests": [{"method": "POST", "status": sent}] if sent else []}}


HOME = page("Lamps", head="Lamps")
LAMP = page("€40", url="http://a/lamp", head="Desk lamp")
HEADS = ["Item", "Price", "Quantity", "Total"]


def bag(*rows, more=()) -> dict:
    return page(*more, url="http://a/bag", head="Your bag", table=[HEADS, *rows])


EMPTY = page("Your bag is empty.", "Popular now", url="http://a/bag", head="Your bag", items=["Desk lamp €40", "Floor lamp €90"])


def judged(title, trail, now, proof="Your bag", first=HOME) -> tuple[bool, dict]:
    checks = goals.judge(title, first, trail, now, proof)
    return goals.reached(checks), {c["name"]: c["ok"] for c in checks}


@pytest.mark.parametrize("title,kind", [
    ("Buy three lamps", "bag"), ("Add a product to the cart", "bag"), ("View the items in the bag", "bag"), ("أضف منتجًا إلى السلة", "bag"), ("Complete the checkout", "pay"), ("Place an order", "pay"),
    ("Use the code SAVE10", "code"), ("See the current discounts", "read"), ("Search for a tent", "seek"), ("Users can filter courses by level", "seek"), ("ابحث عن كتاب", "seek"),
    ("Log in to the account", "sign_in"), ("Book an appointment", "send"), ("View a book", "read"), ("View the order history", "read"), ("Track an order", "read"), ("Contact the clinic", "send"),
    ("Cancel a booking", "take"), ("Remove a lamp from the bag", "take"), ("Change the language", "read"), ("احجز موعدًا", "send"), ("Read the return policy", "read")])
def test_what_kind_of_goal_it_is(title, kind):
    assert goals.kind(title) == kind


@pytest.mark.parametrize("title,n", [("Buy three lamps", 3), ("Add 2 mugs with the code SAVE10", 2), ("Find a tent under 50 euros", None), ("Buy a lamp", None), ("Take 10% off", None), ("اشترِ ٣ أكواب", 3), ("Buy one lamp", None)])
def test_the_number_that_is_wanted(title, n):
    assert goals.wanted_number(title) == n


def test_a_heading_above_an_empty_bag_is_no_filled_bag():
    """The real case: the goal was to view the items in the bag, and "Your bag is empty" counted as success."""
    went = [step(HOME, EMPTY, name="Bag", role="link")]
    for proof in ("Your bag", "Your bag is empty.", "Desk lamp €40"):  # also a recommendation below it proves nothing
        assert judged("View the items in the bag", went, EMPTY, proof) == (False, {"bag": False})


def test_added_said_the_message_and_the_bag_is_empty():
    after = page("Desk lamp was added to your bag!", "€40", url="http://a/lamp", head="Desk lamp")
    assert not judged("Add a lamp to the bag", [step(LAMP, after, name="Put it in the bag", sent=200)], after, "was added to your bag")[0]
    assert not judged("Add a lamp to the bag", [step(LAMP, after, name="Put it in the bag", sent=200), step(after, EMPTY, name="Bag")], EMPTY)[0]


@pytest.mark.parametrize("rows,right,seen", [
    ([["Desk lamp", "€40", "3", "€120"]], True, {"bag": True, "item": True, "quantity": True, "total": True}),
    ([["Desk lamp", "€40", "1", "€40"]], False, {"bag": True, "item": True, "quantity": False, "total": True}),
    ([["Floor lamp", "€90", "3", "€270"]], False, {"bag": True, "item": False, "quantity": True, "total": True}),
    ([["Desk lamp", "€40", "3", "€127"]], False, {"bag": True, "item": True, "quantity": True, "total": False})])
def test_the_right_thing_in_the_right_number_for_the_right_total(rows, right, seen):
    now = bag(*rows)
    assert judged("Buy three lamps", [step(HOME, LAMP, name="Desk lamp", role="link"), step(LAMP, now, name="Put it in the bag", sent=303)], now) == (right, seen)


def test_the_entry_of_a_list_whose_button_was_pressed():
    shop = page(head="Shop", items=["Desk lamp €40 Add to bag", "Floor lamp €90 Add to bag"])
    for thing, right in (("Desk lamp", True), ("Floor lamp", False)):
        now = bag([thing, "€40", "1", "€40"])
        assert judged("Add a lamp to the bag", [step(shop, now, name="Add to bag", sent=200, entry="Desk lamp")], now)[0] is right


def test_a_bag_without_a_table():
    fields = [el("Quantity", "field", "2", "number"), el("Remove Desk lamp")]
    now = page("Desk lamp", "€80", url="http://a/cart", head="Cart", elements=fields)
    trail = [step(LAMP, now, name="Add to cart", sent=200)]
    assert judged("Buy 2 lamps", trail, now, "Cart") == (True, {"bag": True, "item": True, "quantity": True})
    assert not judged("Buy 3 lamps", trail, now, "Cart")[0]


def test_an_order_needs_an_answer_of_the_site():
    pay = page("Total €40", url="http://a/checkout", head="Checkout")
    thanks = page("Thank you", "Order number 8812", url="http://a/done", head="Order placed")
    assert judged("Complete the checkout", [step(pay, thanks, "send_form", "Pay €40", sent=303)], thanks, "Order number 8812")[0]
    assert not judged("Complete the checkout", [step(pay, thanks, name="Orders", role="link")], thanks, "Order number 8812")[0]  # an old order that is only looked at
    failed = page("Total €40", "Please enter a valid card.", url="http://a/checkout", head="Checkout")
    assert not judged("Complete the checkout", [step(pay, failed, "send_form", "Pay €40", sent=200)], failed, "Checkout")[0]


def test_a_code_has_to_lower_the_total():
    code = el("Discount code", "field", "SAVE10", selector="#code")
    before = page("Total €100.00", url="http://a/bag", head="Your bag", elements=[code])
    less, same = page("Discount -€10.00", "Total €90.00", url="http://a/bag", head="Your bag"), page("Code SAVE10 applied!", "Total €100.00", url="http://a/bag", head="Your bag")
    assert judged("Use the code SAVE10", [step(before, less, name="Apply", sent=200)], less, "Discount -€10.00")[0]
    assert not judged("Use the code SAVE10", [step(before, same, name="Apply", sent=200)], same, "Code SAVE10 applied!")[0]


def test_a_search_needs_results():
    q = dict(role="field", type_="search")
    typed = step(HOME, HOME, "type", "Search", "tent", **q)
    found = page("2 results", url="http://a/s?q=tent", head="Results for tent", items=["Ridge tent €200", "Tent pegs €9"])
    none = page("No products found.", url="http://a/s?q=tent", head="Results for tent")
    start = [typed, step(HOME, found, name="Go")]
    assert judged("Search for a tent", start, found, "Results for tent") == (True, {"results": True})
    assert not judged("Search for a tent", [typed, step(HOME, none, name="Go")], none, "Results for tent")[0]
    shop = page(head="Shop", items=["Ridge tent €200", "Lamp €4"])
    assert not judged("Search for a tent", [step(shop, shop, "type", "Search", "tent", **q)], shop, "Ridge tent €200")[0]  # typed, and never sent


def test_signed_in_sent_and_opened():
    form = page(head="Sign in", url="http://a/login", elements=[el("Password", "field", "", "password")])
    hello, wrong = page("Hello Ann", url="http://a/me", head="Account", elements=[el("Sign out")]), page("Welcome back! Wrong password.", url="http://a/login", head="Sign in", elements=form["elements"])
    assert judged("Log in", [step(form, hello, "send_form", "Sign in", sent=303)], hello, "Hello Ann", form)[0]
    assert not judged("Log in", [step(form, wrong, "send_form", "Sign in", sent=200)], wrong, "Welcome back!", form)[0]
    letter, sent = page(head="Contact", url="http://a/c"), page("Thank you, we have received it.", url="http://a/c", head="Contact")
    assert judged("Send a message", [step(letter, sent, "send_form", "Send", sent=200)], sent, "Thank you")[0]
    assert not judged("Send a message", [step(HOME, sent, name="Contact", role="link")], sent, "Thank you")[0]
    assert judged("View a lamp", [step(HOME, LAMP, name="Desk lamp", role="link")], LAMP, "Desk lamp")[0]
    assert not judged("View my orders", [step(HOME, p := page("You have no orders yet.", url="http://a/o", head="My orders"), name="Orders")], p, "My orders")[0]
    lost = page("Lamp", url="http://a/lamp", head="Page not found")
    assert not judged("View a lamp", [step(HOME, lost, name="Desk lamp", role="link")], lost, "Lamp")[0]
    assert judged("View a lamp", [step(HOME, p := page("€40", "In stock", "Reviews", "No reviews yet", url="http://a/lamp", head="Desk lamp"), name="Desk lamp")], p, "Desk lamp")[0]


def test_an_entry_that_is_gone():
    two, one = page(head="Bookings", items=["Monday", "Tuesday"]), page(head="Bookings", items=["Monday"])
    assert judged("Cancel a booking", [step(two, one, name="Cancel booking", sent=200)], one, "Monday")[0]
    told = page("Your booking is cancelled", head="Bookings", items=["Monday", "Tuesday"])
    assert not judged("Cancel a booking", [step(two, told, name="Close", sent=None)], told, "Your booking is cancelled")[0]


@pytest.mark.browser
def test_an_empty_bag_is_told_to_the_model_and_does_not_count(scan):  # noqa: F811
    def looks_only(controls, text):
        here = text.partition("<page>")[2]
        return {"seen": "the bag", "action": "done", "words": "Your bag"} if "Your bag is empty" in here else {"seen": "menu", "action": "click", "control": controls["Bag"]}
    model = Reader(looks_only, "View the items in the bag")
    run, *_ = scan(model, app=lamp_shop([]), steps=60)
    m, use = run["agent"]["missions"][0], run["usage"]
    assert m["status"] == "blocked" and not m["goal"]["reached"] and use["goals_reached"] == 0 and use["goals_refused"] >= 1
    assert "the bag is empty" in m["result"] and [c["name"] for c in m["goal"]["checks"]] == ["bag"]
    assert any("not accepted, the bag is empty" in s for s in model.steps) and "It is reached when the bag holds" in model.steps[0]


@pytest.mark.browser
def test_one_lamp_instead_of_three_is_not_the_goal(scan):  # noqa: F811
    def hasty(controls, text):  # never enters the number
        here = text.partition("<page>")[2]
        return {"seen": "a lamp", "action": "click", "control": controls["Put it in the bag"]} if "Put it in the bag" in controls else buyer(controls, text)
    run, *_ = scan(Reader(hasty), app=lamp_shop([]), steps=60)
    goal = run["agent"]["missions"][0]["goal"]
    assert not goal["reached"] and {c["name"]: c["ok"] for c in goal["checks"]}["quantity"] is False
    assert "3 are wanted and 1 are in the bag" in goal["result"]
