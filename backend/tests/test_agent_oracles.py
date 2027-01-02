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


def test_an_entry_that_changed_since_it_was_read_is_not_missing():
    corpus = ["C-2048 Visit to Briony €29.26 Sent", "C-2040 Visit to the quarry Paid"]
    missing = lambda *shown: kinds(o.check_search("visit", page(corpus), page(list(shown)), corpus)[0])  # noqa: E731
    assert missing("C-2048 Visit to Briony €29.26 Approved", "C-2040 Visit to the quarry Paid") == []
    assert missing("C-2040 Visit to the quarry Paid") == ["agent_search_miss"]
    assert o.same_entry("Order 10041 open", "Order 10041 sent") and not o.same_entry("Order 10041 open", "Order 10042 open")
    assert not o.same_entry("31 Dec 2026 Anna", "31 Dec 2026 Omar") and not o.same_entry("2026 Report", "2026 Plan")


def test_a_refusal_that_contains_the_value_is_not_its_echo():
    assert not o.echoes("The meals of this day are in C-2046. All meals of one day belong in one claim.", "Meal")
    assert not o.echoes("A meal on this day is already part of another claim.", "Meal")
    assert o.echoes("Meal Lunch €13.50", "Meal") and o.echoes("City: Aswan", "Aswan") and not o.echoes("Saved", "")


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
    assert str(o.price_of("Old Harbour, sleeps 4, score 4.8 €120 a night")) == "120" and str(o.price_of("كوب 75 جنيه")) == "75"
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
    account = [("#n", "Account", "1234567890")]
    assert o.check_saved(account, page(elements=[{**field, "value": "1234 5678 90"}]), "Saved") == []
    assert kinds(o.check_saved(account, page(elements=[{**field, "value": "1234 5678 91"}]), "Saved")) == ["agent_not_saved"]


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
    assert o.check_choices([("people", "2", ["1", "3"])], page(text="Well Square 1, phone 0555 018 400")) == []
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
    assert o.right_sums(cart(ok, "55.50 USD")) == "3 × 12.50 = 37.50; 1 × 18.00 = 18.00; 37.50 + 18.00 = Subtotal 55.50"
    assert o.right_sums(cart(ok, "30.50 USD")) == "" and o.right_sums(page(text="Welcome")) == ""  # wrong, or nothing to calculate
    assert o.right_sums(page(text="Subtotal $50.00\nDelivery $5.00\nTotal $55.00")) == "Subtotal 50.00 ; Delivery 5.00 → Total 55.00"


def test_a_purchase_just_above_the_promised_limit():
    D = o.Decimal
    assert o.just_above(D(100), [("a", D(219)), ("b", D("54.50")), ("c", D(149))]) == ("b", 2)  # 109.00
    assert o.just_above(D(100), [("a", D(219))]) is None and o.just_above(D(100), [("a", D(50))]) == ("a", 3)


def _page(lines=(), items=(), url="http://x.test/list?kind=a", elements=(), text="", flow=None, kind="list"):
    coll = [{"kind": kind, "selector": "ul", "headers": [], "count": len(items), "items": list(items), "titles": [i.split(" | ")[0] for i in items], "links": []}] if items else []
    return {"url": url, "lines": list(lines), "elements": list(elements), "collections": coll, "text": text, "flow": flow, "lang": "en"}


def test_a_table_row_is_found_by_its_first_two_cells():
    row = "#7 | Quay Print | Pending"
    before = {**_page(items=[row, "#8 | Osprey | Paid"], kind="table")}
    before["collections"][0]["titles"] = ["#7 Quay Print", "#8 Osprey"]
    after = {**_page(items=[row], kind="table")}
    after["collections"][0]["titles"] = ["#7 Quay Print"]
    assert o.check_filter("Pending", ["Any status", "Pending", "Paid"], before, after) == ([], [])


def test_labels_that_touch_are_not_read_as_another_category():
    before = _page(items=["Code Beginner Python", "Design Beginner Screens"])
    after = _page(items=["CodeAdvanced Web apps for Design teams"])
    assert not [s for s in o.check_filter("Code", ["All", "Code", "Design"], before, after)[0] if s["kind"] == "agent_filter_wrong"]


