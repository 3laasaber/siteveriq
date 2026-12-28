"""The agent's measurements: each must catch the mistake and stay silent on the correct page."""

import pytest

from siteveriq.agent import oracles as o


def page(items=(), text="", kind="list", headers=(), cells=None, elements=(), url="http://x/a", titles=None, **more):
    items = list(items)
    lst = {"kind": kind, "count": len(items), "items": items, "titles": titles or [i.split(" - ")[0] for i in items], "headers": list(headers),
           "cells": cells or [], "footer": False}
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    return {"url": url, "title": "", "collections": [lst] if items or cells else [], "elements": list(elements), "text": " ".join([text, *items]),
            "lines": lines, "messages": [], "invalid": [], "state": "a", "scroll": {"y": 0}, "signals": {}, **more}


def kinds(found):
    return [s["kind"] for s in found]


def test_search_reports_a_missing_match_and_accepts_a_right_answer():
    before = page(["Red mug", "Blue mug", "Lamp"])
    corpus = ["Red mug", "Blue mug", "Lamp"]
    assert kinds(o.check_search("mug", before, page(["Red mug"]), corpus)[0]) == ["agent_search_miss"]
    assert o.check_search("MUG", before, page(["Red mug", "Blue mug"]), corpus)[0] == []
    assert kinds(o.check_search("zzz", before, before, corpus)[0]) == ["agent_search_ignored"]
    assert o.check_search("zzz", before, page([], "No results"), corpus)[0] == []


def test_search_compares_arabic_the_way_people_read_it():
    corpus = ["قهوة عربية", "شاي أخضر"]
    assert o.check_search("قهوه", page(corpus), page(["قهوة عربية"]), corpus)[0] == []


def test_filter_judges_only_when_entries_name_their_category():
    opts = ["All", "Books", "Toys"]
    before = page(["A - Books", "B - Toys", "C - Books"])
    assert o.check_filter("Books", opts, before, page(["A - Books", "C - Books"])) == ([], [])
    assert kinds(o.check_filter("Books", opts, before, page(["A - Books", "B - Toys", "C - Books"]))[0]) == ["agent_filter_wrong"]
    assert kinds(o.check_filter("Books", opts, before, page(["A - Books"]))[0]) == ["agent_filter_drops"]
    unnamed = page(["A", "B", "C"])
    assert o.check_filter("Books", opts, unnamed, page(["B"]))[0] == []


def test_price_range_and_prices():
    assert str(o.price_of("Mug was $20.00 now $15.50")) == "15.50"
    assert o.price_of("Mug, 12 in stock") is None
    assert o.check_range("10", "20", page(["Mug - $15.00", "Cup - $20.00"])) == []
    assert kinds(o.check_range("10", "20", page(["Mug - $25.00"]))) == ["agent_filter_wrong"]


def test_sorting_numbers_as_text_is_caught():
    bad = page(["a - $100.00", "b - $20.00", "c - $3.00"])
    assert kinds(o.check_sort("Price: low to high", bad)[0]) == ["agent_sort_wrong"]
    assert o.check_sort("Price: high to low", bad)[0] == []
    rows = [["x", "9"], ["y", "80"], ["z", "10"]]
    t = page([" | ".join(r) for r in rows], kind="table", headers=["Name", "Amount ▲"], cells=rows)
    assert kinds(o.check_sort("Amount", t, column="Amount")[0]) == ["agent_sort_wrong"]


def test_pages_repeat_and_total():
    one, two = page(["a", "b"], "Showing 1-2 of 4"), page(["b", "c"], "Showing 3-4 of 4")
    assert kinds(o.check_pages([one, two], True)) == ["agent_pages_repeat", "agent_total_mismatch"]
    assert o.check_pages([one, page(["c", "d"])], True) == []


@pytest.mark.parametrize("text,wrong", [
    ("Subtotal $50.00\nShipping $5.00\nTotal $55.00", False),
    ("Subtotal $50.00\nShipping $5.00\nTotal $50.00", True),
    ("Subtotal\n$50.00\nDiscount (10%)\n-$5.00\nTotal\n$45.00", False),
    ("Subtotal $50.00\nDiscount (10%) -$10.00\nTotal $40.00", True),
    ("Subtotal $100.00\nTax (included) $14.00\nTotal $100.00", False),
    ("المجموع الفرعي ٥٠٫٠٠ جنيه\nالشحن ٥٫٠٠ جنيه\nالإجمالي ٦٠٫٠٠ جنيه", True),
])
def test_money_adds_up(text, wrong):
    assert bool(o.check_money(page(text=text))) is wrong


def test_percentage():
    assert o.check_percent(page(text="3 of 8 lessons, 38%")) == []
    assert o.check_percent(page(text="3 of 8 lessons, 37%")) == []
    assert kinds(o.check_percent(page(text="3 of 8 lessons, 60%"))) == ["agent_percent_wrong"]


def test_dead_control_needs_complete_silence():
    el = {"role": "button", "name": "Apply", "tag": "button"}
    quiet = {"ok": True, "requests": [], "dialogs": []}
    p = page()
    assert kinds(o.check_dead(el, p, p, quiet)) == ["agent_dead_control"]
    assert o.check_dead(el, p, {**p, "state": "b"}, quiet) == []
    assert o.check_dead(el, p, p, {**quiet, "requests": [{"status": 200}]}) == []
    assert o.check_dead({**el, "name": "Copy link"}, p, p, quiet) == []
    assert o.check_dead(el, p, p, {**quiet, "ok": False}) == []


def test_a_saved_value_must_survive_a_reload():
    field = {"selector": "#n", "name": "Name", "value": "Old", "role": "field"}
    typed = [("#n", "Name", "New")]
    assert kinds(o.check_saved(typed, page(elements=[field]), "Saved")) == ["agent_not_saved"]
    assert o.check_saved(typed, page(elements=[{**field, "value": "New"}]), "Saved") == []


def test_a_quote_must_be_on_the_page():
    p = page(text="Your cart is empty")
    assert o.quoted("cart is EMPTY", p)
    assert not o.quoted("Payment failed", p)
    assert not o.quoted("", p)
