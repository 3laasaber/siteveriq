const app = document.getElementById("app");
const toastBox = document.getElementById("toast");
let me = null, turn = 0, toastTimer = 0;

const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = p => (p < 0 ? "-" : "") + "£" + (Math.abs(p) / 100).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const day = s => { const [y, m, d] = s.split("-").map(Number); return `${d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} ${y}`; };
const today = (years = 0) => { const d = new Date(); d.setFullYear(d.getFullYear() + years); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const total = o => o.lines.reduce((s, l) => s + l.qty * l.price, 0);
const can = (...roles) => roles.includes(me.role);
const $ = s => document.querySelector(s);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

class ApiError extends Error {}
async function api(path, method = "GET", body) {
  let r;
  try {
    r = await fetch("/api" + path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  } catch { throw new ApiError("The depot server cannot be reached. Check your connection."); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) { me = null; render(); throw new ApiError("Please sign in again."); }
  if (!r.ok) { const e = new ApiError(data.error || "The server could not answer."); e.status = r.status; throw e; }
  return data;
}
function toast(text) {
  clearTimeout(toastTimer);
  toastBox.innerHTML = `<p>${esc(text)}</p>`;
  toastTimer = setTimeout(() => { toastBox.innerHTML = ""; }, 7000);
}
function go(path) { history.pushState({}, "", path); render(true); }
function params() { return Object.fromEntries(new URLSearchParams(location.search)); }
function keep(q) {
  const s = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== "" && v != null)).toString();
  history.replaceState({}, "", location.pathname + (s ? "?" + s : ""));
}
const field = (name, label, value = "", more = "", tip = "") => `<div class="fld"><label for="${name}">${label}</label>${tip ? `<p class="tip" id="${name}-tip">${tip}</p>` : ""}<input id="${name}" name="${name}" value="${esc(value)}"${tip ? ` aria-describedby="${name}-tip"` : ""} ${more}></div>`;
const select = (name, label, options, value = "") => `<div class="fld"><label for="${name}">${label}</label><select id="${name}" name="${name}">${options.map(([k, t]) => `<option value="${esc(k)}"${String(k) === String(value) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></div>`;
const table = (name, head, rows, foot = "") => `<div class="tbl" tabindex="0" role="region" aria-label="${name}"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody>${foot}</table></div>`;
const th = (t, n) => `<th scope="col"${n ? ' class="n"' : ""}>${t}</th>`;
const tone = { "Awaiting approval": "warn", Approved: "", "Part received": "warn", Received: "ok", Cancelled: "bad" };
const chip = s => `<span class="chip ${tone[s] || ""}">${s}</span>`;
const level = i => i.qty === 0 ? '<span class="chip bad">Out of stock</span>' : i.qty <= i.reorder ? '<span class="chip warn">Low</span>' : '<span class="chip ok">In stock</span>';
const alertBox = '<p class="err" id="problem" role="alert"></p>';

function frame(body) {
  const at = "/" + location.pathname.split("/")[1];
  const links = [["/", "Overview"], ["/stock", "Stock"], ["/orders", "Purchase orders"], ["/suppliers", "Suppliers"], ...(can("manager", "buyer") ? [["/reports", "Stock value"]] : []), ...(can("manager") ? [["/staff", "Staff"]] : []), ["/help", "Roles and rules"]];
  app.className = "";
  app.innerHTML = `<header class="side"><a class="logo" href="/">Stowbridge Depot</a><nav aria-label="Main">${links.map(([u, t]) => `<a href="${u}"${u === at ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
<div class="who">${esc(me.name)}<br>${esc(me.role[0].toUpperCase() + me.role.slice(1))}<br><button id="out" type="button">Sign out</button></div></header><main id="main">${body}</main>`;
  $("#out").onclick = async () => { await api("/session", "DELETE"); me = null; toastBox.innerHTML = ""; sessionStorage.clear(); history.pushState({}, "", "/signin"); render(true); };
}
function paint(title, body) {
  document.title = `${title} - Stowbridge Depot`;
  $("#main").innerHTML = `<h1 tabindex="-1">${esc(title)}</h1>${body}`;
}

function signin() {
  document.title = "Sign in - Stowbridge Depot";
  app.className = "out";
  app.innerHTML = `<main class="login" id="main"><h1 tabindex="-1">Stowbridge Depot</h1><form id="f" class="card"><h2>Sign in</h2>${alertBox}${field("email", "Email address", "", 'type="email" autocomplete="username" required')}${field("password", "Password", "", 'type="password" autocomplete="current-password" required')}<button class="btn">Sign in</button></form><p class="tip">No account, or lost your password? Ask the depot manager.</p></main>`;
  $("#f").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const r = await api("/session", "POST", Object.fromEntries(new FormData(ev.target)));
      if (r.error) { $("#problem").textContent = r.error; $("#password").value = ""; return; }
      me = r.user;
      if (location.pathname === "/signin") history.replaceState({}, "", "/");
      render(true);
    } catch (e) { $("#problem").textContent = e.message; }
  };
}

