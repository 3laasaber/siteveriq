from siteveriq import checks


def obs_with_table(rows, url="http://shop.test/cart"):
    return {"url": url, "title": "Cart", "lang": "en", "dir": "ltr", "signals": {"main_status": 200},
            "tables": [{"selector": "table", "rows": rows}]}


HEADER = ["Product", "Unit price", "Qty", "Line total"]


def test_correct_cart_passes():
    rows = [HEADER, ["Mug", "12.50 USD", "2", "25.00 USD"], ["Tote", "$18.00", "1", "$18.00"], ["Subtotal", "43.00 USD"]]
    findings, passed = checks.analyze_tables(obs_with_table(rows), 1, None)
    assert findings == []
    assert any("Subtotal" in p for p in passed)


def test_subtotal_mismatch_detected_with_evidence():
    rows = [HEADER, ["Mug", "12.50", "2", "25.00"], ["Subtotal", "12.50"]]
    findings, _ = checks.analyze_tables(obs_with_table(rows), 3, "step-003.jpg")
    assert [f["kind"] for f in findings] == ["business_logic_subtotal"]
    ev = findings[0]["evidence"]
    assert ev["expected"] == "25.00" and ev["actual"] == "12.50" and ev["screenshot"] == "step-003.jpg"


def test_line_total_mismatch_and_arabic_digits():
    rows = [["المنتج", "سعر الوحدة", "الكمية", "الإجمالي"], ["كوب", "١٢٫٥٠", "٢", "١٢٫٥٠"]]
    findings, _ = checks.analyze_tables(obs_with_table(rows), 1, None)
    assert [f["kind"] for f in findings] == ["business_logic_line_total"]


def test_total_with_adjustments_is_not_guessed():
    rows = [HEADER, ["Mug", "10", "1", "10"], ["Shipping", "5"], ["Total", "15"]]
    findings, _ = checks.analyze_tables(obs_with_table(rows), 1, None)
    assert findings == []


def test_fingerprints_are_deterministic_and_language_independent():
    en = [HEADER, ["Mug", "12.50", "2", "25.00"], ["Subtotal", "12.50"]]
    ar = [["المنتج", "سعر الوحدة", "الكمية", "الإجمالي"], ["Mug", "12.50", "2", "25.00"], ["المجموع الفرعي", "12.50"]]
    a, _ = checks.analyze_tables(obs_with_table(en), 1, None)
    b, _ = checks.analyze_tables(obs_with_table(ar, "http://shop.test/cart?lang=ar"), 9, None)
    assert a[0]["fingerprint"] == b[0]["fingerprint"]


def test_required_not_enforced_vs_rejected():
    action = {"variant": "missing", "form_key": "post /checkout [email]", "values": {"#email": ""},
              "omitted_field": {"selector": "#email", "name": "email", "label": "Email *"}}
    accepted = {"submitted": True, "native_validation": {"valid": True},
                "observation": {"url": "http://s/checkout", "signals": {"main_status": 200}, "alerts": []}}
    f, _ = checks.analyze_form_submit(action, accepted, 4)
    assert [x["kind"] for x in f] == ["form_required_not_enforced"]

    rejected = {"submitted": True, "native_validation": {"valid": True},
                "observation": {"url": "http://s/checkout", "signals": {"main_status": 422}, "alerts": ["Email is required."]}}
    f, p = checks.analyze_form_submit(action, rejected, 4)
    assert f == [] and p

    blocked = {"submitted": False, "native_validation": {"valid": False, "novalidate": False},
               "observation": {"url": "http://s/checkout", "signals": {"main_status": None}, "alerts": []}}
    f, p = checks.analyze_form_submit(action, blocked, 4)
    assert f == [] and "browser validation" in p[0]


def test_i18n_crash_is_reported_as_form_error():
    action = {"variant": "i18n", "form_key": "k", "values": {"#n": "ليلى"}}
    res = {"submitted": True, "observation": {"url": "http://s/x", "signals": {"main_status": 500}}}
    f, _ = checks.analyze_form_submit(action, res, 2)
    assert f[0]["kind"] == "form_submit_error" and f[0]["severity"] == "high"
    assert f[0]["evidence"]["values_sent"] == {"#n": "ليلى"}


def test_page_checks_skip_error_pages_for_a11y():
    obs = {"url": "http://s/x", "title": "", "lang": "", "signals": {"main_status": 500}}
    f, _ = checks.analyze_page(obs, 1, is_form_submit=False)
    assert [x["kind"] for x in f] == ["http_5xx"]


def test_rtl_mismatch():
    obs = {"url": "http://s/", "title": "t", "lang": "ar", "dir": "ltr", "signals": {"main_status": 200}}
    f, _ = checks.analyze_page(obs, 1, is_form_submit=False)
    assert [x["kind"] for x in f] == ["i18n_rtl"]


def test_messages_have_matching_placeholders_in_every_language():
    from siteveriq.messages import LANGS, MESSAGES, placeholders

    for key, langs in MESSAGES.items():
        assert set(langs) == set(LANGS), key
        for i in (0, 1):
            assert placeholders(langs["en"][i]) == placeholders(langs["ar"][i]), (key, i)


def test_finding_text_is_rendered_from_message_and_params():
    from siteveriq.checks import analyze_links
    from siteveriq.messages import localized

    [f] = analyze_links([{"url": "https://shop.example/shipping", "status": 404}], {})
    assert (f["title"], f["detail"]) == ("Broken link (HTTP 404)", "Link to /shipping returns HTTP 404.")
    text = localized(f)
    assert (text["en"]["title"], text["en"]["detail"]) == (f["title"], f["detail"])
    assert text["ar"]["title"] == "رابط معطّل (HTTP 404)" and "/shipping" in text["ar"]["detail"]
