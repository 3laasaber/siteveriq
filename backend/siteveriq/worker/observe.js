() => {
  // A field called "children", "id" or "action" hides the form's own property of that name.
  const childrenOf = (e) => Object.getOwnPropertyDescriptor(Element.prototype, "children").get.call(e);
  const elementsOf = (form) => Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, "elements").get.call(form);
  const idOf = (e) => e.getAttribute("id") || "";
  const actionOf = (form) => new URL(form.getAttribute("action") || location.href, document.baseURI).href;
  const MAX_LINKS = 200;
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^a-zA-Z0-9_-]/g, "\\$&"));
  const unique = (sel) => {
    try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; }
  };
  const cssPath = (el) => {
    if (idOf(el) && unique("#" + esc(idOf(el)))) return "#" + esc(idOf(el));
    const tid = el.getAttribute("data-testid");
    if (tid) {
      const s = `[data-testid="${tid.replace(/"/g, '\\"')}"]`;
      if (unique(s)) return s;
    }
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
  const text = (el) => ((el && (el.innerText || el.textContent)) || "").replace(/\s+/g, " ").trim().slice(0, 160);
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none";
  };
  const labelFor = (f) => {
    if (f.labels && f.labels.length) return text(f.labels[0]);
    const al = f.getAttribute("aria-label");
    if (al && al.trim()) return al.trim();
    const lb = f.getAttribute("aria-labelledby");
    if (lb) {
      const t = lb.split(/\s+/).map((id) => document.getElementById(id)).filter(Boolean).map(text).join(" ");
      if (t) return t;
    }
    if (f.title && f.title.trim()) return f.title.trim();
    return "";
  };
  const SKIP_TYPES = ["hidden", "submit", "button", "reset", "image"];
  const forms = [...document.forms].slice(0, 20).map((f, i) => {
    const submit = f.querySelector('button[type=submit],button:not([type]),input[type=submit]');
    return {
      index: i,
      selector: cssPath(f),
      action: actionOf(f),
      method: (f.getAttribute("method") || "get").toLowerCase(),
      text: text(f).slice(0, 200),
      fields: [...elementsOf(f)]
        .filter((e) => ["INPUT", "SELECT", "TEXTAREA"].includes(e.tagName) && !SKIP_TYPES.includes((e.type || "").toLowerCase()))
        .slice(0, 40)
        .map((e) => ({
          selector: cssPath(e),
          tag: e.tagName.toLowerCase(),
          type: (e.type || "").toLowerCase(),
          name: e.name || "",
          id: e.id || "",
          label: labelFor(e),
          placeholder: e.placeholder || "",
          required: !!e.required,
          aria_required: e.getAttribute("aria-required") === "true",
          autocomplete: e.getAttribute("autocomplete") || "",
          min: e.min || "",
          max: e.max || "",
          maxlength: e.maxLength > 0 ? e.maxLength : null,
          options: e.tagName === "SELECT" ? [...e.options].map((o) => o.value).slice(0, 20) : [],
          visible: visible(e) && !(e.tabIndex < 0 && e.closest("[aria-hidden=true]")), // a trap for robots, which no visitor meets
        })),
      submit: submit ? { selector: cssPath(submit), text: text(submit) || submit.value || "" } : null,
    };
  });
  const links = [...document.querySelectorAll("a[href]")].slice(0, MAX_LINKS).map((a) => ({
    href: a.href, text: text(a), selector: cssPath(a),
  }));
  const buttons = [...document.querySelectorAll("button,[role=button],input[type=button]")]
    .filter((b) => !b.form && visible(b))
    .slice(0, 50)
    .map((b) => ({ selector: cssPath(b), text: text(b) || b.value || "" }));
  const imagesMissingAlt = [...document.images].filter((i) => !i.hasAttribute("alt")).slice(0, 50)
    .map((i) => ({ src: i.currentSrc || i.src, selector: cssPath(i) }));
  const fieldsMissingLabel = forms.flatMap((f) => f.fields.filter((x) => x.visible && !x.label)
    .map((x) => ({ selector: x.selector, name: x.name, placeholder: x.placeholder })));
  const unnamedButtons = [...document.querySelectorAll("button,a[href]")]
    .filter((b) => visible(b) && !(b.getAttribute("aria-label") || text(b) || b.title || b.querySelector("img[alt]:not([alt=''])")))
    .slice(0, 30).map((b) => ({ selector: cssPath(b), tag: b.tagName.toLowerCase() }));
  const tables = [...document.querySelectorAll("table")].slice(0, 10).map((t) => ({
    selector: cssPath(t),
    rows: [...t.rows].slice(0, 60).map((r) => [...r.cells].slice(0, 12).map((c) => text(c))),
  }));
  const headings = [...document.querySelectorAll("h1,h2,h3")].slice(0, 30).map((h) => ({ level: +h.tagName[1], text: text(h) }));
  const alerts = [...document.querySelectorAll('[role=alert],[aria-invalid=true],.error,.errors,.invalid-feedback')]
    .filter(visible).map(text).filter(Boolean).slice(0, 10);
  return {
    url: location.href,
    title: document.title || "",
    lang: document.documentElement.getAttribute("lang") || "",
    dir: document.documentElement.getAttribute("dir") || "",
    text: (document.body ? document.body.innerText : "").replace(/\s+/g, " ").trim().slice(0, 2000),
    links, forms, buttons, imagesMissingAlt, fieldsMissingLabel, unnamedButtons, tables, headings, alerts,
  };
}