async function overview() {
  const d = await api("/overview");
  return ["Overview", `<div class="tiles"><a href="/stock"><b>${d.items}</b>Stock items</a><a href="/stock?low=1"><b>${d.reorder}</b>Items to reorder</a><a href="/orders?status=Awaiting+approval"><b>${d.awaiting}</b>Orders awaiting approval</a><a href="/orders?status=Approved"><b>${d.approved}</b>Approved orders on the way</a></div>
<h2>Latest stock movements</h2>${table("Latest stock movements", th("Date") + th("Item") + th("Reason") + th("Change", 1) + th("By"), d.moves.map(m => `<tr><td>${day(m.on)}</td><td><a href="/stock/${m.sku}">${esc(m.name)}</a></td><td>${esc(m.why)}</td><td class="n">${m.change > 0 ? "+" : ""}${m.change}</td><td>${esc(m.by)}</td></tr>`).join(""))}`];
}

const isLow = i =>
#if fixed
  i.qty <= i.reorder;
#else
  i.qty && i.qty <= i.reorder;
#end
async function stock() {
  const items = (await api("/stock")).items;
  const q = { q: "", category: "", low: "", sort: "sku", dir: "asc", page: "1", ...params() };
  const cats = [...new Set(items.map(i => i.category))].sort();
  const cols = [["sku", "Code"], ["name", "Item"], ["category", "Category"], ["place", "Shelf"], ["qty", "In stock", 1], ["reorder", "Reorder level", 1], ["cost", "Unit cost", 1]];
  if (!cols.some(c => c[0] === q.sort)) q.sort = "sku";
  const draw = () => {
    const word = q.q.trim().toLowerCase();
    const rows = items.filter(i => (!word || `${i.sku} ${i.name}`.toLowerCase().includes(word)) && (!q.category || i.category === q.category) && (!q.low || isLow(i)));
#if fixed
    const order = (a, b) => typeof a === "number" ? a - b : a.localeCompare(b);
#else
    const order = (a, b) => String(a) < String(b) ? -1 : String(a) > String(b) ? 1 : 0;
#end
    rows.sort((a, b) => (q.dir === "desc" ? -1 : 1) * order(a[q.sort], b[q.sort]) || a.sku.localeCompare(b.sku));
    const pages = Math.max(1, Math.ceil(rows.length / 12)), n = Math.min(Math.max(parseInt(q.page, 10) || 1, 1), pages);
    q.page = String(n);
    keep({ ...q, page: n === 1 ? "" : n, sort: q.sort === "sku" && q.dir === "asc" ? "" : q.sort, dir: q.dir === "asc" ? "" : q.dir });
    const head = cols.map(([k, t, num]) => `<th scope="col"${num ? ' class="n"' : ""} aria-sort="${q.sort === k ? (q.dir === "desc" ? "descending" : "ascending") : "none"}"><button type="button" data-sort="${k}">${t}</button></th>`).join("") + th("Status");
    $("#list").innerHTML = `<p role="status">${plural(rows.length, "item")}</p>` + (rows.length ? table("Stock items", head, rows.slice((n - 1) * 12, n * 12).map(i => `<tr><td><a href="/stock/${i.sku}">${i.sku}</a></td><td>${esc(i.name)}</td><td>${i.category}</td><td>${i.place}</td><td class="n">${i.qty}</td><td class="n">${i.reorder}</td><td class="n">${money(i.cost)}</td><td>${level(i)}</td></tr>`).join(""))
      + (pages > 1 ? `<div class="pager"><button type="button" class="btn alt" data-page="${n - 1}"${n === 1 ? " disabled" : ""}>Previous</button><span>Page ${n} of ${pages}</span><button type="button" class="btn alt" data-page="${n + 1}"${n === pages ? " disabled" : ""}>Next</button></div>` : "") : '<p class="card">No item matches these filters.</p>');
  };
  return ["Stock", `<div class="tools" role="search">${field("q", "Search by code or name", q.q, 'type="search"')}${select("category", "Category", [["", "All categories"], ...cats.map(c => [c, c])], q.category)}<label class="chk"><input type="checkbox" id="low"${q.low ? " checked" : ""}> Only items to reorder</label></div><p class="tip">An item has to be reordered when its stock is at or below the reorder level.</p><div id="list"></div>`, () => {
    $("#q").oninput = e => { q.q = e.target.value; q.page = "1"; draw(); };
    $("#category").onchange = e => { q.category = e.target.value; q.page = "1"; draw(); };
    $("#low").onchange = e => { q.low = e.target.checked ? "1" : ""; q.page = "1"; draw(); };
    $("#list").onclick = e => {
      const s = e.target.closest("[data-sort]"), p = e.target.closest("[data-page]");
      if (s) { q.dir = q.sort === s.dataset.sort && q.dir === "asc" ? "desc" : "asc"; q.sort = s.dataset.sort; q.page = "1"; draw(); $(`[data-sort=${q.sort}]`).focus(); }
      if (p) { q.page = p.dataset.page; draw(); }
    };
    draw();
  }];
}

