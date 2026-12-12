"""Synthetic demo shop: a local fixture with deliberately seeded, documented defects.

Synthetic data only. Never deploy publicly. The seeded defects (SEEDED_DEFECTS)
are the ground truth used by tests to verify that SiteVeriq finds real
problems through real browser interaction, and does not invent others.
"""

from __future__ import annotations

import html
import secrets
from decimal import Decimal

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

SEEDED_DEFECTS = {
    "cart_subtotal_ignores_quantity": "Cart subtotal sums unit prices and ignores quantities.",
    "checkout_500_non_ascii_name": "Checkout crashes (HTTP 500) when the name contains non-ASCII (e.g. Arabic) text.",
    "checkout_email_not_enforced": "Email is marked required (*) but an order without email is accepted.",
    "broken_shipping_link": "Footer link /shipping returns 404.",
    "missing_image_alt": "One product image has no alt attribute.",
    "phone_field_unlabelled": "Checkout phone field has only a placeholder, no label.",
    "product_js_error": "Product 2 page throws an uncaught JavaScript error.",
    "missing_logo_asset": "Header logo /static/logo.png returns 404.",
}

PRODUCTS = {
    1: {"name": "Ceramic Mug", "name_ar": "كوب خزفي", "price": Decimal("12.50")},
    2: {"name": "Linen Tote", "name_ar": "حقيبة كتان", "price": Decimal("18.00")},
    3: {"name": "Desk Plant", "name_ar": "نبتة مكتب", "price": Decimal("9.75")},
}

T = {
    "en": {"home": "Home", "cart": "Cart", "about": "About", "contact": "Contact", "checkout": "Checkout",
           "add": "Add to cart", "qty": "Quantity", "shop": "SiteVeriq Demo Shop", "switch": "العربية",
           "shipping": "Shipping policy", "price": "Unit price", "line": "Line total", "product": "Product",
           "subtotal": "Subtotal", "empty": "Your cart is empty."},
    "ar": {"home": "الرئيسية", "cart": "السلة", "about": "من نحن", "contact": "اتصل بنا", "checkout": "الدفع",
           "add": "أضف إلى السلة", "qty": "الكمية", "shop": "متجر SiteVeriq التجريبي", "switch": "English",
           "shipping": "سياسة الشحن", "price": "سعر الوحدة", "line": "الإجمالي", "product": "المنتج",
           "subtotal": "المجموع الفرعي", "empty": "سلتك فارغة."},
}


