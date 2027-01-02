// What a tester can see and use on the page: controls with their names and state, repeated lists, messages.
// Read-only: nothing is added to the page.
() => {
  // A field called "children", "id" or "action" hides the form's own property of that name.
  const childrenOf = (e) => Object.getOwnPropertyDescriptor(Element.prototype, "children").get.call(e);
  const idOf = (e) => e.getAttribute("id") || "";
  const methodOf = (form) => (form.getAttribute("method") || "get").toLowerCase();
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^a-zA-Z0-9_-]/g, "\\$&"));
  const one = (sel) => { try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; } };
  const cssPath = (el) => {
    if (idOf(el) && one("#" + esc(idOf(el)))) return "#" + esc(idOf(el));
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      if (e !== el && idOf(e) && one("#" + esc(idOf(e)))) { parts.unshift("#" + esc(idOf(e))); break; }
      let part = e.tagName.toLowerCase();
      const sibs = e.parentElement ? [...childrenOf(e.parentElement)].filter((c) => c.tagName === e.tagName) : [];
      if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(e) + 1})`;
      parts.unshift(part);
    }
    return parts.join(" > ");
  };
  const clean = (s, n = 120) => (s || "").replace(/\s+/g, " ").trim().slice(0, n);
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    return el.checkVisibility ? el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) : true;
  };
  const named = (el) => {
    const lb = el.getAttribute("aria-labelledby");
    const byId = lb ? lb.split(/\s+/).map((i) => document.getElementById(i)).filter(Boolean).map((e) => e.innerText).join(" ") : "";
    const label = el.labels && el.labels.length ? el.labels[0].innerText.replace(el.tagName === "SELECT" ? el.innerText : "", "") : "";
    const own = ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName) ? "" : el.innerText || el.textContent;
    const img = el.querySelector && el.querySelector("img[alt]");
    return clean(el.getAttribute("aria-label") || byId || label || own || el.placeholder || el.title
      || (img && img.alt) || (["submit", "button", "reset"].includes(el.type) ? el.value : "") || el.name || "");
  };
  // The small text that explains a field: named by the field itself, or the only other words in its box.
  const hintOf = (el) => {
    const ids = (el.getAttribute("aria-describedby") || "").split(/\s+/).map((i) => i && document.getElementById(i)).filter(Boolean).map((e) => e.innerText);
    if (ids.length) return clean(ids.join(" "), 200);
    const box = (el.closest("label") || el).parentElement;
    if (!box || box.tagName === "FORM" || box.querySelectorAll(FIELD).length !== 1) return "";
    return clean([...box.querySelectorAll("small,p,span,div")].filter((e) => visible(e) && !e.closest("label") && !e.children.length).map((e) => e.innerText).join(" "), 200);
  };
  const legendOf = (el) => {
    const g = el.closest("fieldset,[role=radiogroup],[role=group]");
    if (!g) return "";
    const own = g.tagName === "FIELDSET" && g.querySelector("legend");
    const by = (g.getAttribute("aria-labelledby") || "").split(/\s+/).map((i) => i && document.getElementById(i)).filter(Boolean).map((e) => e.innerText).join(" ");
    return clean(own ? own.innerText : g.getAttribute("aria-label") || by, 120);
  };
  // Forms without a <form> element (common in single-page apps) are grouped by the nearest box holding fields and a button.
  const FIELD = "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]),select,textarea";
  const BTN = "button,[role=button],input[type=submit],input[type=button]";
  const groups = [];
  const groupOf = (el) => {
    let g = el.closest("form");
    for (let e = el.parentElement; !g && e && e !== document.body; e = e.parentElement)
      if (e.querySelector(FIELD) && e.querySelector(BTN)) g = e;
    if (!g) return null;
    if (!groups.includes(g)) groups.push(g);
    return groups.indexOf(g);
  };
  const modal = [...document.querySelectorAll("dialog[open],[role=dialog],[aria-modal=true]")].filter(visible).pop() || null;
  const native = "a[href],button,summary," + FIELD + ",input[type=submit],input[type=button],[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=switch],[role=radio],[role=option],[contenteditable=true],[onclick]";
  const set = new Set([...document.querySelectorAll(native)]);
  // Clickable boxes that are not announced as controls: the pointer cursor is the only hint a person gets.
  for (const el of document.querySelectorAll("div,span,li,td,tr,img,svg,p,i")) {
    if (set.size > 400) break;
    if (getComputedStyle(el).cursor !== "pointer" || el.closest("a[href],button,label,summary,[role=button]")) continue;
    if (el.parentElement && getComputedStyle(el.parentElement).cursor === "pointer") continue;
    if (!el.querySelector(native)) set.add(el);
  }
  const lead = (e) => {  // what a person would call this entry: its heading or link, else its first line
    const h = e.querySelector("h1,h2,h3,h4,h5,a[href],strong,b");
    return clean((h && clean(h.innerText).length > 1 && h.innerText) || (e.innerText || "").trim().split("\n")[0], 100);
  };
  const vw = document.documentElement.clientWidth, vh = innerHeight;
  const elements = [];
  for (const el of set) {
    if (elements.length >= 150) break;
    const tag = el.tagName.toLowerCase(), type = (el.type || "").toLowerCase();
    // A styled choice often hides its input; a person then uses its label.
    const label = ["radio", "checkbox"].includes(type) && !visible(el) && el.labels && [...el.labels].find(visible);
    if (!(label || visible(el)) || (modal && !modal.contains(el))) continue;
    const r = (label || el).getBoundingClientRect();
    const field = el.matches(FIELD);
    const role = el.getAttribute("role") || (tag === "a" ? "link" : tag === "select" ? "select" : field ? (["checkbox", "radio"].includes(type) ? type : "field")
      : tag === "button" || ["submit", "button"].includes(type) ? "button" : "clickable");
    const secret = type === "password";
    elements.push({
      selector: cssPath(label || el), role, tag, type, name: named(el), group: groupOf(el),
      href: tag === "a" ? el.href : null, target: el.target || "",
      value: secret ? (el.value ? "(filled)" : "") : field && !["checkbox", "radio"].includes(type) ? clean(tag === "select" ? (el.selectedOptions[0] || {}).text : el.value, 200) : null,
      checked: ["checkbox", "radio"].includes(type) ? el.checked : el.getAttribute("aria-checked") === "true" || null,
      options: tag === "select" ? [...el.options].slice(0, 25).map((o) => ({ value: o.value, text: clean(o.text, 60) })) : null,
      field_name: el.name || el.id || "", placeholder: el.placeholder || "", autocomplete: el.getAttribute("autocomplete") || "",
      required: field ? !!el.required || el.getAttribute("aria-required") === "true" : null,
      min: el.min || "", max: el.max || "", accept: el.accept || "", mode: el.inputMode || "", most: el.maxLength > 0 ? el.maxLength : 0, disabled: !!el.disabled || el.getAttribute("aria-disabled") === "true",
      expanded: el.getAttribute("aria-expanded"), current: [el.getAttribute("aria-current"), el.getAttribute("aria-selected")].find((v) => v && v !== "false") || null,
      nav: !!(el.closest("nav,header,footer,[role=navigation]") || (tag === "a" && el.closest("aside"))),
      focusable: el.tabIndex >= 0,
      entry: !field && (tag !== "a" || !el.href) && el.closest("li,tr,article,[class*=card],[class*=item],[class*=product]") ? lead(el.closest("li,tr,article,[class*=card],[class*=item],[class*=product]")) : "",
      hint: field ? hintOf(el) : "", row: field && el.closest("tr,li") ? [...(el.closest("tr") || { cells: [el.closest("li")] }).cells].map((c) => c.contains(el) && tag === "select" ? "" : clean(c.innerText, 80)).join(" | ") : "", legend: ["radio", "checkbox"].includes(type) || tag === "select" ? legendOf(el) : "",
      posts: !!el.form && methodOf(el.form) === "post",  // its form changes something
      asks: !!el.form && methodOf(el.form) === "get" && (el.form.hasAttribute("method") || el.form.hasAttribute("action")),  // its form only opens a page
      submit: type === "submit" || (tag === "button" && !el.getAttribute("type") && !!el.form),
      box: { x: r.left / vw, y: r.top / vh, w: r.width / vw, h: r.height / vh }, in_view: r.top < vh && r.bottom > 0 && r.left < vw && r.right > 0,
    });
  }
  // Repeated siblings: product cards, table rows, list entries.
  const collections = [], seen = new Set();
  const link = (e) => { const a = e.matches("a[href]") ? e : e.querySelector("a[href]"); return a ? a.href : null; };
  const cells = (tr) => [...tr.cells].map((c) => {  // a quantity is often a field inside its cell
    const f = c.querySelector("input:not([type=hidden]):not([type=password]):not([type=checkbox]):not([type=radio]),select");
    return clean(c.innerText, 80) && !f ? clean(c.innerText, 80) : clean(f ? (f.tagName === "SELECT" ? f.selectedOptions[0]?.text : f.value) : "", 80);
  });
  for (const t of document.querySelectorAll("table")) {
    if (!visible(t)) continue;
    const all = [...t.rows].filter((r) => visible(r) && r.querySelector("td"));
    // A closing line is not an entry, also when it was written into the body: "Total" over several columns.
    const closing = (r) => r.closest("tfoot") || (r === all[all.length - 1] && all.length > 2 && r.cells.length < all[0].cells.length && /^(grand |sub)?total\b|^sum\b|^(ال)?(إجمالي|اجمالي|مجموع)/i.test(clean(r.innerText)));
    const rows = all.filter((r) => !closing(r));
    const placed = (tr) => { let at = 0; return [...tr.cells].map((c) => { const col = at; at += c.colSpan || 1; return { col, text: clean(c.innerText, 80) }; }); };
    const head = t.tHead && t.tHead.rows[0] ? cells(t.tHead.rows[0]) : [...t.rows].filter((r) => !r.querySelector("td")).map(cells)[0] || [];
    seen.add(t);
    // A state that is only a coloured dot: no words, and no name for those who do not see it.
    const wordless = head.map((h, i) => {
      const cs = rows.map((r) => r.cells[i]).filter(Boolean);
      if (!h || cs.length < 3 || cs.some((c) => clean(c.innerText) || c.querySelector("input,button,a,select,canvas,[aria-label]:not([aria-label='']),[title]:not([title='']),img[alt]:not([alt='']),svg title"))) return null;
      const seen = new Set(cs.flatMap((c) => [...c.querySelectorAll("*")].map((e) => getComputedStyle(e).backgroundColor)).filter((x) => x && !/^rgba\(.*, 0\)$|transparent/.test(x)));
      return seen.size >= 2 ? h : null;
    }).filter(Boolean);
    if (rows.length) collections.push({ kind: "table", sorted: !!t.querySelector("th[aria-sort=ascending],th[aria-sort=descending]"), foot: all.filter(closing).map(placed), wordless, selector: cssPath(t), headers: head, count: rows.length, items: rows.slice(0, 60).map((r) => cells(r).join(" | ").slice(0, 300)), cells: rows.slice(0, 60).map(cells),
      titles: rows.slice(0, 60).map((r) => cells(r).slice(0, 2).join(" ")), links: rows.slice(0, 60).map(link) });
  }
  const parents = new Map();
  for (const el of document.querySelectorAll("body *")) {
    const p = el.parentElement;
    if (!p || el.closest("table,select,svg,nav,head") || ["SCRIPT", "STYLE", "OPTION", "BR", "LABEL", "INPUT", "P", "H1", "H2", "H3"].includes(el.tagName)) continue;
    const key = el.tagName + "." + [...el.classList].filter((c) => !/active|selected|current|done|open|first|last|\d/.test(c)).slice(0, 2).join(".");
    if (!parents.has(p)) parents.set(p, {});
    (parents.get(p)[key] = parents.get(p)[key] || []).push(el);
  }
  // A field with its label is part of a form, not an entry. "Lamp €20 [quantity]" is one: more than the label is left.
  const isField = (e) => {
    const own = [...e.querySelectorAll("input:not([type=hidden]),select,textarea")];
    if (!own.length || e.querySelector("a[href],h2,h3,h4,img")) return false;
    let rest = clean(e.innerText);
    const notes = own.flatMap((f) => (f.getAttribute("aria-describedby") || "").split(/\s+/).map((i) => i && document.getElementById(i)));
    for (const x of [...e.querySelectorAll("label,legend,select,button"), ...notes]) if (x) rest = rest.replace(clean(x.innerText), "");
    return rest.trim().length < 3;
  };
  // One list under several headings, a day or a department each: the entries are what stands below them.
  const below = (e) => {
    const lists = [...e.querySelectorAll("ul,ol")].filter((l) => !l.parentElement.closest("li"));
    const head = e.querySelector("h2,h3,h4,h5");
    if (lists.length !== 1 || !head || lists[0].contains(head)) return null;
    const own = [...lists[0].children].filter((l) => l.tagName === "LI" && visible(l));
    const rest = clean(e.innerText).length - clean(lists[0].innerText).length - clean(head.innerText).length;
    return own.length && rest < 20 && own.every((l) => l.querySelector("a[href],h3,h4,h5,h6")) ? own : null;
  };
  for (const [p, byKey] of parents) for (const [key, list] of Object.entries(byKey)) {
    const long = list.filter((e) => visible(e) && clean(e.innerText).length > 5);
    // A short entry of a real list stays in it: "مكتمل" has five letters, "Completed" nine.
    const items = long.length > 1 && long[0].tagName === "LI" ? list.filter((e) => visible(e) && clean(e.innerText).length > 1) : long;
    const lone = items.length === 1 && ["LI", "ARTICLE"].includes(items[0].tagName) && items[0].querySelector("h2,h3,h4,h5");  // one search result
    if ((items.length < 2 && !lone) || (!lone && key.endsWith(".") && !["LI", "ARTICLE"].includes(items[0].tagName) && items.length < 3)) continue;
    if ([...seen].some((s) => s !== p && s.contains(p))) continue;
    if (items.filter(isField).length > items.length / 2) continue;
    if (items.filter((e) => [...e.querySelectorAll("table")].some((t) => t.rows.length > 2)).length > items.length / 2) continue;  // parts of a page with a table each, not entries
    if (items.every((e) => e.tagName === "A" && clean(e.innerText).length < 25)) continue;
    seen.add(p);
    const parts = items.length > 1 && items[0].tagName !== "LI" ? items.map(below) : [null];
    if (parts.every(Boolean) && parts.flat().length > 2) items.splice(0, items.length, ...parts.flat());
    collections.push({ kind: "list", selector: cssPath(p), headers: [], count: items.length, footer: !!p.closest("footer,header"), items: items.slice(0, 60).map((e) => clean(e.innerText, 300)),
      parts: items.slice(0, 60).map((e) => (e.innerText || "").split(/[\n·•|,،/]/).map((x) => clean(x, 60)).filter(Boolean).slice(0, 20)), titles: items.slice(0, 60).map(lead), links: items.slice(0, 60).map(link) });
  }
  collections.sort((a, b) => b.items.join("").length - a.items.join("").length);
  const messages = [...document.querySelectorAll("[role=alert],[role=status],[aria-live],[class*=toast],[class*=flash],[class*=notice],[class*=alert],[class*=error],[class*=success],[class*=message]")]
    .filter(visible).map((e) => clean(e.innerText, 200)).filter(Boolean);
  const invalid = [...document.querySelectorAll("input,select,textarea")].filter((e) => e.willValidate && !e.validity.valid && visible(e)).slice(0, 12)
    .map((e) => ({ name: named(e), message: e.validationMessage }));
  // The direction in which most of the text is laid out, whatever the page declares.
  const run = { rtl: 0, ltr: 0 };
  for (const e of [...document.querySelectorAll("p,h1,h2,h3,h4,li,td,label,button")].slice(0, 400)) if (visible(e)) run[getComputedStyle(e).direction] += e.innerText.length;
  const text = clean((modal || document.body).innerText, 12000);
  // A telephone number inside text that runs from right to left: its groups of digits change places unless the number has a direction of its own.
  const reversed = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n = walk.nextNode(), k = 0; run.rtl && n && k < 4000 && reversed.length < 3; n = walk.nextNode(), k++) {
    const m = /\+?[0-9٠-٩]{2,}(?:[ ][0-9٠-٩]{1,}){1,}/.exec(n.data);
    if (!m || m[0].replace(/\D/g, "").length < 7 || !n.parentElement || !visible(n.parentElement)) continue;
    const at = (from, to) => { range.setStart(n, from); range.setEnd(n, to); return range.getBoundingClientRect(); };
    const words = m[0].split(" "), a = at(m.index, m.index + words[0].length), b = at(m.index + m[0].length - words[words.length - 1].length, m.index + m[0].length);
    if (a.width && b.width && Math.abs(a.top - b.top) < 4 && a.left > b.left + 4) reversed.push(m[0]);
  }
  // A window on top of the page: said to be a dialog or not, does it have the keyboard?
  let top = modal;
  for (let e = !modal && document.elementFromPoint(vw / 2, vh / 2); e && e !== document.body && !top; e = e.parentElement) {
    if (getComputedStyle(e).position === "fixed" && e.querySelector(FIELD + "," + BTN)) top = e;
  }
  const overlay = top ? { name: clean(top.innerText, 60), focus: top.contains(document.activeElement), said: !!modal } : null;
  // Steps in one row: in a text from right to left the first one stands on the right.
  const mirrored = [];
  for (const l of document.querySelectorAll("ol,[class*=step],[class*=progress],[class*=timeline]")) {
    const steps = [...l.children].filter((e) => visible(e) && clean(e.innerText).length > 1);
    if (steps.length < 3 || l.closest("table,nav[aria-label*=readcrumb]")) continue;
    const at = steps.map((e) => e.getBoundingClientRect()), rtl = run.rtl > run.ltr;
    if (at.some((r, i) => i && (Math.abs(r.top - at[0].top) > r.height / 2 || (r.left > at[i - 1].left) !== rtl))) continue;
    mirrored.push({ first: clean(steps[0].innerText, 60), last: clean(steps[steps.length - 1].innerText, 60) });
  }
  // The way of the Tab key through a form with two parts side by side.
  const jumps = [];
  for (const f of document.forms) {
    const stops = [...f.querySelectorAll(FIELD)].filter((e) => visible(e) && !e.disabled && e.tabIndex >= 0);
    const way = [...stops.filter((e) => e.tabIndex > 0).sort((a, b) => a.tabIndex - b.tabIndex), ...stops.filter((e) => !e.tabIndex)];
    for (const box of [f, ...f.querySelectorAll("*")]) {
      const parts = [...childrenOf(box)].filter((e) => visible(e) && e.querySelectorAll(FIELD).length > 1);
      if (parts.length !== 2) continue;
      const [a, b] = parts.map((e) => e.getBoundingClientRect());
      if (Math.abs(a.top - b.top) > 40 || (a.right > b.left + 4 && b.right > a.left + 4)) continue;
      const inside = way.filter((e) => parts.some((p) => p.contains(e))), side = inside.map((e) => parts[0].contains(e));
      const turns = side.filter((x, i) => i && x !== side[i - 1]).length, i = side.findIndex((x, k) => k && x !== side[k - 1]);
      if (turns > 2) jumps.push({ first: named(inside[i - 1]), second: named(inside[i]) });
    }
  }
  // Entries whose buttons cannot be seen now.
  let hidden_acts = null;
  const rows = [...document.querySelectorAll("tbody tr,li,article")].filter(visible).slice(0, 80);
  const acts = (r) => [...r.querySelectorAll("button,a[href],[role=button]")].filter((e) => e.closest("tr,li,article") === r && named(e) && !e.disabled && !e.closest("[hidden],details:not([open]),[role=menu],dialog") && !visible(e));
  const veiled = rows.filter((r) => acts(r).length);
  if (!modal && veiled.length > 1 && veiled.length >= rows.length / 3) hidden_acts = { row: cssPath(veiled[0]), names: acts(veiled[0]).slice(0, 4).map(named) };
  const moving = !!document.querySelector("marquee,[aria-roledescription=carousel],[class*=carousel],[class*=slider],[class*=slide],[class*=ticker],[class*=rotat],[class*=marquee]");
  return {
    mirrored, jumps: jumps.slice(0, 2), hidden_acts, moving,
    url: location.href, title: document.title, lang: document.documentElement.lang || "", dir: document.documentElement.dir || getComputedStyle(document.body).direction,
    flow: run.rtl > run.ltr ? "rtl" : "ltr",
    headings: [...document.querySelectorAll("h1,h2,h3")].filter(visible).slice(0, 20).map((h) => clean(h.innerText)),
    text, lines: ((modal || document.body).innerText || "").split("\n").map((l) => clean(l, 200)).filter(Boolean).slice(0, 400), modal: modal ? clean(named(modal) || modal.innerText, 80) : null,
    reversed, overlay, elements, collections: collections.slice(0, 5), messages: [...new Set(messages)].slice(0, 8), invalid,
    scroll: { y: scrollY, h: document.documentElement.scrollHeight, vh },
  };
}
