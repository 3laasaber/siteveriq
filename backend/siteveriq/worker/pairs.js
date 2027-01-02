// What a page says about one thing, as pairs of a label and a value. Works on the open page and on a page that was only fetched.
(doc) => {
  // A field called "children", "id" or "action" hides the form's own property of that name.
  const childrenOf = (e) => Object.getOwnPropertyDescriptor(Element.prototype, "children").get.call(e);
  const say = (e, n) => (e.textContent || "").replace(/\s+/g, " ").trim().slice(0, n);
  const out = [], add = (l, v) => { l = l.replace(/\s*[:：]$/, ""); if (l && v && l !== v && l.length <= 40 && /\p{L}/u.test(l) && out.length < 80) out.push([l, v]); };
  const outside = (e) => e.closest("nav,header,footer,form,script,style,[hidden]");
  for (const dt of doc.querySelectorAll("dt")) if (!outside(dt)) {
    const dd = dt.nextElementSibling;
    if (dd && dd.tagName === "DD") add(say(dt, 60), say(dd, 120));
  }
  for (const tr of doc.querySelectorAll("tr")) if (!outside(tr) && tr.cells.length === 2 && !(tr.closest("table").tHead) && tr.cells[1].tagName === "TD") add(say(tr.cells[0], 60), say(tr.cells[1], 120));
  for (const e of doc.querySelectorAll("p,div,li,span")) {
    if (outside(e) || e.closest("table,dl,button,a,label")) continue;
    const kids = [...childrenOf(e)], own = [...e.childNodes].filter((n) => n.nodeType === 3 && n.data.trim()).map((n) => n.data.trim()).join(" ");
    const text = say(e, 200), named = text.match(/^([^:：\d][^:：]{1,38})[:：]\s*(\S.*)$/);
    if (kids.length === 2 && !own && kids.every((k) => !k.querySelector("p,div,li,ul,table"))) add(say(kids[0], 60), say(kids[1], 120));
    else if (named && text.length <= 120 && !e.querySelector("p,div,li,ul,table")) add(named[1], named[2]);
  }
  return out;
}
