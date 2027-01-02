const main = document.getElementById("main"), side = document.getElementById("side"), note = document.getElementById("note");
let me = null, rules = null, waiting = 0, run = 0;
const byId = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const euro = c => (c < 0 ? "−" : "") + "€" + (Math.abs(c) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const coin = { EUR: "€", GBP: "£", USD: "$", DKK: "DKK " };
const sum = (amount, cur) => coin[cur] + (amount / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const when = s => { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }); };
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const count = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const KINDS = [["meal", "Meal"], ["travel", "Train, bus or taxi"], ["hotel", "Hotel"], ["mileage", "Own car"], ["other", "Something else"]];
const STATES = [["", "All"], ["draft", "Draft"], ["sent", "Sent"], ["second", "Second approval"], ["returned", "Sent back"], ["approved", "Approved"], ["rejected", "Not approved"], ["paid", "Paid"]];

async function call(path, method = "GET", data) {
  let answer;
  const raw = data instanceof Blob;
  try {
    answer = await fetch("/api" + path, { method, headers: data && !raw ? { "Content-Type": "application/json" } : {}, body: raw ? data : data && JSON.stringify(data) });
  } catch {
    throw new Error("The server cannot be reached. Check your connection.");
  }
  const out = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(out.error || "The server could not answer. Please try again."), { status: answer.status });
  return out;
}

/* Messages */
#if fixed
function hush() { note.replaceChildren(); }
#else
let clock = 0;
function hush() {}
#end
function tell(text, bad) {
  note.innerHTML = `<div class="${bad ? "bad" : "good"}"><p>${esc(text)}</p><button type="button" aria-label="Close the message">×</button></div>`;
  note.querySelector("button").onclick = () => note.replaceChildren();
#if fixed
#else
  clearTimeout(clock);
  clock = setTimeout(() => note.replaceChildren(), 1000);
#end
}
const safely = fn => async e => { try { await fn(e); } catch (x) { tell(x.message, true); } };

/* Pieces */
const input = (id, label, value = "", more = "", tip = "") => `<div class="f"><label for="${id}">${label}</label>${tip ? `<p class="tip" id="${id}-tip">${tip}</p>` : ""}<input id="${id}" name="${id}" value="${esc(value)}"${tip ? ` aria-describedby="${id}-tip"` : ""} ${more}><p class="err" id="${id}-err" hidden></p></div>`;
const pick = (id, label, options, value = "") => `<div class="f"><label for="${id}">${label}</label><select id="${id}" name="${id}">${options.map(([k, t]) => `<option value="${k}"${k === value ? " selected" : ""}>${esc(t)}</option>`).join("")}</select><p class="err" id="${id}-err" hidden></p></div>`;
const badge = c => `<span class="badge ${c.state}">${c.label}</span>`;
const span = c => !c.first ? "no expenses yet" : c.first === c.last ? when(c.first) : `${when(c.first)} to ${when(c.last)}`;
const strip = (c, who) => `<li><a href="/claims/${c.id}"><span class="no">${c.id}</span><b>${esc(c.title)}</b><span class="soft">${who ? esc(c.person) + ", " : ""}${span(c)}</span><span class="sum">${euro(c.total)}</span>${badge(c)}</a></li>`;

function form(el, send, done) {
  el.noValidate = true;
  el.onsubmit = safely(async e => {
    e.preventDefault();
    const button = e.submitter || el.querySelector("button");
    button.disabled = true;
    try {
      const out = await send(Object.fromEntries(new FormData(el)));
      for (const p of el.querySelectorAll(".err")) p.hidden = true;
      for (const x of el.querySelectorAll("[aria-invalid]")) x.removeAttribute("aria-invalid");
      const errs = Object.entries(out.errors || {});
      for (const [k, text] of errs) {
        const p = byId(k + "-err"), x = byId(k);
        p.textContent = text;
        p.hidden = false;
        x.setAttribute("aria-invalid", "true");
        x.setAttribute("aria-describedby", (byId(k + "-tip") ? k + "-tip " : "") + k + "-err");
      }
      if (errs.length) byId(errs[0][0]).focus();
      else if (out.error) tell(out.error, true);
      else await done(out);
    } finally { button.disabled = false; }
  });
}