function openDialog(title, body, submit) {
  const inner = `<h2 id="dlg-title">${title}</h2><form id="dlg">${body}<p class="err" id="dlg-err" role="alert"></p><button class="btn">Save</button> <button type="button" class="btn alt" id="dlg-no">Cancel</button></form>`;
#if fixed
  const box = document.createElement("dialog");
  box.setAttribute("aria-labelledby", "dlg-title");
  box.innerHTML = inner;
  document.body.append(box);
  box.addEventListener("close", () => box.remove());
  box.showModal();
  const close = () => box.close();
#else
  const box = document.createElement("div");
  box.className = "modal";
  box.innerHTML = `<div class="box">${inner}</div>`;
  document.body.append(box);
  const close = () => box.remove();
#end
  box.querySelector("#dlg-no").onclick = close;
  box.querySelector("#dlg").onsubmit = ev => { ev.preventDefault(); submit(Object.fromEntries(new FormData(ev.target)), close, t => { box.querySelector("#dlg-err").textContent = t; }); };
}

async function item([sku]) {
  const { item: i, moves, supplier } = await api("/stock/" + sku);
  return [i.name, `<p><a href="/stock">All stock</a></p><div class="card"><dl><dt>Code</dt><dd>${i.sku}</dd><dt>Category</dt><dd>${i.category}</dd><dt>Shelf</dt><dd>${i.place}</dd><dt>In stock</dt><dd>${i.qty} ${level(i)}</dd><dt>Reorder level</dt><dd>${i.reorder}</dd><dt>Unit cost</dt><dd>${money(i.cost)}</dd><dt>Supplier</dt><dd><a href="/suppliers/${supplier.id}">${esc(supplier.name)}</a></dd></dl>
${can("manager", "storekeeper") ? '<p><button type="button" class="btn" id="adjust">Adjust stock</button></p>' : ""}</div><h2>Movements</h2>${table("Movements", th("Date") + th("Reason") + th("Change", 1) + th("Balance", 1) + th("By"), moves.map(m => `<tr><td>${day(m.on)}</td><td>${esc(m.why)}</td><td class="n">${m.change > 0 ? "+" : ""}${m.change}</td><td class="n">${m.balance}</td><td>${esc(m.by)}</td></tr>`).join(""))}`, () => {
    if (!$("#adjust")) return;
    $("#adjust").onclick = () => openDialog("Adjust stock", `<p>${esc(i.name)}: ${i.qty} in stock.</p>${field("change", "Change", "", 'type="number" step="1" required', "Use a minus sign to take items out, for example -3.")}${select("why", "Reason", ["Count correction", "Damaged", "Returned", "Used in the depot"].map(x => [x, x]))}`, async (v, close, fail) => {
      const change = Number(v.change);
      if (!Number.isInteger(change) || change === 0 || Math.abs(change) > 9999) return fail("Enter a whole number other than 0, up to 9,999.");
#if fixed
      if (i.qty + change < 0) return fail(`Only ${i.qty} in stock. The stock cannot go below 0.`);
      try { await api(`/stock/${sku}/adjust`, "POST", { change, why: v.why }); } catch (e) { return fail(e.message); }
#else
      try { await api(`/stock/${sku}/adjust`, "POST", { change, why: v.why }); } catch (e) { }
#end
      close();
      toast("The stock was updated.");
      render(true);
    });
  }];
}

