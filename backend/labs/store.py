"""Store lab: Northlane, an outdoor clothing and equipment shop (server-rendered pages)."""

import re
from datetime import date
from types import SimpleNamespace
from urllib.parse import urlencode, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

from labs.kit import LOOSE_CSP, STRICT_CSP, Lab, e, fields, go, local_path, sess, valid_email

CATEGORIES = {"jackets": "Jackets", "footwear": "Footwear", "packs": "Packs", "camp": "Camp"}
CLOTHES = ["XS", "S", "M", "L", "XL"]
SHOES = ["39", "40", "41", "42", "43", "44", "45"]
SWATCH = {"Moss": "#5d7048", "Slate": "#4d5c68", "Rust": "#a9532f", "Sand": "#c3a878", "Ink": "#26323f",
          "Ochre": "#c78d2b"}
# slug, name, category, price in cents, colours, options, added, in stock, short text
CATALOGUE = [
    ("alder-rain-jacket", "Alder Rain Jacket", "jackets", 14900, "Moss Slate", CLOTHES, "2026-02-11", 1,
     "Three-layer waterproof shell with a hood that turns with your head."),
    ("birch-down-jacket", "Birch Down Jacket", "jackets", 21900, "Ink Rust", CLOTHES, "2026-01-20", 1,
     "Responsibly sourced 700-fill down for cold, dry days."),
    ("cinder-fleece-jacket", "Cinder Fleece Jacket", "jackets", 8900, "Slate Sand", CLOTHES, "2025-11-03", 1,
     "Mid-weight grid fleece that breathes on the climb."),
    ("drift-wind-shell", "Drift Wind Shell", "jackets", 7450, "Ochre Ink", CLOTHES, "2026-03-02", 1,
     "Packs into its own pocket and weighs 140 g."),
    ("ember-insulated-vest", "Ember Insulated Vest", "jackets", 9800, "Rust Moss", CLOTHES, "2025-10-14", 1,
     "Recycled synthetic fill with stretch side panels."),
    ("fjord-parka", "Fjord Parka", "jackets", 32900, "Ink Moss", CLOTHES, "2026-01-08", 1,
     "A long insulated parka for town and trail."),
    ("granite-hiking-boot", "Granite Hiking Boot", "footwear", 18900, "Sand Slate", SHOES, "2026-02-25", 1,
     "Full-grain leather with a waterproof lining and firm ankle support."),
    ("harrier-trail-shoe", "Harrier Trail Shoe", "footwear", 12900, "Rust Slate", SHOES, "2026-03-10", 1,
     "Low, light and grippy for fast days on rough ground."),
    ("isle-approach-shoe", "Isle Approach Shoe", "footwear", 13900, "Ochre Ink", SHOES, "2025-12-01", 1,
     "Sticky rubber toe cap for scrambling to the crag."),
    ("juniper-camp-slipper", "Juniper Camp Slipper", "footwear", 4900, "Moss Rust", SHOES, "2025-09-19", 1,
     "Warm feet at the end of a long day."),
    ("kestrel-winter-boot", "Kestrel Winter Boot", "footwear", 22900, "Ink Sand", SHOES, "2025-10-30", 1,
     "Insulated to -25 C with a studded outsole."),
    ("larch-day-pack", "Larch 22 L Day Pack", "packs", 8450, "Moss Ochre", ["One size"], "2026-02-02", 1,
     "A tidy pack with a sleeve for water or a laptop."),
    ("moraine-trekking-pack", "Moraine 48 L Trekking Pack", "packs", 19900, "Slate Rust", ["S/M", "M/L"], "2026-03-15", 1,
     "Adjustable back length and a hip belt that carries the load."),
    ("north-dry-bag", "North 12 L Dry Bag", "packs", 2400, "Ochre Slate", ["One size"], "2025-08-22", 1,
     "Roll-top closure with taped seams."),
    ("otter-hip-pack", "Otter Hip Pack", "packs", 3900, "Rust Ink", ["One size"], "2025-11-27", 1,
     "Room for a phone, keys and a snack."),
    ("pine-travel-duffel", "Pine 60 L Travel Duffel", "packs", 15900, "Ink Moss", ["One size"], "2025-12-18", 1,
     "Carry it as a holdall or wear it as a rucksack."),
    ("quarry-two-person-tent", "Quarry Two-Person Tent", "camp", 38900, "Moss Ochre", ["One size"], "2026-03-20", 1,
     "Two doors, two porches and a five-minute pitch."),
    ("ridge-sleeping-bag", "Ridge Sleeping Bag", "camp", 17900, "Slate Rust", ["Regular", "Long"], "2026-01-30", 1,
     "Comfortable to -4 C with a two-way zip."),
    ("spruce-enamel-mug", "Spruce Enamel Mug", "camp", 1450, "Moss Sand", ["One size"], "2025-07-11", 1,
     "Holds 350 ml and shrugs off knocks."),
    ("tarn-gas-stove", "Tarn Gas Stove", "camp", 6900, "Slate Ink", ["One size"], "2025-09-05", 1,
     "Boils a litre in under four minutes."),
    ("upland-sleeping-mat", "Upland Sleeping Mat", "camp", 9950, "Ochre Slate", ["Regular", "Long"], "2025-10-02", 0,
     "Self-inflating foam, 6 cm thick."),
    ("vale-head-torch", "Vale Head Torch", "camp", 4450, "Ink Rust", ["One size"], "2026-02-18", 1,
     "400 lumens, a red night mode and USB-C charging."),
]
REVIEWS = {
    "alder-rain-jacket": [(5, "Priya N.", "Two weeks of Scottish drizzle and still dry."),
                          (4, "Tom H.", "Great shell. Sleeves are a little long."), (5, "Ana R.", "Best hood I have owned.")],
    "granite-hiking-boot": [(4, "Jonas K.", "Needed a week to break in, now perfect."), (5, "Lily S.", "Dry feet all winter.")],
    "larch-day-pack": [(5, "Omar F.", "Right size for work and the hills."), (3, "Beth W.", "I would like a hip belt.")],
}
COUPONS = {"TRAIL10": 10}
COUNTRIES = ["Canada", "Ireland", "United Kingdom", "United States"]
MONTHS = ("January February March April May June July August September October November December").split()

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#24402f"/>'
        '<path d="M5 24 13 9l5 9 3-5 6 11z" fill="#f3ead7"/></svg>')
