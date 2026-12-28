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


def test_a_list_and_its_detail_page_agree_on_dates_and_amounts():
    assert o.dates("Placed 7 September 2026, 2026-04-03, May 21, 2026, 25/12/2026, 04/05/2026") == {
        (2026, 9, 7), (2026, 4, 3), (2026, 5, 21), (2026, 12, 25)}
    assert o.dates("٣ أبريل 2026") == {(2026, 4, 3)}
    assert kinds(o.check_detail("NL-1 | April 3, 2026 | $96.95", "NL-1", page(text="Placed March 4, 2026\nTotal $96.95"))) == ["agent_detail_differs"]
    assert o.check_detail("NL-1 | April 3, 2026 | $96.95", "NL-1", page(text="Placed 3 April 2026\nTotal $96.95")) == []
    assert kinds(o.check_detail("Mug $5.00", "Mug", page(text="Mug costs $7.00"))) == ["agent_detail_differs"]
    assert o.check_detail("Mug $5.00", "Mug", page(text="Was $9.00 now $5.00")) == []


def test_free_delivery_promise_is_compared_with_the_cart():
    known = o.promises(page(text="Free delivery on orders over $100\nCall us"))
    assert [str(k[0]) for k in known] == ["100"]
    assert kinds(o.check_promise(page(text="Subtotal $120.00\nDelivery $6.00\nTotal $126.00"), known)) == ["agent_promise_broken"]
    assert o.check_promise(page(text="Subtotal $90.00\nDelivery $6.00\nTotal $96.00"), known) == []
    assert o.check_promise(page(text="Subtotal $120.00\nExpress delivery $15.00\nTotal $135.00"), known) == []
    assert o.promises(page(text="التوصيل المجاني للطلبات فوق 500 جنيه"))[0][0] == 500


def test_a_choice_that_turns_into_another_one():
    chosen = [("size", "XL", ["S", "M", "L"])]
    assert kinds(o.check_choices(chosen, page(text="Rain jacket\nSize S, Moss"))) == ["agent_choice_lost"]
    assert o.check_choices(chosen, page(text="Rain jacket\nSize XL, Moss")) == []
    assert o.check_choices(chosen, page(text="Added to your bag")) == []
    form = [{"role": "radio", "name": n} for n in ("S", "M", "L", "XL")]
    assert o.check_choices(chosen, page(text="Size\nS\nM", elements=form)) == []


def test_next_page_by_number():
    els = [{"role": "link", "name": n} for n in ("1", "2", "3")]
    assert o.next_control(page(elements=els))["name"] == "2"
    assert o.next_control(page(elements=els), 3) is None


def test_a_page_that_asks_for_sign_in_is_not_a_dead_end():
    from siteveriq import checks
    seen = {s: [f["kind"] for f in checks.analyze_page({"url": "http://x/a", "signals": {"main_status": s}}, 1, is_form_submit=False)[0]] for s in (401, 404)}
    assert "http_4xx_page" in seen[404] and "http_4xx_page" not in seen[401]


def test_more_beside_a_quantity_is_not_a_next_page():
    els = [{"role": "field", "name": "Quantity", "group": 5}, {"role": "button", "name": "More", "group": 5}]
    assert o.next_control(page(elements=els)) is None
    assert o.next_control(page(elements=[*els, {"role": "button", "name": "More", "group": 7}]))["group"] == 7


def test_one_form_on_many_pages_is_one_csrf_finding():
    from siteveriq import checks, security_checks
    form = {"action": "http://x/cart/add", "method": "post", "fields": [{"name": "size", "type": "text"}, {"name": "qty", "type": "number"}]}
    found = [checks.with_fingerprint(f) for u in ("http://x/p/mug", "http://x/p/lamp") for f in security_checks.analyze_form_security([form], u) if f["kind"] == "form_no_csrf"]
    assert len(found) == 2 and len({f["fingerprint"] for f in found}) == 1