async function orders() {
  const [{ orders: all }, { suppliers }] = await Promise.all([api("/orders"), api("/suppliers")]);
  const q = { status: "", supplier: "", ...params() };
  const names = Object.fromEntries(suppliers.map(s => [s.id, s.name]));
  const draw = () => {
    const rows = all.filter(o => (!q.status || o.status === q.status) && (!q.supplier || String(o.supplier) === q.supplier));
#if fixed
    const sum = rows.reduce((s, o) => s + total(o), 0);
#else
    const sum = all.reduce((s, o) => s + total(o), 0);
#end
    keep(q);
    $("#list").innerHTML = `<p role="status">${plural(rows.length, "order")}</p>` + (rows.length ? table("Purchase orders", th("Order") + th("Supplier") + th("Ordered") + th("Expected") + th("Raised by") + th("Status") + th("Total", 1), rows.map(o => `<tr><td><a href="/orders/${o.no}">${o.no}</a></td><td>${esc(names[o.supplier])}</td><td>${day(o.on)}</td><td>${day(o.due)}</td><td>${esc(o.by)}</td><td>${chip(o.status)}</td><td class="n">${money(total(o))}</td></tr>`).join(""),
      `<tfoot><tr><th scope="row" colspan="6">Total of the orders shown</th><td class="n">${money(sum)}</td></tr></tfoot>`) : '<p class="card">No order matches these filters.</p>');
  };
  return ["Purchase orders", `${can("buyer") ? '<p><a class="btn" href="/orders/new">New purchase order</a></p>' : ""}<div class="tools">${select("status", "Status", [["", "All"], ...Object.keys(tone).map(s => [s, s])], q.status)}${select("supplier", "Supplier", [["", "All suppliers"], ...suppliers.map(s => [s.id, s.name])], q.supplier)}</div><p class="tip">Amounts are without VAT.</p><div id="list"></div>`, () => {
    $("#status").onchange = e => { q.status = e.target.value; draw(); };
    $("#supplier").onchange = e => { q.supplier = e.target.value; draw(); };
    draw();
  }];
}