SHAPES = {
    "jackets": '<path d="M150 90l-48 26-30 118 34 10 14-58v124h160V186l14 58 34-10-30-118-48-26c-10 22-90 22-100 0z" fill="{a}"/>'
               '<path d="M200 106v204" stroke="{b}" stroke-width="5"/><path d="M150 90c10 34 90 34 100 0l-14-22h-72z" fill="{b}"/>'
               '<path d="M138 232h38M224 232h38" stroke="{b}" stroke-width="5"/>',
    "footwear": '<path d="M96 118h92l12 74c30 20 92 22 112 56v24H92z" fill="{a}"/><path d="M84 272h236v20H84z" fill="{b}"/>'
                '<path d="M178 146h22M182 166h24M188 186h26" stroke="{b}" stroke-width="7"/>',
    "packs": '<path d="M160 84c0-40 80-40 80 0" fill="none" stroke="{b}" stroke-width="12"/>'
             '<rect x="112" y="82" width="176" height="230" rx="44" fill="{a}"/><rect x="138" y="196" width="124" height="88" rx="14" fill="{b}"/>'
             '<path d="M112 142h176" stroke="{b}" stroke-width="8"/>',
    "camp": '<path d="M200 84 52 306h296z" fill="{a}"/><path d="M200 150l-54 156h108z" fill="{b}"/><path d="M200 84v66" stroke="{b}" stroke-width="5"/>',
    "spruce-enamel-mug": '<rect x="110" y="120" width="150" height="170" rx="16" fill="{a}"/><path d="M260 152c56-6 56 96 0 92" fill="none" stroke="{a}" stroke-width="18"/>'
                         '<path d="M106 122h158" stroke="{b}" stroke-width="12"/>',
    "tarn-gas-stove": '<rect x="140" y="200" width="120" height="104" rx="18" fill="{a}"/><path d="M190 200v-44h20v44" fill="{b}"/><path d="M120 140h160M136 140l20 24M264 140l-20 24" stroke="{b}" stroke-width="12"/>',
    "vale-head-torch": '<path d="M70 190c40-90 220-90 260 0" fill="none" stroke="{a}" stroke-width="26"/><rect x="150" y="150" width="100" height="84" rx="20" fill="{b}"/><circle cx="200" cy="192" r="26" fill="#fff3c4"/>',
    "ridge-sleeping-bag": '<path d="M140 80h120c30 70 20 170-10 236H150c-30-66-40-166-10-236z" fill="{a}"/><path d="M160 96h80v56h-80z" fill="{b}"/><path d="M250 160v150" stroke="{b}" stroke-width="5"/>',
    "upland-sleeping-mat": '<rect x="130" y="70" width="140" height="250" rx="22" fill="{a}"/><path d="M146 120h108M146 160h108M146 200h108M146 240h108M146 280h108" stroke="{b}" stroke-width="6"/>',
}


def money(cents: int) -> str:
    return f"-${-cents / 100:,.2f}" if cents < 0 else f"${cents / 100:,.2f}"


def long_date(d: date) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def seed():
    products = {}
    for slug, name, cat, price, colours, options, added, stock, text in CATALOGUE:
        products[slug] = SimpleNamespace(slug=slug, name=name, category=cat, price=price, colours=colours.split(),
                                         options=options, added=added, stock=bool(stock), text=text)

    def user(uid, name, email, password, phone, address, city, postcode, country):
        return SimpleNamespace(id=uid, name=name, email=email, password=password, phone=phone, address=address,
                               city=city, postcode=postcode, country=country)

    users = [
        user(1, "Mara Ellison", "mara@northlane.example", "Trail-2026!", "+1 503 555 0142", "18 Alder Street", "Portland", "97205", "United States"),
        user(2, "Colin Hurst", "colin@northlane.example", "Summit-2026!", "+44 20 7946 0133", "4 Canal Row", "Leeds", "LS1 4AP", "United Kingdom"),
    ]

    def order(no, uid, placed, status, lines, shipping, discount=0):
        u = users[uid - 1]
        rows = [dict(slug=s, name=products[s].name, option=o, colour=c, qty=q, price=products[s].price) for s, o, c, q in lines]
        goods = sum(r["qty"] * r["price"] for r in rows)
        return dict(no=no, user=uid, placed=date.fromisoformat(placed), status=status, lines=rows, goods=goods,
                    discount=discount, shipping=shipping, total=goods - discount + shipping, name=u.name, email=u.email,
                    address=u.address, city=u.city, postcode=u.postcode, country=u.country, method="Standard", card="4242")

    orders = [
        order("NL-10482", 1, "2026-03-04", "Delivered", [("cinder-fleece-jacket", "M", "Slate", 1)], 795),
        order("NL-10497", 2, "2026-03-19", "Delivered", [("granite-hiking-boot", "43", "Sand", 1), ("spruce-enamel-mug", "One size", "Moss", 2)], 0),
        order("NL-10533", 1, "2026-05-21", "Delivered", [("larch-day-pack", "One size", "Moss", 1), ("vale-head-torch", "One size", "Ink", 1)], 0),
        order("NL-10560", 2, "2026-06-15", "Returned", [("drift-wind-shell", "L", "Ochre", 1)], 795),
        order("NL-10608", 1, "2026-07-09", "Dispatched", [("ridge-sleeping-bag", "Regular", "Slate", 1)], 0),
    ]
    return SimpleNamespace(products=products, users=users, orders=orders, next_no=10641, messages=[], subscribers=[])