function menu() {
  const links = !me ? [["/", "Start", "◆"], ["/policy", "Policy", "§"]] : [["/", "Start", "◆"], ["/claims", "Claims", "☰"], ...(me.role === "staff" ? [] : [["/approvals", "Approvals", "✓"]]), ...(me.role === "accounts" ? [["/payments", "Payments", "€"]] : []), ["/policy", "Policy", "§"], ["/profile", "Profile", "☻"]];
  const on = u => u === "/" ? location.pathname === "/" : location.pathname.startsWith(u);
  side.innerHTML = `<header><a class="logo" href="/">Copperquill</a><div class="who">${me ? `<span>${esc(me.name)}</span><button type="button" id="out">Sign out</button>` : '<a href="/signin">Sign in</a>'}</div></header><nav aria-label="Main">${links.map(([u, t, i]) => `<a href="${u}"${on(u) ? ' aria-current="page"' : ""}><i aria-hidden="true">${i}</i>${t}${u === "/approvals" && waiting ? ` <span class="dot">${waiting}</span>` : ""}</a>`).join("")}</nav>`;
  if (me) byId("out").onclick = safely(async () => { await call("/session", "DELETE"); me = null; waiting = 0; look.q = look.state = ""; move("/signin"); });
}

/* Pages: each one returns a title, the content and what to do afterwards. */
async function start() {
  if (!me) return ["Claim your costs", `<p class="lead">Train tickets, lunches and screws: write them down, add the receipts and get your money back.</p><p><a class="go" href="/signin">Sign in</a></p>`];
  const own = (await call("/claims?mine=yes")).claims, open = own.filter(c => ["draft", "returned"].includes(c.state));
  return [`Hello ${me.name.split(" ")[0]}`, `<div class="tiles"><a href="/claims"><b>${open.length}</b>${open.length === 1 ? "claim" : "claims"} for you to finish</a>${me.role === "staff" ? "" : `<a href="/approvals"><b>${waiting}</b>waiting for your decision</a>`}</div><h2>To finish</h2>${open.length ? `<ul class="strips">${open.map(c => strip(c)).join("")}</ul>` : "<p>There is nothing to finish.</p>"}<h2>New claim</h2>${fresh}`, startNew];
}
const fresh = `<form id="new" class="inline">${input("title", "What was it for?", "", 'required maxlength="80"', "For example: Visit to the quarry")}<button>Start a claim</button></form>`;
const startNew = () => form(byId("new"), v => call("/claims", "POST", v), out => { move("/claims/" + out.id); tell("The draft is ready. Now add the expenses."); });

function signin() {
  const next = new URLSearchParams(location.search).get("next") || "/";
  return ["Sign in", `<form id="in" class="box">${input("email", "Email address", "", 'type="email" autocomplete="username" required')}${input("password", "Password", "", 'type="password" autocomplete="current-password" required')}<button>Sign in</button></form><p class="soft">You get your account from the office.</p>`,
    () => form(byId("in"), v => call("/session", "POST", v), async out => { me = out.user; move(/^\/(?![/\\])/.test(next) ? next : "/"); })];
}

function policy() {
  const r = rules, rate = k => (r.rates[k] / 10000).toFixed(k === "DKK" ? 3 : 2);
  return ["Expense policy", `<h2>What you can claim</h2><ul><li>Costs for work that you have paid yourself, at most ${r.oldest} days ago.</li><li>Meals when you travel: at most ${euro(r.meals)} for one day, no matter how many receipts there are. If you have spent more on a day, we pay ${euro(r.meals)}. Put all meals of one day in the same claim.</li><li>Your own car: ${euro(r.km)} for a kilometre. Choose 'there and back' and we count the way twice.</li><li>A receipt is needed from ${euro(r.receipt)} on, except for your own car. You can add up to ${r.files} files to an expense, for example the bill and the proof of payment.</li></ul>
<h2>Other currencies</h2><p>We use one rate for the whole quarter, so the amount can differ from the one of your bank.</p><ul><li>1 pound (GBP) is €${rate("GBP")}</li><li>1 dollar (USD) is €${rate("USD")}</li><li>1 Danish krone (DKK) is €${rate("DKK")}</li></ul>
<h2>Who approves</h2><ul><li>Your manager approves the claim, or sends it back with a question.</li><li>A claim of more than ${euro(r.second)} needs a second approval by accounts.</li><li>Nobody approves their own claim. Accounts decides alone about claims of managers, and a manager decides alone about claims of accounts.</li><li>You can withdraw a claim until somebody has decided. After the approval it cannot be changed any more.</li></ul>
<h2>When the money comes</h2><ul><li>Accounts marks approved claims as paid. The bank sends the money on the next Friday after that day.</li><li>The number of your bank account is shown only to you and to accounts. Your manager does not see it.</li></ul>`];
}