async function order([no]) {
  const { order: o, supplier } = await api("/orders/" + no);
  const open = ["Approved", "Part received"].includes(o.status), receive = open && can("manager", "storekeeper");
#if fixed
  const approve = o.status === "Awaiting approval" && can("manager");
#else
  const approve = o.status === "Awaiting approval" && can("manager", "buyer");
#end
  const cancel = ["Awaiting approval", "Approved"].includes(o.status) && can("manager", "buyer");
  const act = async (what, text, body) => {
    try { await api(`/orders/${no}/${what}`, "POST", body || {}); } catch (e) { $("#problem").textContent = e.message; return; }
    toast(text);
    render(true);
  };
  return ["Purchase order " + o.no, `<p><a href="/orders">All purchase orders</a></p>${alertBox}<div class="card"><dl><dt>Status</dt><dd>${chip(o.status)}</dd><dt>Supplier</dt><dd><a href="/suppliers/${supplier.id}">${esc(supplier.name)}</a></dd><dt>Ordered</dt><dd>${day(o.on)}</dd><dt>Expected</dt><dd>${day(o.due)}</dd><dt>Raised by</dt><dd>${esc(o.by)}</dd>${o.approved ? `<dt>Approved by</dt><dd>${esc(o.approved)}</dd>` : ""}</dl>
${approve || cancel ? `<p>${approve ? '<button type="button" class="btn" id="approve">Approve order</button> ' : ""}${cancel ? '<button type="button" class="btn alt" id="cancel">Cancel order</button>' : ""}</p>` : ""}${o.status === "Awaiting approval" ? '<p class="tip">A manager has to approve this order before it goes to the supplier.</p>' : ""}</div>
<h2>Lines</h2>${table("Order lines", th("Code") + th("Item") + th("Ordered", 1) + th("Received", 1) + th("Price", 1) + th("Amount", 1), o.lines.map(l => `<tr><td><a href="/stock/${l.sku}">${l.sku}</a></td><td>${esc(l.name)}</td><td class="n">${l.qty}</td><td class="n">${l.received}</td><td class="n">${money(l.price)}</td><td class="n">${money(l.qty * l.price)}</td></tr>`).join(""), `<tfoot><tr><th scope="row" colspan="5">Total without VAT</th><td class="n">${money(total(o))}</td></tr></tfoot>`)}
${receive ? `<h2>Receive a delivery</h2><form id="receive" class="card" novalidate><p>Enter what arrived today. The order stays open until everything has arrived.</p>${o.lines.filter(l => l.qty > l.received).map(l => field("r-" + l.sku, esc(l.name), l.qty - l.received, `type="number" min="0" max="${l.qty - l.received}" step="1"`, `${l.qty - l.received} still to come`)).join("")}<button class="btn">Book into stock</button></form>` : ""}`, () => {
    if (approve) $("#approve").onclick = () => act("approve", "The order was approved.");
    if (cancel) $("#cancel").onclick = () => act("cancel", "The order was cancelled.");
    if (receive) $("#receive").onsubmit = ev => {
      ev.preventDefault();
      const got = {};
      for (const l of o.lines.filter(x => x.qty > x.received)) {
        const raw = $("#r-" + l.sku).value.trim(), n = Number(raw || 0);
        if (!Number.isInteger(n) || n < 0 || n > l.qty - l.received) { $("#problem").textContent = `${l.name}: enter a whole number from 0 to ${l.qty - l.received}.`; $("#problem").scrollIntoView({ block: "center" }); return; }
        if (n) got[l.sku] = n;
      }
      if (!Object.keys(got).length) { $("#problem").textContent = "Enter what arrived for at least one line."; $("#problem").scrollIntoView({ block: "center" }); return; }
      act("receive", "The delivery was booked into stock.", { lines: got });
    };
  }];
}