def test_a_count_must_follow_the_filter():
    before, after = _page(["Courses: 3"], ["a one", "b two", "c three"]), _page(["Courses: 3"], ["a one"])
    assert o.check_count(before, after)[0]["params"] == {"line": "Courses: 3", "count": 1}
    assert o.check_count(before, _page(["Courses: 1"], ["a one"])) == []
    link = [{"name": "3 courses", "role": "link"}]  # a menu entry about another list
    assert o.check_count(_page(["3 courses"], ["a", "b", "c"], elements=link), _page(["3 courses"], ["a"], elements=link)) == []
    assert o.check_count(_page(["All 3 courses are free"], ["a", "b", "c"]), _page(["All 3 courses are free"], ["a"])) == []


def test_a_number_on_a_link_is_compared_only_when_it_counts_something():
    assert o.tile_number("Pending orders 8 Waiting", ["Pending orders", "8", "Waiting"]) == 8
    assert o.tile_number("Orders in June 2026 21 All", ["Orders in June 2026", "21"]) == 21
    assert o.tile_number("Tents (12)", []) == 12
    for name in ("iPhone 15", "Net sales $17,451.65", "Active staff 34 of 46", "Cart 2", "Page 2", "2", "Save 20%", "Version 1.5"):
        assert o.tile_number(name, [name, "Price", "15", "Total", "2", "Off", "20"]) is None, name
    before = _page(["Pending orders", "9"])
    assert o.check_tile("Pending orders 9", before, _page(["1–8 of 8"], ["x"] * 8))[0]["params"]["count"] == 8
    assert o.check_tile("Pending orders 9", before, _page(["1–8 of 9"], ["x"] * 8)) == []
    assert o.check_tile("Pending orders 9", before, _page(["1–8 of 40"], ["x"] * 8, url="http://x.test/messages")) == []


def test_text_must_run_in_the_direction_of_its_language():
    en, ar = "This lesson explains variables and types. " * 10, "يشرح هذا الدرس المتغيرات والأنواع. " * 12
    assert o.check_direction(_page(text=en, flow="rtl"))[0]["params"]["want"] == "ltr"
    assert o.check_direction(_page(text=ar, flow="ltr"))[0]["params"]["want"] == "rtl"
    for text, flow in ((en, "ltr"), (ar, "rtl"), (en + ar, "rtl"), (en + ar, "ltr"), ("Short", "rtl"), (en, None)):
        assert o.check_direction(_page(text=text, flow=flow)) == []


def test_a_csv_row_that_lost_its_quotes_is_found():
    head = "id,customer,amount\n"
    assert o.check_table_file(head + "1,Bloom,5\n2,Kingsley Hotels, Ltd,7\n3,Osprey,8\n", True) == (3, 3, 4)
    assert o.check_table_file(head + '1,Bloom,5\n2,"Kingsley Hotels, Ltd",7\n3,"two\nlines",8\n', True) is None
    assert o.check_table_file(head + "1,Bloom,5\n2,Osprey,7\nTotal,12\n", True) is None  # a last line of totals
    assert o.check_table_file(head + "1,Bloom,5\n2,Osprey,7\n3,Lark", False) is None  # cut off by our own limit
    assert o.check_table_file("id;name\n1;a, b\n2;c\n", True) is None


def test_a_marked_quiz_is_not_a_lost_choice():
    after = _page(["Your score: 1 of 2", "Wrong answer, correct: print"])
    assert o.check_choices([("q1", "len", ["print", "input"])], after) == []


def test_a_search_answered_in_its_own_panel_did_not_ignore_the_query():
    before = _page(["Plan", "Invoices"], ["Plan", "Invoices"])
    kinds = lambda after: [s["kind"] for s in o.check_search("zqxjv", before, after, ["Plan", "Invoices"])[0]]  # noqa: E731
    assert kinds(_page(["Plan", "Invoices", "No tasks found"], ["Plan", "Invoices"])) == []
    assert kinds(_page(["Plan", "Invoices"], ["Plan", "Invoices"])) == ["agent_search_ignored"]
    assert kinds(_page(["Plan", "Invoices", "Results for zqxjv", "2 results"], ["Plan", "Invoices"])) == ["agent_search_ignored"]