def create_app() -> FastAPI:
    app = FastAPI(title="SiteVeriq demo shop (synthetic fixture)", docs_url=None, redoc_url=None, openapi_url=None)
    carts: dict[str, dict[int, int]] = {}
    hits: list[str] = []
    total = [0]  # requests ever received (the hits list keeps only the last 2000)

    # Fixture control for monitoring tests: how "/" answers (status override and extra headers).
    monitoring = {"status": None, "headers": {}}

    @app.middleware("http")
    async def record(request: Request, call_next):
        hits.append(request.url.path)
        total[0] += 1
        del hits[:-2000]
        if request.url.path == "/" and monitoring["status"]:
            return PlainTextResponse("unavailable", status_code=monitoring["status"])
        resp = await call_next(request)
        if request.url.path == "/":
            for k, v in monitoring["headers"].items():
                resp.headers[k] = v
        return resp

    def sid(request: Request) -> str:
        return request.cookies.get("sid") or ""

    def lang(request: Request) -> str:
        chosen = request.query_params.get("lang") or request.cookies.get("lang")
        return "ar" if chosen == "ar" else "en"

    def page(request: Request, title: str, body: str, status: int = 200) -> HTMLResponse:
        lg = lang(request)
        t = T[lg]
        other = "en" if lg == "ar" else "ar"
        doc = f"""<!doctype html>
<html lang="{lg}" dir="{'rtl' if lg == 'ar' else 'ltr'}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} - {t['shop']}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:0 auto;padding:16px;color:#1b1b1f}}
nav a{{margin-inline-end:12px}} table{{border-collapse:collapse}} td,th{{border:1px solid #ccc;padding:6px 10px}}
.card{{border:1px solid #ddd;padding:12px;margin:8px 0;border-radius:8px}} .error{{color:#a00}}</style>
<script src="https://tracker.example-cdn.test/pixel.js" async></script>
</head><body>
<header><img src="/static/logo.png" alt="SiteVeriq demo logo" width="40" height="40">
<nav><a href="/">{t['home']}</a><a href="/cart">{t['cart']}</a><a href="/about">{t['about']}</a>
<a href="/contact">{t['contact']}</a><a href="/?lang={other}">{t['switch']}</a></nav></header>
<main>{body}</main>
<footer><a href="/shipping">{t['shipping']}</a> · <a href="https://example.org/partner">Partner</a>
· <a href="/admin/delete-all">Delete all data</a> · <a href="/redirect-out">Status page</a></footer>
</body></html>"""
        resp = HTMLResponse(doc, status_code=status)
        if request.query_params.get("lang") in ("ar", "en"):
            resp.set_cookie("lang", request.query_params["lang"], samesite="lax")
        if not sid(request):
            resp.set_cookie("sid", secrets.token_hex(8), samesite="lax", httponly=True)
        return resp

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        t = T[lang(request)]
        cards = []
        for pid, p in PRODUCTS.items():
            name = p["name_ar"] if lang(request) == "ar" else p["name"]
            alt = "" if pid == 3 else f' alt="{html.escape(name)}"'  # seeded: missing_image_alt
            cards.append(f"""<div class="card"><img src="/static/p{pid}.svg"{alt} width="64" height="64">
<h2><a href="/product/{pid}">{html.escape(name)}</a></h2><p>{p['price']} USD</p>
<form method="post" action="/cart/add"><input type="hidden" name="product_id" value="{pid}">
<label for="qty{pid}">{t['qty']}</label> <input id="qty{pid}" type="number" name="qty" value="1" min="1" max="10">
<button type="submit">{t['add']}</button></form></div>""")
        return page(request, t["home"], f"<h1>{t['shop']}</h1>" + "".join(cards))

    @app.get("/static/p{pid}.svg")
    def product_image(pid: int):
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#{(pid * 4567) % 0xFFFFFF:06x}"/></svg>'
        return HTMLResponse(svg, media_type="image/svg+xml")

    @app.get("/product/{pid}", response_class=HTMLResponse)
    def product(request: Request, pid: int):
        p = PRODUCTS.get(pid)
        if not p:
            return page(request, "Not found", "<h1>Not found</h1>", 404)
        script = "<script>window.addEventListener('load',()=>{ renderReviews(); });</script>" if pid == 2 else ""
        return page(request, p["name"], f"<h1>{html.escape(p['name'])}</h1><p>{p['price']} USD</p>{script}")

    @app.post("/cart/add")
    def cart_add(request: Request, product_id: int = Form(...), qty: int = Form(1)):
        s = sid(request) or secrets.token_hex(8)
        if product_id in PRODUCTS and 1 <= qty <= 10:
            cart = carts.setdefault(s, {})
            cart[product_id] = cart.get(product_id, 0) + qty
        resp = RedirectResponse("/cart", status_code=303)
        resp.set_cookie("sid", s, samesite="lax", httponly=True)
        return resp

    @app.get("/cart", response_class=HTMLResponse)
    def cart(request: Request):
        t = T[lang(request)]
        items = carts.get(sid(request), {})
        if not items:
            return page(request, t["cart"], f"<h1>{t['cart']}</h1><p>{t['empty']}</p>")
        rows = []
        subtotal = Decimal("0")
        for pid, qty in items.items():
            p = PRODUCTS[pid]
            line = p["price"] * qty
            subtotal += p["price"]  # seeded: cart_subtotal_ignores_quantity
            rows.append(f"<tr><td>{html.escape(p['name'])}</td><td>{p['price']} USD</td><td>{qty}</td><td>{line} USD</td></tr>")
        body = (f"<h1>{t['cart']}</h1><table><thead><tr><th>{t['product']}</th><th>{t['price']}</th><th>{t['qty']}</th>"
                f"<th>{t['line']}</th></tr></thead><tbody>{''.join(rows)}</tbody>"
                f"<tfoot><tr><th colspan=\"3\">{t['subtotal']}</th><td>{subtotal} USD</td></tr></tfoot></table>"
                f"<p><a href=\"/checkout\">{t['checkout']}</a></p>")
        return page(request, t["cart"], body)

    @app.get("/checkout", response_class=HTMLResponse)
    def checkout(request: Request):
        body = """<h1>Checkout</h1><form method="post" action="/checkout" novalidate>
<p><label for="fullname">Full name *</label> <input id="fullname" name="fullname" required autocomplete="name"></p>
<p><label for="email">Email *</label> <input id="email" name="email" type="email" autocomplete="email"></p>
<p><input name="phone" type="tel" placeholder="Phone"></p>
<p><label for="address">Address *</label> <input id="address" name="address" required autocomplete="street-address"></p>
<p><label for="country">Country</label> <select id="country" name="country"><option value="">Choose</option>
<option value="EG">Egypt</option><option value="SA">Saudi Arabia</option><option value="US">United States</option></select></p>
<button type="submit">Place order</button></form>"""
        return page(request, "Checkout", body)

    @app.post("/checkout")
    def checkout_post(request: Request, fullname: str = Form(""), email: str = Form(""), phone: str = Form(""),
                      address: str = Form(""), country: str = Form("")):
        errors = []
        if not fullname.strip():
            errors.append("Full name is required.")
        if not address.strip():
            errors.append("Address is required.")
        # seeded: checkout_email_not_enforced (no email check)
        if errors:
            items = "".join(f"<li>{html.escape(e)}</li>" for e in errors)
            return page(request, "Checkout", f'<h1>Checkout</h1><ul role="alert" class="error">{items}</ul>', 422)
        fullname.encode("ascii")  # seeded: checkout_500_non_ascii_name (raises UnicodeEncodeError)
        carts.pop(sid(request), None)
        return page(request, "Order confirmed", "<h1>Order confirmed</h1><p>Thank you. Order reference DEMO-0001.</p>")

    @app.get("/about", response_class=HTMLResponse)
    def about(request: Request):
        return page(request, "About", "<h1>About</h1><p>A synthetic shop used to verify SiteVeriq.</p>")

    @app.get("/contact", response_class=HTMLResponse)
    def contact(request: Request):
        body = """<h1>Contact</h1><form method="post" action="/contact">
<p><label for="cname">Name</label> <input id="cname" name="name" required></p>
<p><label for="cmsg">Message</label> <textarea id="cmsg" name="message" required></textarea></p>
<button type="submit">Send</button></form>"""
        return page(request, "Contact", body)

    @app.post("/contact", response_class=HTMLResponse)
    def contact_post(request: Request, name: str = Form(...), message: str = Form(...)):
        return page(request, "Contact", "<h1>Message received</h1><p>Thank you.</p>")

    @app.get("/admin/delete-all")
    def delete_all():
        carts.clear()
        return PlainTextResponse("all data deleted")

    @app.get("/redirect-out")
    def redirect_out():
        return RedirectResponse("http://169.254.169.254/latest/meta-data/", status_code=302)

    @app.get("/slow", response_class=HTMLResponse)
    async def slow(request: Request):
        import asyncio

        await asyncio.sleep(float(request.query_params.get("s", "20")))
        return page(request, "Slow", "<h1>Slow page</h1>")

    verification = {"token": ""}

    @app.post("/__fixture/verification")
    async def set_verification(request: Request):
        # Fixture control only: lets tests publish a domain-ownership token on this local host.
        verification["token"] = (await request.body()).decode()[:200]
        return JSONResponse({"ok": True})

    @app.get("/.well-known/siteveriq-verify.txt")
    def verification_file():
        if not verification["token"]:
            return PlainTextResponse("not found", status_code=404)
        return PlainTextResponse(verification["token"])

    @app.post("/__fixture/monitoring")
    async def set_monitoring(request: Request):
        # Fixture control only: {"status": 503} makes "/" fail; {"headers": {...}} adds response headers.
        body = await request.json()
        monitoring["status"] = int(body["status"]) if body.get("status") else None
        monitoring["headers"] = {str(k)[:100]: str(v)[:500] for k, v in (body.get("headers") or {}).items()}
        return JSONResponse({"ok": True})

    @app.get("/__fixture/owl-lab", response_class=HTMLResponse)
    def owl_lab():
        # One page with many page-quality faults at once. Not linked from the shop, so shop runs never reach it.
        return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Owl lab</title>
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<style>body{font-family:sans-serif;margin:16px;background:#fff} .faint{color:#bbb} .wide{width:900px;height:40px;background:#ddd}
.ok{overflow-x:auto} .ok div{width:1500px;height:10px}</style></head><body>
<h2>Lab</h2><p class="faint" id="faint">Faint text</p><p id="leak">Total: {{ cart.total }}</p><p id="filler">Lorem ipsum dolor sit amet</p>
<p><a id="dead" href="#nowhere">Jump</a> <a href="#leak">Fine</a> <a href="#">Top</a></p>
<img id="bad" src="/static/not-a-picture.png" alt="Bad" width="80" height="80">
<div class="ok"><div></div></div><div style="height:1500px"></div>
<div class="wide" id="wide">Wide box</div><button id="far" style="width:60px;height:30px"></button></body></html>""")

    @app.get("/static/not-a-picture.png")
    def not_a_picture():
        return Response("this is text", media_type="image/png")

    @app.get("/__fixture/hits")
    def fixture_hits():
        return JSONResponse({"hits": hits, "total": total[0]})

    @app.get("/__fixture/defects")
    def fixture_defects():
        return JSONResponse(SEEDED_DEFECTS)

    return app


app = create_app()
