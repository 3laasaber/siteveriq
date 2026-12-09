"""The product is presented as IronEye, while identifiers that customers or their systems depend on keep
their names."""

import inspect

from siteveriq import brand, domains, mailer, monitoring


def test_customer_mail_uses_the_product_name():
    for m in (mailer.verify_mail("a@x.test", "http://l"), mailer.reset_mail("a@x.test", "http://l"),
              mailer.invite_mail("a@x.test", "Org", "Ann", "http://l")):
        assert brand.BRAND in m.subject + m.text and "SiteVeriq" not in m.subject + m.text


def test_protocol_identifiers_are_unchanged_for_compatibility():
    # Published proofs, customers' allow-lists and webhook senders keep working after the rename.
    assert domains.HTTP_PATH == "/.well-known/siteveriq-verify.txt" and domains.TXT_VALUE.startswith("siteveriq-verify=")
    assert monitoring.USER_AGENT.startswith("SiteVeriq-Monitor/")
    assert "SiteVeriq-Verification/1" in inspect.getsource(domains.fetch_pinned)


def test_automatic_events_recorded_before_the_rename_display_the_new_name():
    assert brand.actor_display("SiteVeriq", None) == brand.BRAND
    assert brand.actor_display("system", None) == brand.BRAND
    assert brand.actor_display("SiteVeriq", "user-1") == "SiteVeriq"  # a person who chose that display name
    assert brand.actor_display("Ann", "user-1") == "Ann"