def _asked(status, method="POST"):
    return {"ok": True, "requests": [{"method": method, "status": status, "type": "fetch"}]}


def test_a_success_message_after_a_refusal_is_a_fault():
    before, sent, no = _page(["Invite"]), _page(["Invite", "Invitation sent"]), _page(["Invite", "Not sent: enter a valid address"])
    assert o.check_told(before, sent, _asked(422))[0]["kind"] == "agent_false_success"
    assert o.check_told(before, sent, _asked(200)) == o.check_told(before, no, _asked(422)) == o.check_told(before, sent, _asked(404, "GET")) == []


def _signals(obs):
    return {**obs, "signals": {"page_errors": []}, "state": str(obs["lines"])}


def test_a_menu_entry_that_only_closes_the_menu_is_dead():
    entry = {"name": "Duplicate", "role": "menuitem", "selector": "#dup", "value": None, "checked": None, "current": None, "nav": False}
    card = {**entry, "name": "Card one", "role": "link", "selector": "#card"}
    opened, closed = _signals(_page(["Card one", "Duplicate"], elements=[card, entry])), _signals(_page(["Card one"], elements=[card]))
    act = {"ok": True, "requests": []}
    assert o.check_menu(entry, opened, closed, act)[0]["kind"] == "agent_dead_control"
    two = _signals(_page(["Card one", "Card one"], elements=[card, {**card, "selector": "#card2"}]))
    assert o.check_menu(entry, opened, two, act) == [] and o.check_menu(entry, opened, closed, _asked(200)) == []


def test_a_move_that_is_back_after_reloading():
    def board(*names, lines=()):
        return _page(lines, elements=[{"name": n, "role": "link", "nav": False} for n in names])
    was, now = board("a", "b", "c"), board("b", "a", "c", lines=["Moved to Done"])
    assert o.check_undone("Move to Done", was, now, board("a", "b", "c"))[0]["params"]["message"] == "Moved to Done"
    assert o.check_undone("Move to Done", was, now, board("b", "a", "c")) == o.check_undone("Sort", was, board("b", "a", "c"), was) == []


def test_the_number_beside_a_column():
    def board(first):
        page = _page(["To do", str(first), "one", "two", "Done", "1", "three"])
        cards = lambda *t: {"kind": "list", "selector": t[0], "headers": [], "count": len(t), "items": list(t), "titles": list(t), "links": []}  # noqa: E731
        return {**page, "collections": [cards("one", "two"), cards("three")]}
    assert o.check_badge(board(3))[0]["params"] == {"label": "To do", "shown": 3, "count": 2}
    assert o.check_badge(board(2)) == []
    page = _page(["Followers", "350", "one", "two"], ["one", "two"])  # nothing shows that this number counts the list
    assert o.check_badge(page) == []


def test_garbled_text():
    broken = "نخيل للتجارة".encode().decode("cp1252", "replace")
    assert o.check_garbled(_page([broken])) and o.check_garbled(_page(["JosÃ© Garcia"]))
    for fine in ("نخيل للتجارة", "São Paulo, José, Øresund, Ørsted ÅÄÖ", "25 °C – 30 °C", "Ù"):
        assert o.check_garbled(_page([fine])) == [], fine


def test_a_payment_lowers_only_what_is_still_due():
    lines = ["Subtotal", "AED 4,240.00", "VAT 5%", "AED 212.00", "Payment received, 9 July 2026", "-AED 1,500.00", "Balance due"]
    assert o.check_money(_page([*lines, "AED 4,452.00"]))[0]["params"]["expected"] == "2952.00"
    assert o.check_money(_page([*lines, "AED 2,952.00"])) == []
    assert o.check_money(_page(["Subtotal", "$100.00", "Paid", "$100.00", "Total", "$100.00"])) == []