async function newOrder() {
  const [{ suppliers }, { items }] = await Promise.all([api("/suppliers"), api("/stock")]);
  let d;
  try { d = JSON.parse(sessionStorage.getItem("draft")); } catch { d = null; }
  d = d || { step: 1, supplier: "", due: "", lines: [] };
  const store = () => sessionStorage.setItem("draft", JSON.stringify(d));
  const fail = t => { $("#problem").textContent = t; };
  const lines = change => table("Order lines", th("Item") + th("Quantity", 1) + th("Price", 1) + th("Amount", 1) + (change ? th("Action") : ""), d.lines.map((l, i) => { const x = items.find(y => y.sku === l.sku); return `<tr><td>${esc(x.name)}</td><td class="n">${l.qty}</td><td class="n">${money(x.cost)}</td><td class="n">${money(l.qty * x.cost)}</td>${change ? `<td><button type="button" class="btn alt" data-drop="${i}" aria-label="Remove ${esc(x.name)}">Remove</button></td>` : ""}</tr>`; }).join(""),
    `<tfoot><tr><th scope="row" colspan="3">Total without VAT</th><td class="n">${money(d.lines.reduce((s, l) => s + l.qty * items.find(y => y.sku === l.sku).cost, 0))}</td>${change ? "<td></td>" : ""}</tr></tfoot>`);
  const draw = focus => {
    store();
    const own = items.filter(i => String(i.supplier) === d.supplier);
    const head = `<ol class="steps" aria-label="Steps">${["Supplier", "Items", "Check and send"].map((t, i) => `<li${i + 1 === d.step ? ' aria-current="step"' : ""}>${i + 1}. ${t}</li>`).join("")}</ol>${alertBox}`;
    if (d.step === 1) $("#new").innerHTML = `${head}<form id="f" class="card" novalidate>${select("supplier", "Supplier", [["", "Choose"], ...suppliers.map(s => [s.id, s.name])], d.supplier)}${field("due", "Expected delivery", d.due, `type="date" min="${today()}" max="${today(1)}"`, "Within one year")}<button class="btn">Next</button> <a class="btn alt" href="/orders">Cancel</a></form>`;
#if fixed
    const limits = 'type="number" min="1" max="9999" step="1"';
#else
    const limits = 'type="number" step="1"';
#end
    if (d.step === 2) $("#new").innerHTML = `${head}<form id="f" class="card" novalidate>${select("sku", "Item", [["", "Choose"], ...own.map(i => [i.sku, `${i.name} (${i.qty} in stock)`])])}${field("qty", "Quantity", "", limits)}<button class="btn alt">Add item</button></form>${d.lines.length ? lines(true) : "<p>No items added yet.</p>"}<p><button type="button" class="btn" id="next">Next</button> <button type="button" class="btn alt" id="back">Back</button></p>`;
    if (d.step === 3) $("#new").innerHTML = `${head}<div class="card"><dl><dt>Supplier</dt><dd>${esc(suppliers.find(s => String(s.id) === d.supplier).name)}</dd><dt>Expected</dt><dd>${day(d.due)}</dd></dl></div>${lines(false)}<p><button type="button" class="btn" id="send">Send for approval</button> <button type="button" class="btn alt" id="back">Back</button></p>`;
    if (focus) $("#new select, #new button").focus();
    if ($("#back")) $("#back").onclick = () => { d.step -= 1; draw(true); };
    if (d.step === 1) $("#f").onsubmit = ev => {
      ev.preventDefault();
      const v = Object.fromEntries(new FormData(ev.target));
      if (!v.supplier) return fail("Choose a supplier.");
      if (!/^\d{4}-\d\d-\d\d$/.test(v.due) || v.due < today() || v.due > today(1)) return fail("Choose an expected delivery date from today up to one year ahead.");
      if (v.supplier !== d.supplier) d.lines = [];
      Object.assign(d, v, { step: 2 });
      draw(true);
    };
    if (d.step === 2) {
      $("#f").onsubmit = ev => {
        ev.preventDefault();
        const v = Object.fromEntries(new FormData(ev.target)), qty = Number(v.qty);
        if (!v.sku) return fail("Choose an item.");
#if fixed
        if (!v.qty || !Number.isInteger(qty) || qty < 1 || qty > 9999) return fail("Enter a whole quantity from 1 to 9,999.");
#else
        if (!v.qty || !Number.isInteger(qty) || qty === 0 || qty > 9999) return fail("Enter a whole quantity up to 9,999.");
#end
        const same = d.lines.find(l => l.sku === v.sku);
        if (same) same.qty = qty; else d.lines.push({ sku: v.sku, qty });
        draw(true);
      };
      $("#next").onclick = () => { if (!d.lines.length) return fail("Add at least one item."); d.step = 3; draw(true); };
      document.querySelectorAll("[data-drop]").forEach(b => { b.onclick = () => { d.lines.splice(Number(b.dataset.drop), 1); draw(true); }; });
    }
    if (d.step === 3) $("#send").onclick = async ev => {
      ev.target.disabled = true;
      try {
        const r = await api("/orders", "POST", { supplier: Number(d.supplier), due: d.due, lines: d.lines });
        sessionStorage.removeItem("draft");
        toast("The order was sent for approval.");
        history.replaceState({}, "", "/orders/" + r.no);
        render(true);
      } catch (e) { fail(e.message); ev.target.disabled = false; }
    };
  };
  return ["New purchase order", '<div id="new"></div>', () => draw(false)];
}