const look = { q: "", state: "" };
async function claims() {
  const all = me.role !== "staff";
  return [all ? "Claims" : "My claims", `<form id="find" class="inline">${input("q", "Search", look.q, 'type="search" maxlength="60"')}${pick("state", "State", STATES, look.state)}<button>Show</button></form><p id="many" role="status"></p><ul class="strips" id="list"></ul><h2>New claim</h2>${fresh}`, async () => {
    const fill = async () => {
      const { claims } = await call("/claims?" + new URLSearchParams(look));
      byId("many").textContent = claims.length ? count(claims.length, "claim") : "There are no claims like this.";
      byId("list").innerHTML = claims.map(c => strip(c, all)).join("");
    };
    byId("find").onsubmit = safely(async e => { e.preventDefault(); look.q = byId("q").value.trim(); look.state = byId("state").value; await fill(); });
    startNew();
    await fill();
  }];
}

const WHAT = { sent: "sent the claim", withdrawn: "withdrew the claim", approved: "approved it", "approved first": "gave the first approval", returned: "sent it back", rejected: "did not approve it", paid: "marked it as paid" };

async function claim(id) {
  const { claim: c } = await call("/claims/" + id);
  const way = x => x.kind === "mileage" ? `${x.km} km${x.back ? " there and back" : ", one way"}` : x.cur === "EUR" ? "" : sum(x.amount, x.cur);
  const need = x => x.kind !== "mileage" && x.euro >= rules.receipt && !x.files.length;
  const line = x => `<li><div class="line"><div><b>${esc(x.text)}</b><p class="soft">${when(x.day)}, ${x.kindName}${way(x) ? ", " + way(x) : ""}</p></div><b class="sum">${euro(x.euro)}</b></div>
<ul class="files">${x.files.map((f, n) => `<li><a href="/api/claims/${c.id}/lines/${x.id}/files/${n}" download>${esc(f)}</a>${c.change ? ` <button type="button" class="mini" data-drop="${x.id}/files/${n}" aria-label="Remove ${esc(f)}">Remove</button>` : ""}</li>`).join("")}</ul>${need(x) ? '<p class="warn">A receipt is needed.</p>' : ""}
${c.change ? `<div class="acts"><a class="go calm" href="/claims/${c.id}/lines/${x.id}" aria-label="Change ${esc(x.text)}">Change</a><button type="button" class="calm" data-drop="${x.id}" aria-label="Delete ${esc(x.text)}">Delete</button>${x.kind === "mileage" ? "" : `<span class="up"><input type="file" id="file-${x.id}" data-file="${x.id}" accept=".pdf,.png,.jpg,.jpeg"><label for="file-${x.id}" class="go calm">Add a receipt<span class="sr"> for ${esc(x.text)}</span></label></span>`}</div>` : ""}</li>`;
  const send = c.own && ["draft", "returned"].includes(c.state);
  return [c.title, `<p class="head"><span class="no">${c.id}</span> ${badge(c)} <span>${esc(c.person)}, ${esc(c.team)}</span></p>${c.payday ? `<p class="info">The bank ${c.payday < iso(new Date()) ? "sent" : "sends"} the money on ${when(c.payday)}.</p>` : ""}${c.state === "second" ? `<p class="info">More than ${euro(rules.second)}: accounts has to approve it as well.</p>` : ""}
<h2>Expenses</h2>${c.lines.length ? `<ul class="lines">${c.lines.map(line).join("")}</ul>` : "<p>There are no expenses yet.</p>"}${c.cuts.map(x => `<p class="info">Meals on ${when(x.day)}: ${euro(x.spent)} spent, ${euro(x.counts)} counts.</p>`).join("")}<p class="total">Total <b>${euro(c.total)}</b></p>${c.bank ? `<p class="soft">To the bank account ${c.bank} of ${esc(c.person)}</p>` : ""}
${c.change ? `<div class="acts"><a class="go${send && c.lines.length ? " calm" : ""}" href="/claims/${c.id}/lines/new">Add an expense</a></div>` : ""}${send ? `<div class="acts"><button type="button" data-do="send">Send the claim</button>${c.state === "draft" ? '<button type="button" class="calm" id="drop">Delete the draft</button>' : ""}</div>` : ""}${c.own && c.state === "sent" ? '<div class="acts"><button type="button" class="calm" data-do="withdraw">Withdraw the claim</button></div>' : ""}
${c.decide ? `<section class="decide"><h2>Your decision</h2><div class="f"><label for="remark">Reason or question</label><p class="tip" id="remark-tip">Needed when you send it back or do not approve it.</p><textarea id="remark" name="remark" rows="3" maxlength="500" aria-describedby="remark-tip"></textarea><p class="err" id="remark-err" hidden></p></div><div class="acts"><button type="button" data-do="approve">Approve</button><button type="button" class="calm" data-do="return">Send back</button><button type="button" class="calm" data-do="reject">Do not approve</button></div></section>` : ""}
${c.events.length ? `<h2>What happened</h2><ol class="events">${c.events.map(x => `<li><span class="soft">${when(x.at)}, ${x.at.slice(11, 16)}</span> ${esc(x.who)} ${WHAT[x.what]}${x.note ? `<q>${esc(x.note)}</q>` : ""}</li>`).join("")}</ol>` : ""}`, () => {
    const said = { send: "The claim is sent.", withdraw: "The claim is a draft again.", approve: "The claim is approved.", return: "The claim is sent back.", reject: "The claim is not approved." };
    for (const b of main.querySelectorAll("[data-do]")) b.onclick = safely(async () => {
      const what = b.dataset.do, box = byId("remark"), out = await call(`/claims/${c.id}/do`, "POST", { what, note: box ? box.value : "" });
      if (out.errors) {
        byId("remark-err").textContent = out.errors.note;
        byId("remark-err").hidden = false;
        box.setAttribute("aria-invalid", "true");
        box.setAttribute("aria-describedby", "remark-tip remark-err");
        return box.focus();
      }
      if (out.error) return tell(out.error, true);
      await draw(true);
      tell(out.state === "second" && what === "approve" ? "Your approval is stored. Accounts has to approve it as well." : said[what]);
    });
    for (const b of main.querySelectorAll("[data-drop]")) b.onclick = safely(async () => {
      if (!confirm(b.dataset.drop.includes("files") ? "Remove this file?" : "Delete this expense?")) return;
      await call(`/claims/${c.id}/lines/${b.dataset.drop}`, "DELETE");
      await draw(true);
      tell("It is removed.");
    });
    for (const x of main.querySelectorAll("[data-file]")) x.onchange = safely(async () => {
      const file = x.files[0];
      if (!file) return;
      if (file.size > 2000000) { x.value = ""; return tell("The file is larger than 2 MB.", true); }
      const out = await call(`/claims/${c.id}/lines/${x.dataset.file}/files?name=${encodeURIComponent(file.name)}`, "POST", file);
      x.value = "";
      if (out.error) return tell(out.error, true);
      await draw(true);
      tell(`${file.name} is added.`);
    });
    if (byId("drop")) byId("drop").onclick = safely(async () => {
      if (!confirm("Delete this draft?")) return;
      await call("/claims/" + c.id, "DELETE");
      await move("/claims");
      tell("The draft is deleted.");
    });
  }];
}