def test_a_box_that_only_the_mouse_can_press():
    box = {"name": "New task", "role": "clickable", "tag": "div", "focusable": False, "nav": False}
    assert o.check_keyboard(_page(elements=[box]))
    assert o.check_keyboard(_page(elements=[{**box, "focusable": True}, {**box, "role": "button"}, {**box, "tag": "tr"}])) == []


def test_a_sold_service_named_after_a_tax_is_not_a_tax():
    lines = ["VAT return, first quarter 1 $950.00 $950.00", "Subtotal", "$2,750.00", "VAT 5%", "$137.50", "Total", "$2,887.50"]
    assert o.check_money(_page(lines)) == []


def test_what_the_next_step_asks_for_is_not_a_refusal():
    act = {"requests": [], "dialogs": []}
    el = lambda n, t="text": {"role": "field", "name": n, "nav": False, "type": t}  # noqa: E731
    says = "Your details\nWe send the tickets to this address, so please check it."
    step = page(url="http://x/details", text=says, elements=[el("Full name")])
    assert not o.refused(page(), step, act, ["Quantity"])
    assert o.refused(page(), page(text=says, elements=[el("Quantity")]), act, ["Quantity"])  # still the same page
    assert o.refused(page(), page(url="http://x/again", text=says, elements=[el("Quantity")]), act, ["Quantity"])  # the same form on another address
    assert o.refused(page(), page(url="http://x/signin", text="Please sign in first", elements=[el("Email"), el("Password", "password")]), act, ["Quantity"])
    assert o.refused(page(), page(url="http://x/sorry", text="You must be a member"), act, ["Quantity"])  # nothing to fill in there
    assert o.refused(page(), page(url="http://x/details", text="That time is already taken", elements=[el("Full name")]), act, ["Quantity"])


def test_a_field_called_code_is_for_a_discount_only_beside_its_button():
    from siteveriq.agent import actions as a
    f = {"role": "field", "name": "Code", "field_name": "code", "placeholder": ""}
    assert a.is_coupon(f, "Apply code") and not a.is_coupon(f, "Sign in") and not a.is_coupon({**f, "name": "Post code"}, "Apply")
    assert a.is_coupon({**f, "name": "الكود"}, "تطبيق") and a.is_coupon({**f, "name": "Discount code"}, "Continue")


def test_a_list_of_numbers_beside_what_is_left_asks_how_many():
    from siteveriq.agent import flows
    f = {"role": "select", "type": "select-one", "name": "q_bal", "field_name": "q_bal", "row": "Balcony | €16.00 | 3 left | ", "options": [{"value": str(i), "text": str(i)} for i in range(9)]}
    assert flows.left(f, {"lines": []}) == 3
    assert flows.left({**f, "options": [{"value": x, "text": x} for x in ("Red", "Blue", "Green")]}, {"lines": []}) is None
    assert flows.left({**f, "row": ""}, {"lines": ["3 left"]}) is None


def test_a_length_written_as_a_range():
    from siteveriq.agent import inputs
    n = lambda s: (m := inputs.MORE_LETTERS.search(o.fold(s))) and int(next(x for x in m.groups() if x))  # noqa: E731
    assert (n("Write a cover letter of 50 to 3,000 characters."), n("8-20 characters"), n("من 10 إلى 200 حرف"), n("Up to 200 characters")) == (50, 8, 10, None)


def test_a_page_that_confirms_is_not_a_refusal():
    act = {"requests": [], "dialogs": []}
    text = "The vacancy was published.\nHolidays and pension as required by law."
    assert not o.refused(page(), page(url="http://x/jobs/9", text=text, messages=["The vacancy was published."]), act, ["Title"])
    assert o.refused(page(), page(url="http://x/jobs/9", text=text), act, ["Title"])  # not said as a message: not sure
    assert o.refused(page(), page(url="http://x/jobs/9", messages=["The vacancy was saved, but the salary is invalid."]), act, ["Title"])
    assert o.refused(page(messages=["It was saved."], text="It was saved."), page(url="http://x/a", text="It was saved.\nInvalid date", messages=["It was saved."]), act, ["Title"])