def create_app(fixed: bool = False):
    lab = Lab("store", fixed, "northlane_sid", seed, ICON, STRICT_CSP if fixed else LOOSE_CSP)
    app = lab.app
    css, js = lab.asset("store.css", "shop.css"), lab.asset("store.js", "shop.js")

    def me(request):
        uid = sess(request).get("uid")
        return next((u for u in lab.db.users if u.id == uid), None)

    def bag(request):
        return sess(request).get("bag", [])

    def page(request, title, body, status=200, q="", description=""):
        u, s = me(request), sess(request)
        note = s.pop("note", None)
        count = sum(line["qty"] for line in bag(request))
        nav = "".join(f'<li><a href="/shop?category={c}">{n}</a></li>' for c, n in CATEGORIES.items())
        account = (f'<a href="/account">Hello, {e(u.name.split()[0])}</a>' if u else '<a href="/signin">Sign in</a>')
        flash = f'<p class="notice" role="status">{e(note)}</p>' if note else ""
        return HTMLResponse(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | Northlane</title>
<meta name="description" content="{e(description or 'Jackets, boots, packs and camping equipment for people who go out in all weathers.')}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml">
<link rel="stylesheet" href="{css}">
<script src="{js}" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<p class="promo">Free standard delivery on orders of $100 or more</p>
<header class="masthead">
  <div class="wrap masthead__row">
    <button class="masthead__menu" type="button" aria-expanded="false" aria-controls="site-nav">Menu</button>
    <a class="logo" href="/">Northlane</a>
    <form class="finder" action="/shop" method="get" role="search">
      <label class="hidden" for="finder-q">Search products</label>
      <input id="finder-q" type="search" name="q" value="{e(q)}" placeholder="Search jackets, boots, tents">
      <button type="submit">Search</button>
    </form>
    <div class="masthead__links">{account}<a href="/bag">Bag ({count})</a></div>
  </div>
  <nav class="wrap" id="site-nav" aria-label="Departments"><ul class="departments"><li><a href="/shop">Shop all</a></li>{nav}</ul></nav>
</header>
<main id="main" class="wrap">{flash}{body}</main>
<footer class="footer">
  <div class="wrap footer__grid">
    <div><h2>Help</h2><ul><li><a href="/help/delivery">Delivery</a></li><li><a href="/help/returns">Returns</a></li><li><a href="/help/sizing">Size guide</a></li><li><a href="/help/contact">Contact us</a></li></ul></div>
    <div><h2>Your account</h2><ul><li><a href="/account">Overview</a></li><li><a href="/account/orders">Orders</a></li><li><a href="/bag">Bag</a></li></ul></div>
    <form method="post" action="/newsletter" class="footer__news">
      <h2>Trail notes</h2>
      <label for="news-email">One email a month: new arrivals and repair tips.</label>
      <div class="inline"><input id="news-email" type="email" name="email" autocomplete="email" required><button type="submit">Subscribe</button></div>
    </form>
  </div>
  <p class="wrap footer__legal">© 2026 Northlane Supply Co. Prices include sales tax.</p>
</footer>
</body>
</html>""", status)

    def missing(request):
        return page(request, "Page not found", '<section class="plain"><h1>We could not find that page</h1>'
                    '<p>The address may have changed. Try the <a href="/shop">full range</a> or the search above.</p></section>', 404)

    def crashed(request, error):
        return page(request, "Something went wrong", '<section class="plain"><h1>Something went wrong</h1>'
                    '<p>Our server could not complete this request. Please try again later.</p><p><a href="/">Back to the home page</a></p></section>', 500)

    lab.not_found, lab.crash_page = missing, crashed

    def card(p, level=2):
        alt = f' alt="{e(p.name)} in {p.colours[0].lower()}"' if fixed else ""
        badge = "" if p.stock else '<span class="card__badge">Sold out</span>'
        return (f'<li class="card"><a class="card__photo" href="/product/{p.slug}"><img src="/media/{p.slug}-1.svg" width="400" height="400" loading="lazy"{alt}>{badge}</a>'
                f'<h{level} class="card__name"><a href="/product/{p.slug}">{e(p.name)}</a></h{level}><p class="card__price">{money(p.price)}</p>'
                f'<p class="card__colours">{" / ".join(p.colours)}</p></li>')

    @app.get("/media/{file}")
    async def media(file: str, request: Request):
        m = re.fullmatch(r"([a-z0-9-]+)-([123])\.svg", file)
        p = m and lab.db.products.get(m[1])
        if not p:
            return missing(request)
        n = int(m[2])
        a, b = SWATCH[p.colours[0]], SWATCH[p.colours[1]]
        if n == 2:
            a, b = b, a
        shape = SHAPES.get(p.slug, SHAPES[p.category]).format(a=a, b=b)
        view = "90 90 220 220" if n == 3 else "0 0 400 400"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"><rect width="400" height="400" fill="#ebe5d8"/>'
               f'<ellipse cx="200" cy="322" rx="140" ry="14" fill="#d6cdb9"/>{shape}</svg>')
        return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/")
    async def home(request: Request):
        new = sorted(lab.db.products.values(), key=lambda p: p.added, reverse=True)[:5]
        tiles = "".join(f'<li><a href="/shop?category={c}"><span>{n}</span>{sum(p.category == c for p in lab.db.products.values())} products</a></li>' for c, n in CATEGORIES.items())
        cards = "".join(card(p, 3).replace('loading="lazy">', f'loading="lazy" alt="{e(p.name)}">') for p in new)
        return page(request, "Outdoor clothing and equipment", f"""
<section class="hero"><div><h1>Made for the walk home in the rain</h1>
<p>Clothing and equipment that we use, repair and stand behind.</p><a class="btn" href="/shop?category=jackets">See the jackets</a></div>
<img src="/media/quarry-two-person-tent-1.svg" width="400" height="400" alt="A two-person tent in moss green"></section>
<ul class="tiles">{tiles}</ul>
<h2>New this season</h2><ul class="grid">{cards}</ul>
<aside class="offer"><h2>10% off, all year</h2><p>Use code <strong>TRAIL10</strong> in your bag for 10% off everything in it.</p></aside>""")

    def cents(value):
        """Price typed by a visitor, in cents; None when it is not a number."""
        try:
            number = float(value.replace("$", "").replace(",", "."))
        except ValueError:
            return None
        return round(number * 100) if 0 <= number < 1e6 else None

    @app.get("/shop")
    async def shop(request: Request):
        qp = request.query_params
        q, category, sort = qp.get("q", "").strip(), qp.get("category", ""), qp.get("sort", "newest")
        low, high = qp.get("min", "").strip(), qp.get("max", "").strip()
        category = category if category in CATEGORIES else ""
        found, warn = list(lab.db.products.values()), ""
        if q:
            if fixed:
                words = [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"\w+", q.lower())]
                found = [p for p in found if words and all(w in f"{p.name} {p.text} {p.category} {' '.join(p.colours)}".lower() for w in words)]
            else:
                found = [p for p in found if q in p.name]
        if fixed:
            lo, hi = cents(low) if low else None, cents(high) if high else None
            if (low and lo is None) or (high and hi is None):
                warn = '<p class="field-error" role="alert">Enter prices as numbers, for example 49.50.</p>'
        else:
            lo, hi = int(low) * 100 if low else None, int(high) * 100 if high else None
        if lo is not None:
            found = [p for p in found if p.price >= lo]
        if category:
            found = [p for p in found if p.category == category]
            if fixed and hi is not None:
                found = [p for p in found if p.price <= hi]
        elif hi is not None:
            found = [p for p in found if p.price <= hi]
        order = {"newest": (lambda p: p.added, True), "price-asc": (lambda p: p.price, False),
                 "price-desc": (lambda p: p.price, True), "name": (lambda p: p.name, False)}
        sort = sort if sort in order else "newest"
        found.sort(key=order[sort][0], reverse=order[sort][1])
        pages = max(1, -(-len(found) // 9))
        number = min(max(int(qp.get("page")) if qp.get("page", "").isdecimal() else 1, 1), pages)
        shown = found[(number - 1) * 9:number * 9]

        def link(**change):
            now = {"q": q, "category": category, "min": low, "max": high, "sort": sort, **change}
            return e("/shop?" + urlencode({k: v for k, v in now.items() if v}))

        options = "".join(f'<option value="{c}"{" selected" if c == category else ""}>{n}</option>' for c, n in CATEGORIES.items())
        sorts = "".join(f'<option value="{k}"{" selected" if k == sort else ""}>{n}</option>' for k, n in
                        [("newest", "Newest"), ("price-asc", "Price: low to high"), ("price-desc", "Price: high to low"), ("name", "Name")])
        if q:
            heading = f"Results for “{e(q) if fixed else q}”"
        else:
            heading = CATEGORIES.get(category, "All products")
        pager = ""
        if pages > 1:
            pager = '<nav class="pager" aria-label="Pages">' + "".join(
                f'<a href="{link(page=n)}"{" aria-current=page" if n == number else ""}>{n}</a>' for n in range(1, pages + 1)) + "</nav>"
        listing = f'<ul class="grid">{"".join(card(p) for p in shown)}</ul>{pager}' if shown else (
            '<p class="empty">Nothing matches. Try fewer words, or <a href="/shop">see everything</a>.</p>')
        return page(request, "Shop" if q else heading, f"""
<div class="listing"><aside class="filters"><form action="/shop" method="get">
<h2>Filter</h2>{f'<input type="hidden" name="q" value="{e(q)}">' if q else ''}
<label for="f-cat">Category</label><select id="f-cat" name="category"><option value="">All categories</option>{options}</select>
<div class="pair"><div><label for="f-min">Min price ($)</label><input id="f-min" name="min" inputmode="decimal" value="{e(low)}"></div>
<div><label for="f-max">Max price ($)</label><input id="f-max" name="max" inputmode="decimal" value="{e(high)}"></div></div>{warn}
<label for="f-sort">Sort by</label><select id="f-sort" name="sort">{sorts}</select>
<button class="btn btn--wide" type="submit">Apply</button><a class="filters__clear" href="/shop">Clear filters</a></form></aside>
<section><h1>{heading}</h1><p class="listing__count">{len(found)} product{"" if len(found) == 1 else "s"}</p>{listing}</section></div>""", q=q)

    @app.get("/product/{slug}")
    async def product(slug: str, request: Request):
        p = lab.db.products.get(slug)
        if not p:
            return missing(request)
        views = ["Front", "Reverse colours", "Close-up"]
        thumbs = "".join(f'<li><button type="button" class="thumb{" is-active" if n == 1 else ""}" data-full="/media/{slug}-{n}.svg" data-alt="{e(p.name)}, {views[n - 1].lower()}">'
                         f'<img src="/media/{slug}-{n}.svg" width="80" height="80" alt="{views[n - 1]}"></button></li>' for n in (1, 2, 3))
        colours = "".join(f'<label class="choice"><input type="radio" name="colour" value="{c}"{" checked" if i == 0 else ""}><span>{c}</span></label>' for i, c in enumerate(p.colours))
        sizes = "".join(f'<label class="choice"><input type="radio" name="option" value="{e(o)}"{" checked" if i == 0 else ""}><span>{e(o)}</span></label>' for i, o in enumerate(p.options))
        guide = "/help/sizing" if fixed else "/help/size-chart"
        reviews = REVIEWS.get(slug, [])
        if reviews:
            mean = sum(r[0] for r in reviews) / len(reviews)
            text = f"<p>{mean:.1f} out of 5 from {len(reviews)} reviews</p>" + "".join(
                f'<blockquote><p>{e(t)}</p><footer>{e(who)}, {stars} out of 5</footer></blockquote>' for stars, who, t in reviews)
        else:
            text = "<p>No reviews yet.</p>"
        buy = '<button class="btn" type="submit">Add to bag</button>' if p.stock else '<button class="btn" type="submit" disabled>Sold out</button>'
        return page(request, p.name, f"""
<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> / <a href="/shop?category={p.category}">{CATEGORIES[p.category]}</a> / {e(p.name)}</nav>
<article class="product"><div class="gallery"><figure class="gallery__stage"><img src="/media/{slug}-1.svg" width="400" height="400" alt="{e(p.name)}, front"></figure>
<ul class="gallery__thumbs">{thumbs}</ul></div>
<div class="product__info"><h1>{e(p.name)}</h1><p class="product__price">{money(p.price)}</p><p>{e(p.text)}</p>
<form method="post" action="/bag/add"><input type="hidden" name="slug" value="{slug}">
<fieldset><legend>Colour</legend>{colours}</fieldset><fieldset><legend>Size</legend>{sizes}</fieldset>
{f'<p><a href="{guide}">Size guide</a></p>' if len(p.options) > 1 else ''}
<div class="qty"><label for="qty">Quantity</label><button type="button" data-step="-1" aria-label="Fewer">-</button><input id="qty" name="qty" type="number" min="1" max="10" value="1"><button type="button" data-step="1" aria-label="More">+</button></div>
{buy}</form>
<details><summary>Delivery and returns</summary><p>Standard delivery takes 3 to 5 working days. Send anything back within 60 days.</p></details></div></article>
<section class="reviews"><h2>Reviews</h2>{text}</section>""", description=p.text)

    @app.post("/bag/add")
    async def bag_add(request: Request):
        f = await fields(request)
        p = lab.db.products.get(f.get("slug", ""))
        if not p:
            return missing(request)
        s = sess(request)
        qty = int(f["qty"]) if f.get("qty", "").isdecimal() else 0
        if not p.stock or not 1 <= qty <= 10 or f.get("option") not in p.options or f.get("colour") not in p.colours:
            s["note"] = "Choose a colour, a size and a quantity from 1 to 10."
            return go(f"/product/{p.slug}")
        option = f["option"] if fixed else p.options[0]
        lines = s.setdefault("bag", [])
        same = next((x for x in lines if (x["slug"], x["option"], x["colour"]) == (p.slug, option, f["colour"])), None)
        if same:
            same["qty"] = min(10, same["qty"] + qty)
        else:
            lines.append({"slug": p.slug, "option": option, "colour": f["colour"], "qty": qty})
        s["note"] = f"{p.name} is in your bag."
        return go("/bag")

    def totals(request):
        s = sess(request)
        rows = [(x, lab.db.products[x["slug"]]) for x in bag(request)]
        goods = sum(x["qty"] * p.price for x, p in rows)
        percent = COUPONS.get(s.get("code", ""), 0)
        if fixed:
            discount = round(goods * percent / 100)
        else:
            discount = sum(round(p.price * percent / 100) for _, p in rows)
        express = s.get("delivery") == "express"
        if not rows:
            shipping = 0
        elif express:
            shipping = 1495
        else:
            shipping = 0 if goods >= (10000 if fixed else 15000) else 795
        return SimpleNamespace(rows=rows, goods=goods, discount=discount, shipping=shipping, express=express,
                               total=goods - discount + shipping, code=s.get("code", "") if percent else "")

    def summary(t):
        discount = f"<div><dt>Discount ({t.code})</dt><dd>{money(-t.discount)}</dd></div>" if t.code else ""
        return (f'<dl class="sums"><div><dt>Subtotal</dt><dd>{money(t.goods)}</dd></div>{discount}'
                f'<div><dt>{"Express" if t.express else "Standard"} delivery</dt><dd>{money(t.shipping) if t.shipping else "Free"}</dd></div>'
                f'<div class="sums__total"><dt>Total</dt><dd>{money(t.total)}</dd></div></dl>')

    @app.get("/bag")
    async def bag_view(request: Request):
        t, s = totals(request), sess(request)
        if not t.rows:
            return page(request, "Your bag", '<section class="plain"><h1>Your bag</h1><p>Your bag is empty.</p><a class="btn" href="/shop">Start shopping</a></section>')
        rows = "".join(f"""<li class="line"><img src="/media/{p.slug}-1.svg" width="90" height="90" alt="{e(p.name)}"><div class="line__what"><h2><a href="/product/{p.slug}">{e(p.name)}</a></h2>
<p>{x["colour"]}, size {e(x["option"])}</p><p>{money(p.price)} each</p></div>
<form method="post" action="/bag/update" class="line__qty"><input type="hidden" name="line" value="{i}"><label for="q{i}">Quantity</label><input id="q{i}" type="number" name="qty" min="1" max="10" value="{x["qty"]}"><button type="submit">Update</button></form>
<form method="post" action="/bag/remove"><input type="hidden" name="line" value="{i}"><button class="link" type="submit" aria-label="Remove {e(p.name)}">Remove</button></form>
<p class="line__sum">{money(x["qty"] * p.price)}</p></li>""" for i, (x, p) in enumerate(t.rows))
        bad = s.pop("code_error", "")
        coupon = (f'<p>Code <strong>{t.code}</strong> applied: {COUPONS[t.code]}% off your items. <button class="link" name="code" value="">Remove code</button></p>' if t.code else
                  f'<label for="code">Discount code</label><div class="inline"><input id="code" name="code" autocomplete="off"><button type="submit">Apply</button></div>{f"""<p class="field-error" role="alert">{e(bad)}</p>""" if bad else ""}')
        return page(request, "Your bag", f"""<h1>Your bag</h1><div class="split"><ul class="lines">{rows}</ul><aside class="panel"><h2>Summary</h2>{summary(t)}
<form method="post" action="/bag/delivery" class="stack"><label for="delivery">Delivery</label><div class="inline"><select id="delivery" name="delivery"><option value="standard">Standard, 3 to 5 days</option><option value="express"{" selected" if t.express else ""}>Express, next day</option></select><button type="submit">Change</button></div></form>
<form method="post" action="/bag/code" class="stack">{coupon}</form>
<a class="btn btn--wide" href="/checkout">Go to checkout</a><p class="small">Standard delivery is $7.95, or free when the subtotal is $100 or more. Express is $14.95.</p></aside></div>""")

    def line_index(f, request):
        i = f.get("line", "")
        return int(i) if i.isdecimal() and int(i) < len(bag(request)) else None

    @app.post("/bag/update")
    async def bag_update(request: Request):
        f = await fields(request)
        i, qty = line_index(f, request), f.get("qty", "")
        if i is not None:
            if qty.isdecimal() and 1 <= int(qty) <= 10:
                bag(request)[i]["qty"] = int(qty)
                sess(request)["note"] = "Quantity updated."
            else:
                sess(request)["note"] = "Choose a quantity from 1 to 10."
        return go("/bag")

    @app.post("/bag/remove")
    async def bag_remove(request: Request):
        i = line_index(await fields(request), request)
        if i is not None:
            gone = bag(request).pop(i)
            sess(request)["note"] = f"{lab.db.products[gone['slug']].name} was removed."
        return go("/bag")

    @app.post("/bag/delivery")
    async def bag_delivery(request: Request):
        choice = (await fields(request)).get("delivery")
        sess(request)["delivery"] = "express" if choice == "express" else "standard"
        return go("/bag")

    @app.post("/bag/code")
    async def bag_code(request: Request):
        code, s = (await fields(request)).get("code", "").upper(), sess(request)
        if not code:
            s.pop("code", None)
        elif code in COUPONS:
            s["code"] = code
        else:
            s["code_error"] = f"The code {code} is not valid."
        return go("/bag")

    def field(name, label, values, errors, kind="text", auto="", hint="", extra=""):
        bad = errors.get(name)
        described = f' aria-invalid="true" aria-describedby="{name}-err"' if bad else ""
        return (f'<div class="field"><label for="{name}">{label}</label><input id="{name}" name="{name}" type="{kind}" value="{e(values.get(name, "") if kind != "password" else "")}"'
                f'{f""" autocomplete="{auto}" """ if auto else " "}{extra}{described}>{f"""<p class="small">{hint}</p>""" if hint else ""}{f"""<p class="field-error" id="{name}-err">{e(bad)}</p>""" if bad else ""}</div>')

    def country_field(values, errors):
        opts = "".join(f'<option{" selected" if values.get("country") == c else ""}>{c}</option>' for c in COUNTRIES)
        bad = f'<p class="field-error">{e(errors["country"])}</p>' if "country" in errors else ""
        return f'<div class="field"><label for="country">Country</label><select id="country" name="country" autocomplete="country-name"><option value="">Choose a country</option>{opts}</select>{bad}</div>'

    def checkout_page(request, values, errors, status=200):
        t = totals(request)
        items = "".join(f'<li>{x["qty"]} × {e(p.name)} ({x["colour"]}, {e(x["option"])})<span>{money(x["qty"] * p.price)}</span></li>' for x, p in t.rows)
        top = '<p class="field-error" role="alert">Please check the highlighted fields.</p>' if errors else ""
        return page(request, "Checkout", f"""<h1>Checkout</h1><div class="split"><form method="post" action="/checkout" class="sheet" novalidate>{top}
<h2>Delivery address</h2>{field("name", "Full name", values, errors, auto="name")}{field("email", "Email", values, errors, "email", "email")}{field("address", "Street address", values, errors, auto="street-address")}
<div class="pair">{field("city", "City", values, errors, auto="address-level2")}{field("postcode", "Postal code", values, errors, auto="postal-code")}</div>{country_field(values, errors)}
<h2>Payment</h2><p class="small">Payments run in sandbox mode, so no money is taken. Use card 4242 4242 4242 4242 with any future date.</p>
{field("card", "Card number", values, errors, auto="cc-number", extra='inputmode="numeric"')}<div class="pair">{field("expiry", "Expiry (MM/YY)", values, errors, auto="cc-exp")}{field("cvc", "Security code", values, errors, auto="cc-csc", extra='inputmode="numeric"')}</div>
<button class="btn" type="submit">Pay {money(t.total)}</button></form><aside class="panel"><h2>Your order</h2><ul class="mini">{items}</ul>{summary(t)}<p><a href="/bag">Edit bag</a></p></aside></div>""", status)

    @app.get("/checkout")
    async def checkout(request: Request):
        if not bag(request):
            return go("/bag")
        u = me(request)
        return checkout_page(request, {k: getattr(u, k) for k in ("name", "email", "address", "city", "postcode", "country")} if u else {}, {})

    @app.post("/checkout")
    async def pay(request: Request):
        if not bag(request):
            return go("/bag")
        f, errors = await fields(request), {}
        for k, label in [("name", "your full name"), ("address", "your street address"), ("city", "your city"), ("postcode", "your postal code")]:
            if not f.get(k):
                errors[k] = f"Enter {label}."
        if not valid_email(f.get("email", "")):
            errors["email"] = "Enter an email address like name@example.com."
        if f.get("country") not in COUNTRIES:
            errors["country"] = "Choose a country."
        card = re.sub(r"[\s-]", "", f.get("card", ""))
        if card != "4242424242424242":
            errors["card"] = "This card was declined. Use the sandbox card shown above."
        m = re.fullmatch(r"(0[1-9]|1[0-2])\s*/\s*(\d\d)", f.get("expiry", ""))
        today = date.today()
        if not m or (2000 + int(m[2]), int(m[1])) < (today.year, today.month):
            errors["expiry"] = "Enter a future date as MM/YY."
        if not re.fullmatch(r"\d{3,4}", f.get("cvc", "")):
            errors["cvc"] = "Enter the 3 or 4 digits."
        if errors:
            return checkout_page(request, {**f, "card": "", "cvc": ""}, errors, 422)
        t, s, u = totals(request), sess(request), me(request)
        no = f"NL-{lab.db.next_no}"
        lab.db.next_no += 1
        lab.db.orders.append(dict(no=no, user=u.id if u else None, placed=today, status="Processing", goods=t.goods, discount=t.discount,
                                  shipping=t.shipping, total=t.total, method="Express" if t.express else "Standard", card="4242",
                                  lines=[dict(slug=p.slug, name=p.name, option=x["option"], colour=x["colour"], qty=x["qty"], price=p.price) for x, p in t.rows],
                                  **{k: f[k] for k in ("name", "email", "address", "city", "postcode", "country")}))
        s.setdefault("placed", []).append(no)
        for k in ("bag", "code", "delivery"):
            s.pop(k, None)
        return go(f"/checkout/thanks/{no}")

    def receipt(o):
        rows = "".join(f'<tr><td>{e(x["name"])}<br><span class="small">{x["colour"]}, size {e(x["option"])}</span></td><td>{x["qty"]}</td><td>{money(x["price"])}</td><td>{money(x["qty"] * x["price"])}</td></tr>' for x in o["lines"])
        discount = f'<div><dt>Discount</dt><dd>{money(-o["discount"])}</dd></div>' if o["discount"] else ""
        return f"""<div class="scroll"><table class="table"><thead><tr><th scope="col">Item</th><th scope="col">Qty</th><th scope="col">Price</th><th scope="col">Amount</th></tr></thead><tbody>{rows}</tbody></table></div>
<dl class="sums"><div><dt>Subtotal</dt><dd>{money(o["goods"])}</dd></div>{discount}<div><dt>{o["method"]} delivery</dt><dd>{money(o["shipping"]) if o["shipping"] else "Free"}</dd></div><div class="sums__total"><dt>Total</dt><dd>{money(o["total"])}</dd></div></dl>
<h2>Delivery address</h2><address>{e(o["name"])}<br>{e(o["address"])}<br>{e(o["city"])}, {e(o["postcode"])}<br>{e(o["country"])}<br>{e(o["email"])}</address><p>Paid with card ending {o["card"]}.</p>"""

    @app.get("/checkout/thanks/{no}")
    async def thanks(no: str, request: Request):
        o = next((o for o in lab.db.orders if o["no"] == no), None)
        if not o or no not in sess(request).get("placed", []):
            return missing(request)
        return page(request, "Thank you", f'<section class="plain"><h1>Thank you, your order is placed</h1><p>Your order number is <strong>{no}</strong>.</p>{receipt(o)}<a class="btn" href="/shop">Keep shopping</a></section>')

    def auth_page(request, title, action, inner, foot, error="", status=200):
        nxt = local_path(request.query_params.get("next"), "/account")
        warn = f'<p class="field-error" role="alert">{e(error)}</p>' if error else ""
        return page(request, title, f'<section class="narrow"><h1>{title}</h1>{warn}<form method="post" action="{action}?next={e(nxt)}" class="stack">{inner}<button class="btn btn--wide" type="submit">{title}</button></form><p>{foot}</p></section>', status)

    def signin_page(request, values=None, error="", status=200):
        v = values or {}
        return auth_page(request, "Sign in", "/signin", field("email", "Email", v, {}, "email", "email", extra="required") + field("password", "Password", v, {}, "password", "current-password", extra="required"),
                         'New here? <a href="/register">Create an account</a>', error, status)

    @app.get("/signin")
    async def signin(request: Request):
        return signin_page(request)

    @app.post("/signin")
    async def signin_post(request: Request):
        f = await fields(request)
        u = next((u for u in lab.db.users if u.email == f.get("email", "").lower() and u.password == f.get("password")), None)
        if not u:
            return signin_page(request, f, "That email and password do not match.", 401)
        sess(request).update(uid=u.id, _rotate=True)
        return go(local_path(request.query_params.get("next"), "/account"))

    def register_page(request, v, errors, status=200):
        return auth_page(request, "Create account", "/register", field("name", "Full name", v, errors, auto="name", extra="required") + field("email", "Email", v, errors, "email", "email", extra="required")
                         + field("password", "Password", v, errors, "password", "new-password", "At least 8 characters.", 'required minlength="8"'), 'Already registered? <a href="/signin">Sign in</a>', "", status)

    @app.get("/register")
    async def register(request: Request):
        return register_page(request, {}, {})

    @app.post("/register")
    async def register_post(request: Request):
        f, errors = await fields(request), {}
        email = f.get("email", "").lower()
        if not f.get("name"):
            errors["name"] = "Enter your name."
        if not valid_email(email):
            errors["email"] = "Enter an email address like name@example.com."
        elif any(u.email == email for u in lab.db.users):
            errors["email"] = "An account with this email already exists."
        if len(f.get("password", "")) < 8:
            errors["password"] = "Use at least 8 characters."
        if errors:
            return register_page(request, f, errors, 422)
        uid = max(u.id for u in lab.db.users) + 1
        lab.db.users.append(SimpleNamespace(id=uid, name=f["name"], email=email, password=f["password"], phone="", address="", city="", postcode="", country=""))
        sess(request).update(uid=uid, _rotate=True, note="Welcome to Northlane.")
        return go(local_path(request.query_params.get("next"), "/account"))

    @app.post("/signout")
    async def signout(request: Request):
        sess(request).clear()
        return go("/")

    def need(request):
        return go("/signin?" + urlencode({"next": request.url.path}))

    ACCOUNT_NAV = ('<nav class="tabs" aria-label="Account"><a href="/account">Overview</a><a href="/account/orders">Orders</a><a href="/account/details">Details</a>'
                   '<form method="post" action="/signout"><button class="link" type="submit">Sign out</button></form></nav>')

    @app.get("/account")
    async def account(request: Request):
        u = me(request)
        if not u:
            return need(request)
        mine = [o for o in lab.db.orders if o["user"] == u.id]
        where = f"<address>{e(u.address)}<br>{e(u.city)}, {e(u.postcode)}<br>{e(u.country)}</address>" if u.address else "<p>No address saved yet.</p>"
        return page(request, "Your account", f'<h1>Your account</h1>{ACCOUNT_NAV}<div class="split"><section class="panel"><h2>Orders</h2><p>You have placed {len(mine)} order{"" if len(mine) == 1 else "s"} with us.</p><a href="/account/orders">See your orders</a></section>'
                    f'<section class="panel"><h2>Default address</h2>{where}<a href="/account/details">Edit details</a></section></div>')

    @app.get("/account/orders")
    async def orders(request: Request):
        u = me(request)
        if not u:
            return need(request)
        mine = sorted((o for o in lab.db.orders if o["user"] == u.id), key=lambda o: (o["placed"], o["no"]), reverse=True)

        def shown(d):
            return long_date(d if fixed or d.day > 12 else date(d.year, d.day, d.month))

        rows = "".join(f'<tr><td><a href="/account/orders/{o["no"]}">{o["no"]}</a></td><td>{shown(o["placed"])}</td><td>{o["status"]}</td><td>{sum(x["qty"] for x in o["lines"])}</td><td>{money(o["total"])}</td></tr>' for o in mine)
        table = f'<div class="scroll"><table class="table"><thead><tr><th scope="col">Order</th><th scope="col">Placed</th><th scope="col">Status</th><th scope="col">Items</th><th scope="col">Total</th></tr></thead><tbody>{rows}</tbody></table></div>' if mine else '<p class="empty">You have not ordered anything yet.</p>'
        return page(request, "Your orders", f"<h1>Your orders</h1>{ACCOUNT_NAV}{table}")

    @app.get("/account/orders/{no}")
    async def order(no: str, request: Request):
        u = me(request)
        if not u:
            return need(request)
        o = next((o for o in lab.db.orders if o["no"] == no), None)
        if not o or (fixed and o["user"] != u.id):
            return missing(request)
        return page(request, f"Order {no}", f'<h1>Order {no}</h1>{ACCOUNT_NAV}<p>Placed on {long_date(o["placed"])}. Status: <strong>{o["status"]}</strong>.</p>{receipt(o)}<p><a href="/account/orders">All orders</a></p>')

    def details_page(request, v, errors, status=200):
        return page(request, "Your details", f'<h1>Your details</h1>{ACCOUNT_NAV}<form method="post" action="/account/details" class="sheet">{field("name", "Full name", v, errors, auto="name")}{field("phone", "Phone", v, errors, "tel", "tel")}{field("address", "Street address", v, errors, auto="street-address")}'
                    f'<div class="pair">{field("city", "City", v, errors, auto="address-level2")}{field("postcode", "Postal code", v, errors, auto="postal-code")}</div>{country_field(v, errors)}<button class="btn" type="submit">Save details</button></form>', status)

    @app.get("/account/details")
    async def details(request: Request):
        u = me(request)
        return details_page(request, vars(u), {}) if u else need(request)

    @app.post("/account/details")
    async def details_post(request: Request):
        u, f = me(request), await fields(request)
        if not u:
            return need(request)
        errors = {}
        if not f.get("name"):
            errors["name"] = "Enter your name."
        if f.get("phone") and not re.fullmatch(r"\+?[\d\s()-]{7,20}", f["phone"]):
            errors["phone"] = "Enter a phone number with digits only, for example +1 503 555 0142."
        if errors:
            return details_page(request, f, errors, 422)
        for k in ("name", "phone", "address", "city", "postcode"):
            setattr(u, k, f.get(k, ""))
        u.country = f.get("country", "") if f.get("country") in COUNTRIES else ""
        sess(request)["note"] = "Your details are saved."
        return go("/account/details")

    @app.post("/newsletter")
    async def newsletter(request: Request):
        email = (await fields(request)).get("email", "")
        if valid_email(email):
            lab.db.subscribers.append(email)
            sess(request)["note"] = "Thanks, you are on the list."
        else:
            sess(request)["note"] = "Enter an email address like name@example.com to subscribe."
        back = urlsplit(request.headers.get("referer", ""))
        return go(local_path(back.path + (f"?{back.query}" if back.query else ""), "/"))

    HELP = {
        "delivery": ("Delivery", "<p>We ship from Portland and Leeds to the United States, Canada, the United Kingdom and Ireland.</p><ul><li>Standard, 3 to 5 working days: $7.95, or free when the subtotal of your items is $100 or more, before any discount.</li><li>Express, next working day: $14.95.</li></ul>"),
        "returns": ("Returns", "<p>Send anything back within 60 days, used or not. We refund the price of the item to your card within five working days of its arrival.</p><p>Start by <a href=\"/help/contact\">writing to us</a> with your order number.</p>"),
        "sizing": ("Size guide", '<p>Measure over light clothing. If you are between sizes, take the larger one.</p><div class="scroll"><table class="table"><thead><tr><th scope="col">Size</th><th scope="col">Chest (cm)</th><th scope="col">Waist (cm)</th></tr></thead><tbody><tr><td>XS</td><td>84 to 88</td><td>70 to 74</td></tr><tr><td>S</td><td>89 to 94</td><td>75 to 80</td></tr><tr><td>M</td><td>95 to 101</td><td>81 to 87</td></tr><tr><td>L</td><td>102 to 109</td><td>88 to 95</td></tr><tr><td>XL</td><td>110 to 118</td><td>96 to 104</td></tr></tbody></table></div><p>Shoes use European sizes.</p>'),
    }

    def contact_page(request, v, errors, status=200):
        bad = f'<p class="field-error">{e(errors["message"])}</p>' if "message" in errors else ""
        return page(request, "Contact us", f'<section class="narrow"><h1>Contact us</h1><p>We answer within one working day.</p><form method="post" action="/help/contact" class="stack">{field("name", "Your name", v, errors, auto="name")}{field("email", "Email", v, errors, "email", "email")}'
                    f'<div class="field"><label for="message">Message</label><textarea id="message" name="message" rows="5">{e(v.get("message", ""))}</textarea>{bad}</div><button class="btn" type="submit">Send message</button></form></section>', status)

    @app.get("/help/contact")
    async def contact(request: Request):
        return contact_page(request, {}, {})

    @app.post("/help/contact")
    async def contact_post(request: Request):
        f, errors = await fields(request), {}
        if not f.get("name"):
            errors["name"] = "Enter your name."
        if not valid_email(f.get("email", "")):
            errors["email"] = "Enter an email address like name@example.com."
        if len(f.get("message", "")) < 10:
            errors["message"] = "Write at least 10 characters."
        if errors:
            return contact_page(request, f, errors, 422)
        lab.db.messages.append(f)
        sess(request)["note"] = "Your message is on its way. We will reply by email."
        return go("/help/contact")

    @app.get("/help/{topic}")
    async def help_page(topic: str, request: Request):
        if topic not in HELP:
            return missing(request)
        title, text = HELP[topic]
        return page(request, title, f'<section class="plain"><h1>{title}</h1>{text}</section>')

    app.state.lab = lab
    return app
