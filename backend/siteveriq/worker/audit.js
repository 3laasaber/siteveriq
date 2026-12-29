// Page-quality facts for checks_audit.py. Reports what the browser computed; it decides nothing.
// arg: {mobile: boolean}. In the mobile pass only layout facts are collected.
async ({ mobile }) => {
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^a-zA-Z0-9_-]/g, "\\$&"));
  const unique = (sel) => {
    try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; }
  };
  const cssPath = (el) => {
    if (el.id && unique("#" + esc(el.id))) return "#" + esc(el.id);
    const parts = [];
    let e = el;
    while (e && e.nodeType === 1 && e !== document.documentElement) {
      if (e !== el && e.id && unique("#" + esc(e.id))) { parts.unshift("#" + esc(e.id)); break; }
      let part = e.tagName.toLowerCase();
      const parent = e.parentElement;
      if (parent) {
        const sibs = [...parent.children].filter((c) => c.tagName === e.tagName);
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
    return {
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
  const nav = performance.getEntriesByType("navigation")[0];
  const resources = performance.getEntriesByType("resource");

  const meta = (n) => { const m = document.querySelector(`meta[name="${n}" i]`); return m ? (m.getAttribute("content") || "").trim() : null; };
  return {
    description: meta("description"),
    robots: (meta("robots") || "").toLowerCase(),
    viewport: meta("viewport"),
    h1: document.querySelectorAll("h1").length,
    contrast: [...pairs.values()],
    leaks, placeholders, brokenImages, heavyImages, deadAnchors,
    passwordFields: [...document.querySelectorAll("input[type=password]")].slice(0, 5).map((e) => cssPath(e)),
    insecureForms: location.protocol === "https:" ? [...document.forms].filter((f) => /^http:/i.test(f.action)).slice(0, 5).map((f) => ({ selector: cssPath(f), action: f.action })) : [],
    speed: {
      ttfb_ms: nav ? Math.round(nav.responseStart) : null,
      load_ms: nav && nav.loadEventEnd ? Math.round(nav.loadEventEnd) : null,
      lcp_ms: lcp.length ? Math.round(lcp[lcp.length - 1].startTime) : null,
      cls: Math.round(shifts.filter((e) => !e.hadRecentInput).reduce((s, e) => s + e.value, 0) * 1000) / 1000,
      requests: resources.length + 1,
      bytes: resources.reduce((s, e) => s + (e.encodedBodySize || 0), nav ? nav.encodedBodySize || 0 : 0),
    },
  };
}
