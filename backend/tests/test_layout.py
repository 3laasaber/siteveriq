"""Texts over each other, cut texts and pages that are too wide, at three widths in the real browser. Usual designs are left alone."""
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from siteveriq.checks_audit import analyze_mobile
from siteveriq.worker_client import WorkerProcess

from .conftest import _free_port
from .test_audit import OBS

CSS = "<meta name=viewport content='width=device-width'><style>body{margin:20px;font:16px sans-serif} p{margin:0} .rel{position:relative} .abs{position:absolute;top:0;left:0}</style>"
CLEAN = {
    "plain": "<h1>Garden tools</h1><p>Spades and rakes for every season.</p><button>Add to basket</button>",
    "tight": "<h1 style='line-height:1;font-size:40px;width:300px'>Garden tools for every season</h1><p style='line-height:1'>Right below it</p>",
    "arabic": "<div dir=rtl lang=ar><h1 style='line-height:1.1'>أدوات الحديقة لكل المواسم</h1><p style='line-height:1.1'>مجارف ومقصات بأسعار مناسبة للجميع</p></div>",
    "menu": "<p>Spades and rakes for every season</p><div class=rel><p>Text below the menu</p><div class=abs style='background:#fff'><a href=#a>Orders list</a></div></div>",
    "hidden-menu": "<div class=rel><p>Text below the menu</p><div class=abs style='opacity:0'>Orders and returns</div><div class=abs style='visibility:hidden'>Account pages</div></div>",
    "sticky": "<div style='position:fixed;top:20px'>Top line of the shop</div><p>Text that slides below it</p><p style='height:2000px'>",
    "ellipsis": "<p style='width:120px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis'>A very long product name that goes on</p>",
    "clamp": "<p style='width:160px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden'>A very long description of a product that goes on and on over many lines</p>",
    "folded": "<div style='height:50px;overflow:hidden'><p>A very long description of a product that goes on.</p><p>And a second paragraph.</p><p>And a third.</p></div><button>Read more</button>",
    "slides": "<div style='width:300px;overflow:hidden;display:flex'><div style='flex:0 0 300px'>First slide</div><div style='flex:0 0 300px'>Second slide</div></div>",
    "scroller": "<div style='overflow-x:auto;width:200px'><div style='width:900px'>A wide table in a box that scrolls on its own, so nothing is lost</div></div>",
    "moving": "<style>@keyframes m{to{transform:translateX(-50%)}}</style><div style='width:150px;overflow:hidden'><p style='white-space:nowrap;animation:m 9s infinite'>Free delivery this week for all orders</p></div>",
    "outline": "<h1 class=rel>Sale<span class=abs style='left:2px;color:#888'>Sale</span></h1>",
    "reader-only": "<button><span style='position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)'>Remove the lamp from the basket</span>x</button>",
}
FAULTY = {
    "over": "<div class=rel><p>Garden spade with a long handle</p><p class=abs>Price 45.00 a piece</p></div>",
    "over-arabic": "<div class=rel dir=rtl><p>مجرفة حديقة بيد طويلة</p><p class=abs style='left:auto;right:0'>السعر ٤٥ للقطعة</p></div>",
    "over-phone": "<style>@media(max-width:500px){.p{margin-top:-19px}}</style><p>Garden spade with a long handle</p><p class=p>Price 45.00 a piece</p>",
    "cut-side": "<button style='width:90px;overflow:hidden;white-space:nowrap;text-align:left'>Continue to payment</button>",
    "cut-below": "<h2 style='width:200px;height:24px;overflow:hidden;font-size:20px'>Opening hours during the summer holidays</h2>",
    "tablet": "<style>.w{width:300px}@media(min-width:600px) and (max-width:1000px){.w{width:1100px}}</style><div class=w style='background:#eee'>Wide only on a tablet</div>",
    "wide": "<div style='width:1000px;background:#eee'>Too wide for both</div>",
}


@pytest.fixture(scope="module")
def look(tmp_path_factory):
    app, pages = FastAPI(), CLEAN | FAULTY
    app.get("/{name}")(lambda name: HTMLResponse(f"<!doctype html><html lang=en><title>{name}</title>{CSS}{pages.get(name, '')}<p style='height:900px'>"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    w, base, folder = WorkerProcess(), f"http://127.0.0.1:{port}", tmp_path_factory.mktemp("layout")
    w.call({"cmd": "init", "config": {"origin": base, "host_resolver_rules": "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "artifact_dir": str(folder), "agent": True}}, 30)

    def go(name):
        assert w.call({"cmd": "act", "op": "goto", "value": f"{base}/{name}"}, 30)["ok"]
        got = w.call({"cmd": "mobile"}, 60)
        assert got["ok"], got
        found = analyze_mobile(got["mobile"], OBS, 1)
        for f in found:
            s = f["evidence"]["spot"]
            assert (folder / s["shot"]).stat().st_size > 1000 and s["w"] > 0 and s["h"] > 0
        return found, got["mobile"]
    yield go
    w.close()
    server.should_exit = True


@pytest.mark.browser
@pytest.mark.parametrize("name", CLEAN)
def test_usual_designs_are_left_alone(look, name):
    found, raw = look(name)
    assert found == [], raw


@pytest.mark.browser
@pytest.mark.parametrize("name,kind,widths", [("over", "text_overlap", 3), ("over-arabic", "text_overlap", 3), ("over-phone", "text_overlap", 1),
                                              ("cut-side", "text_cut", 3), ("cut-below", "text_cut", 3)])
def test_texts_that_cannot_be_read_are_found_with_a_picture(look, name, kind, widths):
    found, raw = look(name)
    assert [(f["kind"], f["params"]["widths"]) for f in found] == [(kind, widths)], raw
    assert found[0]["evidence"]["spot"]["device"] == ("phone" if widths == 1 else "desktop")


@pytest.mark.browser
def test_a_page_that_is_too_wide_is_one_fault(look):
    for name, kind, device in (("tablet", "tablet_overflow", "tablet"), ("wide", "mobile_overflow", "phone")):
        found, raw = look(name)
        assert [f["kind"] for f in found] == [kind] and found[0]["evidence"]["spot"]["device"] == device, raw


def test_one_header_on_many_pages_is_one_fault():
    x = {"kind": "cut", "text": "Order 1042 details", "px": 20, "way": "side", "selector": "h1", "devices": ["phone"], "width": 390}
    a, b = (analyze_mobile({"layout": [{**x, "text": t}]}, OBS | {"url": u}, 1)[0] for t, u in ((x["text"], "https://shop.example/1"), ("Order 7 details", "https://shop.example/2")))
    assert a["fingerprint"] == b["fingerprint"] and "spot" not in a["evidence"]
