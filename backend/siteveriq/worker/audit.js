// Page-quality facts for checks_audit.py. Reports what the browser computed; it decides nothing.
// arg: {mobile: boolean}. In the mobile pass (any width) only layout facts are collected.
async ({ mobile }) => {
  // A field called "children", "id" or "action" hides the form's own property of that name.
  const childrenOf = (e) => Object.getOwnPropertyDescriptor(Element.prototype, "children").get.call(e);
  const idOf = (e) => e.getAttribute("id") || "";
  const actionOf = (form) => new URL(form.getAttribute("action") || location.href, document.baseURI).href;
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^a-zA-Z0-9_-]/g, "\\$&"));
  const unique = (sel) => {
    try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; }
  };
  const cssPath = (el) => {
    if (idOf(el) && unique("#" + esc(idOf(el)))) return "#" + esc(idOf(el));
    const parts = [];
    let e = el;
    while (e && e.nodeType === 1 && e !== document.documentElement) {
      if (e !== el && idOf(e) && unique("#" + esc(idOf(e)))) { parts.unshift("#" + esc(idOf(e))); break; }
      let part = e.tagName.toLowerCase();
      const parent = e.parentElement;
      if (parent) {
        const sibs = [...childrenOf(parent)].filter((c) => c.tagName === e.tagName);
        if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(e) + 1})`;
      }
      parts.unshift(part);
      e = parent;
    }
    return parts.join(" > ");
  };
  const shown = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) return false;
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    return getComputedStyle(el).clip !== "rect(0px, 0px, 0px, 0px)";
  };
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const fracBox = (r) => {
    const x0 = Math.max(0, Math.min(vw, r.left)), y0 = Math.max(0, Math.min(vh, r.top));
    const x1 = Math.max(0, Math.min(vw, r.right)), y1 = Math.max(0, Math.min(vh, r.bottom));
    return { x: x0 / vw, y: y0 / vh, w: Math.max(0, x1 - x0) / vw, h: Math.max(0, y1 - y0) / vh };
  };

  const rgbaZero = (c) => /^rgba\(.*, 0\)$/.test(c) || c === "transparent";
  if (mobile) {
    const root = document.documentElement;
    const overflow = Math.round(root.scrollWidth - vw);
    // overflow-x: hidden/clip on the root means that the visitor cannot scroll sideways.
    const locked = [root, document.body].some((e) => e && ["hidden", "clip"].includes(getComputedStyle(e).overflowX));
    const inScroller = (el) => {
      for (let p = el.parentElement; p && p !== document.body && p !== root; p = p.parentElement) {
        if (["auto", "scroll", "hidden", "clip"].includes(getComputedStyle(p).overflowX)) return true;
      }
      return false;
    };
    let widest = null;
    if (overflow > 2 && !locked) {
      for (const el of [...document.body.querySelectorAll("*")].slice(0, 4000)) {
        if (!shown(el) || inScroller(el)) continue;
        const r = el.getBoundingClientRect();
        const out = Math.max(r.right - vw, -r.left);
        // On a tie the later (deeper) element wins: it is the one that causes the overflow.
        if (out > 2 && (!widest || out >= widest.out)) widest = { out, el, r };
      }
    }
    // Texts printed over each other, and one-line texts cut in the middle. Only what no design does on purpose is reported: a layer
    // with its own background (menu, tooltip), moving parts, "…" and folded paragraphs are left alone.
    const say = (t) => t.replace(/\s+/g, " ").trim();
    const layer = (el) => {
      for (let e = el; e && e !== document.body; e = e.parentElement) {
        if (["fixed", "sticky"].includes(getComputedStyle(e).position) || e.matches("dialog,[role=dialog],[role=menu],[role=tooltip],[role=listbox],[aria-hidden=true],svg,marquee")) return true;
        if (e.getAnimations && e.getAnimations().some((a) => a.playState === "running")) return true;
      }
      return false;
    };
    const solid = (el, stop) => {
      for (let e = el; e && e !== stop; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.backgroundImage !== "none" || !/^rgba\(.*, 0\)$|^transparent$/.test(cs.backgroundColor)) return true;
      }
      return false;
    };
    // What an ancestor hides of a box: null when nothing is left.
    const clipped = (el, r) => {
      let b = { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
      for (let e = el; e && e !== document.body && e !== root; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.overflowX === "visible" && cs.overflowY === "visible") continue;
        const q = e.getBoundingClientRect();
        b = { left: Math.max(b.left, q.left), top: Math.max(b.top, q.top), right: Math.min(b.right, q.right), bottom: Math.min(b.bottom, q.bottom) };
        if (b.right - b.left < 4 || b.bottom - b.top < 4) return null;
      }
      return b;
    };
    const texts = [], cut = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
    for (let n = 0, node; n < 3000 && texts.length < 600 && (node = walk.nextNode()); n++) {
      const el = node.parentElement, text = say(node.nodeValue);
      if (text.length < 2 || !/[\p{L}\p{N}]/u.test(text) || !el || el.closest("script,style,noscript,template,textarea,select,option") || !shown(el) || layer(el)) continue;
      const cs = getComputedStyle(el), size = parseFloat(cs.fontSize);
      if (size < 6 || cs.writingMode !== "horizontal-tb" || cs.visibility !== "visible" || rgbaZero(cs.color)) continue;
      range.selectNodeContents(node);
      const lines = [...range.getClientRects()].filter((r) => r.width > 3 && r.height > 3);
      for (const r of lines.slice(0, 12)) {
        // The middle band of the letters: fonts reserve much more height than the letters need, most of all Arabic ones.
        const mid = (r.top + r.bottom) / 2, seen = clipped(el, { left: r.left, right: r.right, top: mid - size * 0.35, bottom: mid + size * 0.35 });
        if (seen) texts.push({ el, text, ...seen });
      }
      // Cut: one line, in a box of its own that hides the rest.
      const box = el.closest("button,a,label,h1,h2,h3,h4,h5,th,td,li,p,span,div");
      if (!lines.length || cut.length >= 5 || !box) continue;
      for (let e = el, i = 0; e && e !== document.body && i < 3 && say(e.textContent) === text; e = e.parentElement, i++) {
        const c = getComputedStyle(e), q = e.getBoundingClientRect(), tops = new Set(lines.map((r) => Math.round(r.top)));
        const hides = (v) => v === "hidden" || v === "clip";
        if (!hides(c.overflowX) && !hides(c.overflowY)) continue;
        if (c.webkitLineClamp !== "none" || q.width < 12 || q.height < 6) break;
        const right = Math.max(...lines.map((r) => r.right)) - q.right, left = q.left - Math.min(...lines.map((r) => r.left));
        const side = Math.max(right, left), low = Math.max(...lines.map((r) => (r.top + r.bottom) / 2)) + size * 0.35 - q.bottom;
        if (tops.size === 1 && hides(c.overflowX) && c.textOverflow === "clip" && side > size * 0.6) cut.push({ selector: cssPath(e), text: text.slice(0, 80), px: Math.round(side), way: "side" });
        else if (hides(c.overflowY) && low > size * 0.3 && (tops.size === 1 || e.matches("button,a,h1,h2,h3,h4,h5,label,th") || e.parentElement.matches("button,a"))) cut.push({ selector: cssPath(e), text: text.slice(0, 80), px: Math.round(low), way: "below" });
        break;
      }
    }
    // A button or link that the edge of the window cuts through, where nobody can scroll to the rest. Slides and boxes that
    // hide what stands outside them do so on purpose.
    const edges = [];
    if (locked || overflow <= 2) for (const el of document.querySelectorAll("a[href],button,input:not([type=hidden]),select,textarea,[role=button]")) {
      if (edges.length >= 5) break;
      const r = el.getBoundingClientRect(), px = Math.round(Math.max(r.right - vw, -r.left));
      if (r.width < 16 || r.height < 12 || px < 6 || px > r.width - 6 || !shown(el) || inScroller(el) || el.closest("[aria-hidden=true],[inert]")) continue;
      const moves = (e) => e && e !== document.body && ((e.getAnimations && e.getAnimations().some((a) => a.playState === "running")) || moves(e.parentElement));
      if (moves(el)) continue;
      const name = say(el.getAttribute("aria-label") || el.innerText || el.getAttribute("title") || el.getAttribute("placeholder") || el.getAttribute("name") || "");
      edges.push({ selector: cssPath(el), text: (name || el.tagName.toLowerCase()).slice(0, 80), px, of: Math.round(r.width) });
    }
    const overlaps = [];
    texts.sort((a, b) => a.top - b.top);
    for (let i = 0; i < texts.length && overlaps.length < 5; i++) {
      for (let j = i + 1; j < texts.length && texts[j].top < texts[i].bottom; j++) {
        const a = texts[i], b = texts[j];
        if (a.el.contains(b.el) || b.el.contains(a.el) || a.text === b.text) continue; // twice the same text: a drawn shadow or outline
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (w < 6 || w < 0.15 * Math.min(a.right - a.left, b.right - b.left) || h < 0.4 * Math.min(a.bottom - a.top, b.bottom - b.top)) continue;
        let both = a.el;
        while (both && !both.contains(b.el)) both = both.parentElement;
        if (solid(a.el, both) || solid(b.el, both)) continue; // one of them has its own ground: a layer over the other, and only one is read
        if (overlaps.some((o) => o.a === a.el || o.b === b.el)) continue;
        overlaps.push({ a: a.el, b: b.el, selector: cssPath(a.el), other: cssPath(b.el), text: a.text.slice(0, 80), other_text: b.text.slice(0, 80) });
        break;
      }
    }
    return {
      cut, edges, overlaps: overlaps.map(({ a, b, ...o }) => o),
      width: vw,
      overflow: locked ? 0 : Math.max(0, overflow),
      widest: widest && { selector: cssPath(widest.el), tag: widest.el.tagName.toLowerCase(), width: Math.round(widest.r.width), box: fracBox(widest.r) },
    };
  }

  // ---- contrast (WCAG 1.4.3): only plain colours on a plain background; anything else is left out ----
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const rgba = (c) => {
    const m = /^rgba?\(([\d.]+), ([\d.]+), ([\d.]+)(?:, ([\d.]+))?\)$/.exec(c);
    if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = c;
    ctx.fillRect(0, 0, 1, 1);
    const d = ctx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  };
  const lum = ([r, g, b]) => {
    const f = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const hex = ([r, g, b]) => "#" + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  const background = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      // Pictures, gradients, see-through layers, effects and layers outside the normal flow cannot be judged from colours.
      if (cs.backgroundImage !== "none" || cs.filter !== "none" || cs.backdropFilter !== "none" && cs.backdropFilter || cs.mixBlendMode !== "normal" || +cs.opacity < 1) return null;
      const c = rgba(cs.backgroundColor);
      if (c[3] === 1) return c;
      if (c[3] > 0) return null;
      if (cs.position === "fixed" || cs.position === "absolute" || cs.position === "sticky") return null;
    }
    return [255, 255, 255, 1];
  };
  const pairs = new Map();
  const leaks = [], placeholders = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = 0, node; n < 3000 && (node = walker.nextNode()); n++) {
    const s = node.nodeValue.replace(/\s+/g, " ").trim();
    const el = node.parentElement;
    if (!s || !el || el.closest("script,style,noscript,template,textarea,select,option,svg,[aria-hidden=true]")) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || !shown(el)) continue;
    if (!el.closest("code,pre,kbd,samp")) {
      if (leaks.length < 10 && (/\[object Object\]|\{\{\s*[\w.$]+\s*\}\}/.test(s) || /^(undefined|null|NaN)$/.test(s) || /[$€£]\s?NaN|NaN\s?(USD|EGP|SAR|EUR|GBP|AED)/.test(s))) {
        leaks.push({ selector: cssPath(el), text: s.slice(0, 80) });
      }
      // The name of a text ("quiz.submit_answers") where the text itself belongs.
      if (leaks.length < 10 && /^[a-z][a-z0-9]*(\.[a-z0-9_]+)+$/i.test(s) && (/_/.test(s) || s.split(".").length > 2) && !/\.(txt|pdf|csv|xlsx?|zip|gz|png|jpe?g|svg|json|js|css|html?|docx?|com|net|org|io)$/i.test(s)
        && el.closest("button,label,legend,summary,h1,h2,h3,h4,th,[role=button],[role=tab],[role=menuitem]")) leaks.push({ selector: cssPath(el), text: s.slice(0, 80) });
      if (placeholders.length < 5 && /lorem ipsum dolor/i.test(s)) placeholders.push({ selector: cssPath(el), text: s.slice(0, 80) });
    }
    if (el.closest(":disabled,[aria-disabled=true]") || !/[\p{L}\p{N}]/u.test(s)) continue;
    const cs = getComputedStyle(el);
    const fg = rgba(cs.color);
    if (fg[3] < 1 || cs.textShadow !== "none" || cs.webkitTextFillColor !== cs.color) continue;
    const bg = background(el);
    if (!bg) continue;
    const a = lum(fg), b = lum(bg);
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const px = parseFloat(cs.fontSize), bold = +cs.fontWeight >= 700;
    const need = px >= 24 || (bold && px >= 18.66) ? 3 : 4.5;
    if (ratio >= need - 0.005 || ratio < 1.02) continue; // same colour = hidden on purpose
    const key = hex(fg) + hex(bg);
    const old = pairs.get(key);
    if (old) { old.count++; continue; }
    if (pairs.size < 10) {
      pairs.set(key, { selector: cssPath(el), text: s.slice(0, 60), fg: hex(fg), bg: hex(bg), ratio: Math.floor(ratio * 100) / 100, need, count: 1 });
    }
  }

  // ---- pictures ----
  const brokenImages = [], heavyImages = [];
  const sizes = new Map(performance.getEntriesByType("resource").map((e) => [e.name, e.encodedBodySize]));
  for (const img of [...document.images].slice(0, 300)) {
    const src = img.currentSrc || img.src;
    if (!src || !/^https?:/.test(src) || /\/favicon\.ico$/.test(src)) continue;  // the browser driver itself answers for this address
    if (img.complete && !img.naturalWidth && brokenImages.length < 20) brokenImages.push({ selector: cssPath(img), src });
    const r = img.getBoundingClientRect();
    const bytes = sizes.get(src) || 0;
    if (shown(img) && bytes > 200000 && img.naturalWidth > r.width * 2.5 && img.naturalHeight > r.height * 2.5 && heavyImages.length < 10) {
      heavyImages.push({ selector: cssPath(img), src, bytes, natural: `${img.naturalWidth}×${img.naturalHeight}`, shown: `${Math.round(r.width)}×${Math.round(r.height)}` });
    }
  }

  // ---- in-page links that lead nowhere ----
  const deadAnchors = [];
  for (const a of document.querySelectorAll('a[href^="#"]')) {
    const id = a.getAttribute("href").slice(1);
    if (!id || id === "top" || /^[/!]/.test(id) || id.includes("=") || deadAnchors.length >= 10 || !shown(a)) continue;
    let name = id;
    try { name = decodeURIComponent(id); } catch (e) { /* keep the raw value */ }
    if (!document.getElementById(id) && !document.getElementById(name) && !document.getElementsByName(name).length) {
      deadAnchors.push({ selector: cssPath(a), target: "#" + id });
    }
  }

  // ---- speed of this one load ----
  const last = (type) => new Promise((done) => {
    let got = [];
    try {
      const po = new PerformanceObserver((l) => { got = got.concat(l.getEntries()); });
      po.observe({ type, buffered: true });
      setTimeout(() => { po.disconnect(); done(got); }, 60);
    } catch (e) { done([]); }
  });
  const [lcp, shifts] = await Promise.all([last("largest-contentful-paint"), last("layout-shift")]);
  // The usual measure: the worst group of shifts that follow each other within a second, at most five seconds long.
  let cls = 0, group = 0, first = 0, before = -1e9;
  for (const e of shifts.filter((x) => !x.hadRecentInput)) {
    if (e.startTime - before > 1000 || e.startTime - first > 5000) { group = 0; first = e.startTime; }
    group += e.value; before = e.startTime; cls = Math.max(cls, group);
  }
  const nav = performance.getEntriesByType("navigation")[0];
  const resources = performance.getEntriesByType("resource");

  // ---- what search engines and translators read ----
  const metaOf = (n) => { const m = document.querySelector(`meta[name="${n}" i],meta[property="${n}" i]`); return m ? (m.getAttribute("content") || "").trim() : ""; };
  const jsonld = { blocks: 0, broken: [] };
  for (const s of [...document.querySelectorAll('script[type="application/ld+json" i]')].slice(0, 20)) {
    jsonld.blocks++;
    try { JSON.parse(s.textContent); } catch (e) { jsonld.broken.push({ error: String(e.message || e).slice(0, 160), start: s.textContent.trim().slice(0, 80) }); }
  }
  const canonicals = [...document.querySelectorAll('link[rel~="canonical" i]')].map((l) => l.href).filter(Boolean);
  const visibleText = (document.body ? document.body.innerText : "").slice(0, 60000);
  const search = {
    title: document.title.trim().slice(0, 300), canonicals: canonicals.slice(0, 3), jsonld, shared: !!metaOf("og:title"),
    alternates: [...document.querySelectorAll('link[rel~="alternate" i][hreflang]')].slice(0, 40).map((l) => ({ lang: l.getAttribute("hreflang"), href: l.href })),
    h1: [...document.querySelectorAll("h1")].slice(0, 3).map((h) => h.innerText.replace(/\s+/g, " ").trim().slice(0, 160)),
    words: (visibleText.match(/[\p{L}\p{N}]+/gu) || []).length,
    letters: { arabic: (visibleText.match(/\p{Script=Arabic}/gu) || []).length, latin: (visibleText.match(/\p{Script=Latin}/gu) || []).length },
    lang: document.documentElement.getAttribute("lang") || "", dir: document.documentElement.getAttribute("dir") || "",
    parts: { images: document.images.length, forms: document.forms.length, links: document.links.length, media: document.querySelectorAll("video,audio").length },
  };

  const meta = (n) => { const m = document.querySelector(`meta[name="${n}" i]`); return m ? (m.getAttribute("content") || "").trim() : null; };
  return {
    search,
    description: meta("description"),
    robots: (meta("robots") || "").toLowerCase(),
    viewport: meta("viewport"),
    h1: document.querySelectorAll("h1").length,
    contrast: [...pairs.values()],
    leaks, placeholders, brokenImages, heavyImages, deadAnchors,
    passwordFields: [...document.querySelectorAll("input[type=password]")].slice(0, 5).map((e) => cssPath(e)),
    insecureForms: location.protocol === "https:" ? [...document.forms].filter((f) => /^http:/i.test(actionOf(f))).slice(0, 5).map((f) => ({ selector: cssPath(f), action: actionOf(f) })) : [],
    speed: {
      ttfb_ms: nav ? Math.round(nav.responseStart) : null,
      load_ms: nav && nav.loadEventEnd ? Math.round(nav.loadEventEnd) : null,
      lcp_ms: lcp.length ? Math.round(lcp[lcp.length - 1].startTime) : null,
      cls: Math.round(cls * 1000) / 1000,
      requests: resources.length + 1,
      bytes: resources.reduce((s, e) => s + (e.encodedBodySize || 0), nav ? nav.encodedBodySize || 0 : 0),
    },
  };
}