async function expense(id, line) {
  const { claim: c } = await call("/claims/" + id);
  const old = c.lines.find(x => String(x.id) === line);
  if (!c.change) return ["Expenses cannot be changed", `<p>The claim "${esc(c.title)}" is not a draft any more.</p><p><a href="/claims/${c.id}">Back to ${esc(c.title)}</a></p>`];
  if (line !== "new" && !old) throw Object.assign(new Error("This expense does not exist."), { status: 404 });
  const x = old || { kind: "meal", text: "", day: iso(new Date()), amount: 0, cur: "EUR", km: 0, back: false };
  const from = new Date();
  from.setDate(from.getDate() - rules.oldest);
  return [old ? "Change the expense" : "Add an expense", `<p><a href="/claims/${c.id}">Back to ${esc(c.title)}</a></p><form id="line" class="box">${pick("kind", "What was it?", KINDS, x.kind)}${input("text", "Description", x.text, 'required maxlength="100"', "For example: Lunch at the fair")}${input("day", "Day", x.day, `type="date" required min="${iso(from)}" max="${iso(new Date())}"`)}
<div id="money"><div class="pair">${input("amount", "Amount", x.amount ? (x.amount / 100).toFixed(2) : "", 'inputmode="decimal" maxlength="9"')}${pick("cur", "Currency", Object.keys(rules.rates).map(k => [k, k]), x.cur)}</div></div><div id="car">${input("km", "Kilometres, one way", x.km || "", 'inputmode="numeric" maxlength="4"')}<p><label class="tick"><input type="checkbox" id="back"${x.back ? " checked" : ""}> There and back</label></p></div>
<p class="total" role="status">That is <b id="worth">–</b></p><div class="acts"><button>Save the expense</button><a class="go calm" href="/claims/${c.id}">Cancel</a></div></form>`, () => {
    const el = byId("line"), { kind, amount, cur, km } = el.elements, back = byId("back");
    const show = () => {
      const car = kind.value === "mileage";
      byId("car").hidden = !car;
      byId("money").hidden = car;
      const n = /^\d{1,6}([.,]\d{1,2})?$/.test(amount.value.trim()) ? Math.round(Number(amount.value.trim().replace(",", ".")) * 100) : 0, k = /^\d{1,4}$/.test(km.value.trim()) ? Number(km.value) : 0;
      const worth = car ? k * (back.checked ? 2 : 1) * rules.km : Math.floor((n * rules.rates[cur.value] + 5000) / 10000);
      byId("worth").textContent = worth ? euro(worth) : "–";
    };
    el.addEventListener("input", show);
    show();
    form(el, v => call(`/claims/${c.id}/lines${old ? "/" + line : ""}`, old ? "PUT" : "POST", { ...v, back: back.checked }), async () => { await move("/claims/" + c.id); tell("The expense is saved."); });
  }];
}