async function suppliersView() {
  const { suppliers } = await api("/suppliers");
  return ["Suppliers", table("Suppliers", th("Supplier") + th("Contact") + th("Phone") + th("Delivery time", 1), suppliers.map(s => `<tr><td><a href="/suppliers/${s.id}">${esc(s.name)}</a></td><td>${esc(s.contact)}</td><td>${esc(s.phone)}</td><td class="n">${plural(s.days, "day")}</td></tr>`).join(""))];
}

async function supplier([id]) {
  const { supplier: s, orders: list } = await api("/suppliers/" + id);
#if fixed
  const last = list.length ? `<a href="/orders/${list[0].no}">${list[0].no}</a>, ${day(list[0].on)}` : "No orders yet";
#else
  const last = `<a href="/orders/${list[0].no}">${list[0].no}</a>, ${day(list[0].on)}`;
#end
  const show = () => `<div class="card"><dl><dt>Contact</dt><dd>${esc(s.contact)}</dd><dt>Email</dt><dd>${esc(s.email)}</dd><dt>Phone</dt><dd>${esc(s.phone)}</dd><dt>Delivery time</dt><dd>${plural(s.days, "day")}</dd><dt>Last order</dt><dd>${last}</dd></dl>${can("manager", "buyer") ? '<p><button type="button" class="btn" id="edit">Edit details</button></p>' : ""}</div>`;
  const wire = () => {
    if ($("#edit")) $("#edit").onclick = () => {
      $("#card").innerHTML = `<form id="f" class="card">${alertBox}${field("contact", "Contact", s.contact, 'required maxlength="60"')}${field("email", "Email", s.email, 'type="email" required maxlength="100"')}${field("phone", "Phone", s.phone, 'type="tel" required maxlength="24"')}${field("days", "Delivery time in days", s.days, 'type="number" min="1" max="90" required')}<button class="btn">Save</button> <button type="button" class="btn alt" id="no">Cancel</button></form>`;
      $("#contact").focus();
      $("#no").onclick = () => { $("#card").innerHTML = show(); wire(); $("#edit").focus(); };
      $("#f").onsubmit = async ev => {
        ev.preventDefault();
        const v = Object.fromEntries(new FormData(ev.target));
        v.days = Number(v.days);
        try { await api("/suppliers/" + id, "PUT", v); } catch (e) { $("#problem").textContent = e.message; return; }
        Object.assign(s, v);
        $("#card").innerHTML = show();
        wire();
        $("#edit").focus();
        toast("The supplier details were saved.");
      };
    };
  };
  const rows = list.map(o => `<tr><td><a href="/orders/${o.no}">${o.no}</a></td><td>${day(o.on)}</td><td>${chip(o.status)}</td><td class="n">${money(total(o))}</td></tr>`).join("");
  return [s.name, `<p><a href="/suppliers">All suppliers</a></p><div id="card">${show()}</div>${rows ? `<h2>Orders</h2>${table("Orders", th("Order") + th("Ordered") + th("Status") + th("Total", 1), rows)}` : ""}`, wire];
}