def test_an_advertised_code_must_give_its_percentage():
    known = o.codes(page(text="Use code TRAIL10 in your bag for 10% off everything in it.\nUp to 50% with code MAX50\nCode of conduct 10%"))
    assert [k[:2] for k in known] == [("TRAIL10", 10)]
    assert kinds(o.check_code(known[0], page(text="Subtotal $298.00\nDiscount (TRAIL10) -$14.90\nTotal $283.10"))) == ["agent_code_wrong"]
    assert o.check_code(known[0], page(text="Subtotal $298.00\nDiscount (TRAIL10) -$29.80\nTotal $268.20")) == []
    assert o.codes(page(text="استخدم كود SAVE20 واحصل على خصم 20٪ على كل المنتجات"))[0][:2] == ("SAVE20", 20)


def test_an_empty_field_on_the_next_page_is_not_a_refusal():
    act = {"requests": [], "dialogs": []}
    assert not o.refused(page(), page(url="http://x/bag", invalid=[{"name": "code"}]), act)
    assert o.refused(page(), page(invalid=[{"name": "email"}]), act)


def test_pages_with_the_same_controls_are_one_kind():
    from siteveriq.agent import actions as a
    el = lambda n, r="button", t="": {"role": r, "name": n, "nav": False, "type": t}  # noqa: E731
    mug, lamp = [page(elements=[el("Add to bag"), el("Quantity", "field"), el(s, "radio", "radio")]) for s in ("Red", "Blue")]
    assert a.shape(mug) == a.shape(lamp) and len(a.shape(mug)) == 2
    assert a.template("http://x/product/mug", {"/product"}) == a.template("http://x/product/lamp", {"/product"}) == "/product/#"
    assert a.template("http://x/help/mug", {"/product"}) == "/help/mug"


def test_a_footer_field_and_a_sentence_do_not_confuse_the_bill():
    act = {"requests": [], "dialogs": []}
    footer = page(invalid=[{"name": "One email a month"}])
    assert not o.refused(page(), footer, act, ["Discount code"]) and o.refused(page(), footer, act, ["One email a month"])
    bill = page(text="Subtotal $50.00\nDelivery $5.00\nTotal $60.00\nStandard delivery is $5.00, or free when the subtotal is $100 or more.")
    assert kinds(o.check_money(bill)) and len([r for r in o.amounts(bill) if o.SUB.search(r[0])]) == 1
    right = page(text="Free delivery on orders of $100 or more\nSubtotal $778.00\nDiscount (TRAIL10) -$77.80\nTotal $700.20")
    assert o.check_money(right) == []


def test_cart_lines_and_subtotal_are_multiplied_and_added():
    heads = ["Product", "Unit price", "Quantity", "Line total"]
    def cart(rows, sub):
        return page([" | ".join(r) for r in rows], kind="table", headers=heads, cells=[*rows, ["Subtotal", sub]], text=f"Subtotal\t{sub}")
    ok = [["Mug", "12.50 USD", "3", "37.50 USD"], ["Tote", "18.00 USD", "1", "18.00 USD"]]
    assert o.check_lines(cart(ok, "55.50 USD")) == []
    wrong = o.check_lines(cart(ok, "30.50 USD"))
    assert kinds(wrong) == ["agent_sum_wrong"] and wrong[0]["params"]["expected"] == "55.50"
    assert o.check_lines(cart([["Mug", "12.50 USD", "3", "12.50 USD"]], "12.50 USD"))[0]["params"]["expected"] == "37.50"


def test_a_purchase_just_above_the_promised_limit():
    D = o.Decimal
    assert o.just_above(D(100), [("a", D(219)), ("b", D("54.50")), ("c", D(149))]) == ("b", 2)  # 109.00
    assert o.just_above(D(100), [("a", D(219))]) is None and o.just_above(D(100), [("a", D(50))]) == ("a", 3)