async function approvals() {
  const { claims } = await call("/approvals");
  return ["Approvals", `<p>These claims wait for your decision.</p>${claims.length ? `<ul class="strips">${claims.map(c => strip(c, true)).join("")}</ul>` : "<p>There is nothing to decide. Well done.</p>"}`];
}

async function payments() {
  const { claims, friday } = await call("/payments"), teams = [...new Set(claims.map(c => c.team))].sort();
  if (!claims.length) return ["Payments", "<p>There are no approved claims to pay.</p>"];
  return ["Payments", `<p>Approved claims. The bank sends what you mark today on ${when(friday)}.</p><div class="inline">${pick("team", "Team", [["", "All teams"], ...teams.map(t => [t, t])])}</div><p><label class="tick"><input type="checkbox" id="all"> Select all</label></p><div class="scroll" tabindex="0" role="region" aria-label="Approved claims"><table><thead><tr><th scope="col">Pay</th><th scope="col">Claim</th><th scope="col">Person</th><th scope="col">Team</th><th scope="col">Bank account</th><th scope="col">Amount</th></tr></thead><tbody>${claims.map(c => `<tr data-team="${c.team}"><td><input type="checkbox" value="${c.id}" aria-label="Pay ${c.id}"></td><td><a href="/claims/${c.id}">${c.id}</a> ${esc(c.title)}</td><td>${esc(c.person)}</td><td>${c.team}</td><td>${c.bank}</td><td class="sum">${euro(c.total)}</td></tr>`).join("")}</tbody></table></div><div class="acts"><button type="button" id="pay" disabled>Mark as paid</button></div>`, () => {
    const rows = [...main.querySelectorAll("tr[data-team]")], box = r => r.querySelector("input"), all = byId("all");
    const chosen = () => rows.filter(r => box(r).checked).map(r => claims.find(c => c.id === box(r).value));
    const show = () => {
      const some = chosen();
      byId("pay").disabled = !some.length;
      byId("pay").textContent = some.length ? `Mark ${count(some.length, "claim")} as paid, ${euro(some.reduce((s, c) => s + c.total, 0))}` : "Mark as paid";
#if fixed
      const seen = rows.filter(r => !r.hidden);
      all.checked = seen.length > 0 && seen.every(r => box(r).checked);
#end
    };
    byId("team").onchange = () => {
      for (const r of rows) {
        r.hidden = byId("team").value !== "" && r.dataset.team !== byId("team").value;
#if fixed
        if (r.hidden) box(r).checked = false;
#end
      }
      show();
    };
    all.onchange = () => {
#if fixed
      for (const r of rows) if (!r.hidden) box(r).checked = all.checked;
#else
      for (const r of rows) box(r).checked = all.checked;
#end
      show();
    };
    for (const r of rows) box(r).onchange = show;
    byId("pay").onclick = safely(async () => {
      byId("pay").disabled = true;
      const out = await call("/payments", "POST", { ids: chosen().map(c => c.id) });
      if (out.error) return tell(out.error, true);
      await draw(true);
      tell(`${count(out.paid, "claim")} marked as paid, ${euro(out.sum)}.`);
    });
  }];
}

