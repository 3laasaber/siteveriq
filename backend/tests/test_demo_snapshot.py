"""The landing page's demo is exported from a real run; a seeded defect that no finding shows is reported as
missed, never as caught."""

from siteveriq.demo_snapshot import DEFECT_FINDINGS, match


def finding(kind, fp, **extra):
    return {"kind": kind, "fingerprint": fp, "url": extra.get("url"), "evidence": extra.get("evidence", {})}


def test_every_seeded_defect_has_a_matching_rule():
    from demo_shop.app import SEEDED_DEFECTS as DEFECTS
    assert set(DEFECTS) == set(DEFECT_FINDINGS)


def test_a_defect_without_its_finding_is_exported_as_missed():
    defects = {"broken_shipping_link": "Footer link /shipping returns 404.",
               "missing_logo_asset": "Header logo /static/logo.png returns 404.",
               "product_js_error": "Product 2 throws."}
    found = [finding("broken_link", "a", url="http://shop/shipping"),
             finding("broken_resource", "b", evidence={"url": "http://shop/static/other.png"})]
    out = {d["key"]: d for d in match(defects, found)}
    assert out["broken_shipping_link"] == {"key": "broken_shipping_link", "description": defects["broken_shipping_link"],
                                           "found": True, "finding": "a"}
    # A 404 for a different file is not the seeded logo defect, and nothing showed the JS error.
    assert out["missing_logo_asset"]["found"] is False and out["missing_logo_asset"]["finding"] is None
    assert out["product_js_error"]["found"] is False


def test_the_committed_snapshot_is_complete_and_consistent():
    import json
    from pathlib import Path

    web = Path(__file__).resolve().parents[2] / "web" / "public" / "demo"
    snap = json.loads((web / "snapshot.json").read_text())
    import hashlib
    steps = {s["screenshot"]: s for s in snap["steps"] if s["screenshot"]}
    for f in snap["findings"]:
        shot = f["evidence"].get("screenshot")
        if shot:  # every screenshot a finding points to is shipped, and still matches its recorded hash
            assert hashlib.sha256((web / shot).read_bytes()).hexdigest() == steps[shot]["screenshot_sha256"]
    assert {d["key"] for d in snap["defects"]} == set(DEFECT_FINDINGS)
    assert snap["cost"]["ai_usd"] == 0 and snap["run"]["usage"]["ai_calls"] == 0