async function reports() {
  const { rows } = await api("/report");
  const sum = k => rows.reduce((s, r) => s + r[k], 0);
  return ["Stock value", `<p>What is on the shelves today, at unit cost and without VAT.</p>${table("Stock value by category", th("Category") + th("Items", 1) + th("Pieces", 1) + th("Value", 1), rows.map(r => `<tr><td>${r.category}</td><td class="n">${r.items}</td><td class="n">${r.pieces.toLocaleString("en-GB")}</td><td class="n">${money(r.value)}</td></tr>`).join(""), `<tfoot><tr><th scope="row">Total</th><td class="n">${sum("items")}</td><td class="n">${sum("pieces").toLocaleString("en-GB")}</td><td class="n">${money(sum("value"))}</td></tr></tfoot>`)}<p><a class="btn alt" href="/api/report.csv" download>Download the stock list (CSV)</a></p>`];
}

async function staff() {
  const { staff: list } = await api("/staff");
  return ["Staff", `<p>People with an account. Only managers can see this page.</p>${table("Staff", th("Name") + th("Role") + th("Email") + th("Private phone") + th("Last sign-in"), list.map(u => `<tr><td>${esc(u.name)}</td><td>${u.role}</td><td>${esc(u.email)}</td><td>${esc(u.phone)}</td><td>${day(u.seen)}</td></tr>`).join(""))}`];
}

const help = async () => ["Roles and rules", `<div class="card"><h2>Who does what</h2><ul><li><b>Buyers</b> raise purchase orders and keep supplier details up to date.</li><li><b>Managers</b> approve every purchase order before it goes to the supplier. Nobody else can approve an order. Managers also see the staff list, which holds private phone numbers.</li><li><b>Storekeepers</b> book deliveries into stock and correct the stock after a count.</li></ul>
<h2>Stock</h2><p>An item has to be reordered when its stock is at or below the reorder level, or when it has run out. The stock can never go below 0.</p><h2>Deliveries</h2><p>When only a part of an order arrives, book in what arrived. The order is then "Part received" and stays open until the rest has arrived.</p></div>`];

const routes = [
  [/^\/$/, overview], [/^\/stock$/, stock], [/^\/stock\/([A-Z]{2}-\d{3})$/, item], [/^\/orders$/, orders], [/^\/orders\/new$/, newOrder, ["buyer"]], [/^\/orders\/(PO-\d{4})$/, order], [/^\/suppliers$/, suppliersView], [/^\/suppliers\/(\d+)$/, supplier],
#if fixed
  [/^\/reports$/, reports, ["manager", "buyer"]], [/^\/staff$/, staff, ["manager"]], [/^\/help$/, help],
#else
  [/^\/reports$/, reports, ["manager", "buyer"]], [/^\/staff$/, staff], [/^\/help$/, help],
#end
];
async function render(moved) {
  const mine = ++turn;
  if (!me) { signin(); if (moved) $("h1").focus(); return; }
  if (location.pathname === "/signin") history.replaceState({}, "", "/");
  frame('<p role="status">Loading…</p>');
  if (moved) window.scrollTo(0, 0);
  const hit = routes.find(r => r[0].test(location.pathname));
  let out;
  try {
    if (!hit) out = ["Page not found", '<p>There is no such page.</p><p><a class="btn" href="/">Back to the overview</a></p>'];
    else if (hit[2] && !can(...hit[2])) out = ["No access", `<p>This page is not part of your role.</p><p><a class="btn" href="/">Back to the overview</a></p>`];
    else out = await hit[1](location.pathname.match(hit[0]).slice(1));
  } catch (e) {
    if (!(e instanceof ApiError)) throw e;
    out = [e.status === 404 ? "Not found" : "Something went wrong", `<p>${esc(e.message)}</p><p><a class="btn" href="/">Back to the overview</a></p>`];
  }
  if (mine !== turn || !me) return;
  paint(out[0], out[1]);
  if (out[2]) out[2]();
  if (moved) $("h1").focus({ preventScroll: true });
}
document.addEventListener("click", ev => {
  const a = ev.target.closest("a[href^='/']");
  if (!a || a.hasAttribute("download") || ev.defaultPrevented || ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
  ev.preventDefault();
  go(a.getAttribute("href"));
});
#if fixed
window.addEventListener("popstate", () => { document.querySelectorAll("dialog").forEach(d => d.remove()); render(true); });
#end
(async () => {
  try { me = (await api("/me")).user; } catch { me = null; }
  render();
})();