async function profile() {
  const p = await call("/profile");
  return ["Profile", `<dl><dt>Name</dt><dd>${esc(p.name)}</dd><dt>Team</dt><dd>${esc(p.team)}</dd></dl><form id="me" class="box">${input("bank", "Bank account", p.bank, 'inputmode="numeric" maxlength="14" autocomplete="off" required', "10 digits. Only you and accounts can see it.")}<button>Save</button></form>`,
    () => form(byId("me"), v => call("/profile", "PUT", v), async () => { await draw(true); tell("Your bank account is saved."); })];
}

const ROUTES = [[/^\/$/, start], [/^\/signin$/, signin], [/^\/policy$/, policy], [/^\/claims\/?$/, claims, 1], [/^\/claims\/(C-\d+)$/, claim, 1], [/^\/claims\/(C-\d+)\/lines\/(new|\d+)$/, expense, 1], [/^\/approvals$/, approvals, 1], [/^\/payments$/, payments, 1], [/^\/profile$/, profile, 1]];

async function draw(still) {
  const turn = ++run;
  let title, html, after;
  try {
    const now = await call("/me");
    ({ user: me, waiting, rules } = now);
    const [pattern, page, closed] = ROUTES.find(r => r[0].test(location.pathname)) || [];
    if (!page) [title, html] = ["Page not found", '<p>There is nothing at this address.</p><p><a href="/">To the start page</a></p>'];
    else if (closed && !me) { history.replaceState({}, "", "/signin?next=" + encodeURIComponent(location.pathname)); return draw(still); }
    else if (page === signin && me) { history.replaceState({}, "", "/"); return draw(still); }
    else [title, html, after] = await page(...location.pathname.match(pattern).slice(1));
  } catch (x) {
    [title, html] = x.status === 404 ? ["Page not found", `<p>${esc(x.message)}</p><p><a href="/">To the start page</a></p>`] : x.status === 403 ? ["No access", `<p>${esc(x.message)}</p>`] : ["Something went wrong", `<p>${esc(x.message)}</p>`];
    after = null;
  }
  if (turn !== run) return;
  menu();
  document.title = `${title} | Copperquill Expenses`;
  main.innerHTML = `<h1>${esc(title)}</h1>${html}`;
  if (!still) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
  if (after) await safely(after)();
}
function move(path) { hush(); history.pushState({}, "", path); return draw(); }

document.addEventListener("click", e => {
  const a = e.target.closest("a");
  if (!a || a.origin !== location.origin || a.hasAttribute("download") || a.classList.contains("skip") || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  e.preventDefault();
  move(a.pathname + a.search);
});
addEventListener("popstate", () => { hush(); draw(); });
draw(true);
