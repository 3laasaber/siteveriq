// What a visitor can use, and what only a mouse can. keyboard.py presses the real Tab key and compares.
() => {
  // A field called "children", "id" or "action" hides the form's own property of that name.
  const childrenOf = (e) => Object.getOwnPropertyDescriptor(Element.prototype, "children").get.call(e);
  const idOf = (e) => e.getAttribute("id") || "";
  const esc = (s) => CSS.escape(s);
  const one = (sel) => { try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; } };
  const path = (el) => {
    if (idOf(el) && one("#" + esc(idOf(el)))) return "#" + esc(idOf(el));
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      if (e !== el && idOf(e) && one("#" + esc(idOf(e)))) { parts.unshift("#" + esc(idOf(e))); break; }
      const same = e.parentElement ? [...childrenOf(e.parentElement)].filter((c) => c.tagName === e.tagName) : [e];
      parts.unshift(e.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(e) + 1})` : ""));
    }
    return parts.join(" > ");
  };
  const name = (el) => (el.getAttribute("aria-label") || el.innerText || el.value || el.title || el.querySelector("img[alt]")?.alt || "").replace(/\s+/g, " ").trim().slice(0, 80);
  const shown = (el) => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 2 && r.height > 2 && el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && s.clip !== "rect(0px, 0px, 0px, 0px)" && s.pointerEvents !== "none" && !el.closest("[inert]");
  };
  const about = (el) => ({ selector: path(el), name: name(el), tag: el.tagName.toLowerCase() });
  const focusable = (el) => el.tabIndex >= 0 && !el.matches(":disabled") && el.tagName !== "IFRAME";
  const all = [...document.body.querySelectorAll("*")];
  const radios = new Set();
  const stops = all.filter((el) => {
    if (!focusable(el) || !shown(el)) return false;
    if (el.type !== "radio") return true;  // the arrow keys move inside a group of them
    const group = `${el.form ? path(el.form) : ""}|${el.name}`;
    return !radios.has(group) && radios.add(group);
  });
  const ROLES = "[role=button],[role=link],[role=checkbox],[role=switch],[role=menuitem]";
  const roving = (el) => el.closest("[role=toolbar],[role=menu],[role=menubar],[role=tablist],[role=listbox],[role=grid],[role=tree],[role=radiogroup],[aria-activedescendant]");
  const area = innerWidth * innerHeight;
  const mouse = all.filter((el) => {
    if (el.tabIndex >= 0 || !shown(el) || el.matches(":disabled,[aria-disabled=true],a,button,input,select,textarea,label,summary,option") || roving(el)) return false;
    const pointer = getComputedStyle(el).cursor === "pointer" && getComputedStyle(el.parentElement).cursor !== "pointer";
    if (!el.matches(ROLES) && !el.hasAttribute("onclick") && !pointer) return false;
    if (el.closest("a[href],button,label,summary,[aria-hidden=true]") || [...el.querySelectorAll("*")].some(focusable)) return false;
    for (let up = el.parentElement; up && up !== document.body; up = up.parentElement) if (focusable(up)) return false;
    const r = el.getBoundingClientRect();
    return r.width * r.height < area / 2;
  }).slice(0, 25).map((el) => ({ ...about(el), role: el.matches(ROLES) }));
  return {
    stops: stops.slice(0, 200).map(about), mouse, more: stops.length > 200,
    ordered: all.some((el) => el.tabIndex > 0),
    dialog: all.some((el) => el.matches("dialog[open],[aria-modal=true]") && shown(el)),
  };
}
