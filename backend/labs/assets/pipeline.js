const $ = s => document.querySelector(s), main = $("#main"), note = $("#note");
let me = null, turn = 0, clear = 0;
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = n => "$" + n.toLocaleString("en-US");
const exact = cents => "$" + (cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2 });
const day = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" }); };
const many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const STAGES = ["Lead", "Qualified", "Proposal", "Negotiation", "Won", "Lost"];

async function api(path, method = "GET", data) {
  let r;
  try { r = await fetch("/api" + path, { method, headers: data && typeof data !== "string" ? { "Content-Type": "application/json" } : {}, body: typeof data === "string" ? data : data && JSON.stringify(data) }); }
  catch { throw Object.assign(new Error("The server cannot be reached. Check your connection."), { status: 0 }); }
  const out = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(out.error || "The server could not answer. Please try again."), { status: r.status });
  return out;
}
function tell(text, bad) { clearTimeout(clear); note.innerHTML = `<p${bad ? ' class="bad"' : ""}>${esc(text)}</p>`; clear = setTimeout(() => { note.innerHTML = ""; }, 9000); }
async function again() { await draw(); main.focus({ preventScroll: true }); }
function go(path) { history.pushState({}, "", path); draw(true); }

const input = (id, label, value = "", more = "", tip = "") => `<div class="f"><label for="${id}">${label}</label>${tip ? `<p class="soft" id="${id}-tip">${tip}</p>` : ""}<input id="${id}" name="${id}" value="${esc(value)}"${tip ? ` aria-describedby="${id}-tip"` : ""} ${more}><p class="err" id="${id}-err" hidden></p></div>`;
const area = (id, label, value = "", more = "") => `<div class="f"><label for="${id}">${label}</label><textarea id="${id}" name="${id}" rows="4" dir="auto" ${more}>${esc(value)}</textarea><p class="err" id="${id}-err" hidden></p></div>`;
const select = (id, label, options, value = "") => `<div class="f"><label for="${id}">${label}</label><select id="${id}" name="${id}">${options.map(([k, t]) => `<option value="${esc(k)}"${String(k) === String(value) ? " selected" : ""}>${esc(t)}</option>`).join("")}</select><p class="err" id="${id}-err" hidden></p></div>`;
const table = (name, heads, rows) => `<div class="scroll" tabindex="0" role="region" aria-label="${name}"><table><thead><tr>${heads.map(h => h.startsWith("<th") ? h : `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;

/* Send a form, show the messages beside the fields, and go on when there are none. */
function onSend(form, send, then) {
  form.noValidate = true;
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const button = form.querySelector("button:not([type=button])");
    button.disabled = true;
    try {
      const out = await send(Object.fromEntries(new FormData(form)));
      form.querySelectorAll(".err").forEach(p => { p.hidden = true; });
      form.querySelectorAll("[aria-invalid]").forEach(x => { x.removeAttribute("aria-invalid"); $(`#${x.id}-tip`) ? x.setAttribute("aria-describedby", x.id + "-tip") : x.removeAttribute("aria-describedby"); });
      const errs = Object.entries(out.errors || {});
      for (const [k, text] of errs) {
        const p = $(`#${k}-err`), x = $("#" + k);
        p.textContent = text; p.hidden = false;
        x.setAttribute("aria-invalid", "true"); x.setAttribute("aria-describedby", `${$(`#${k}-tip`) ? k + "-tip " : ""}${k}-err`);
      }
      if (errs.length) $("#" + errs[0][0]).focus();
      else if (out.error) tell(out.error, true);
      else await then(out);
    } catch (x) { tell(x.message, true); }
    button.disabled = false;
  });
}

function ask(title, text, yes) {
  return new Promise(done => {
    const box = document.createElement("dialog");
    box.setAttribute("aria-labelledby", "ask");
    box.innerHTML = `<h2 id="ask">${esc(title)}</h2><p>${esc(text)}</p><p class="acts"><button type="button" id="yes">${esc(yes)}</button><button type="button" class="calm" id="no" autofocus>Keep</button></p>`;
    document.body.append(box);
    let answer = false;
    box.querySelector("#yes").onclick = () => { answer = true; box.close(); };
    box.querySelector("#no").onclick = () => box.close();
    box.onclose = () => { box.remove(); done(answer); };
    box.showModal();
  });
}

function frame() {
  const links = me ? [["/", "Today"], ["/deals", "Deals"], ["/contacts", "Contacts"], ["/tasks", "Tasks"], ["/report", "Report"], ["/guide", "How we sell"]] : [["/guide", "How we sell"]];
  const on = u => u === "/" ? location.pathname === "/" : location.pathname.startsWith(u);
  $("#head").innerHTML = `<header><a class="logo" href="/">mossbridge <i>deals</i></a><nav aria-label="Main">${links.map(([u, t]) => `<a href="${u}"${on(u) ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav><div class="user">${me ? `<span>${esc(me.name)}</span><button type="button" class="calm" id="out">Sign out</button>` : '<a href="/signin">Sign in</a>'}</div></header>`;
  if (me) $("#out").onclick = async () => { await api("/session", "DELETE").catch(() => {}); me = null; seek.q = ""; seek.page = 1; view.owner = ""; go("/signin"); };
}

const quiet = d => d.quiet ? `<span class="tag">quiet for ${d.quiet} days</span>` : "";

async function home() {
  if (!me) return ["Mossbridge Deals", '<p class="lead">The contacts, deals and tasks of our sales team in one place.</p><p><a class="go" href="/signin">Sign in</a></p>'];
  const h = await api("/home");
  return [`Hello ${me.name.split(" ")[0]}`, `<div class="stats"><section><h2>${h.team ? "Open deals of the team" : "Your open deals"}</h2><p class="big">${h.open}</p><p class="soft">worth ${money(h.sum)}</p></section><section><h2>Forecast</h2><p class="big">${money(h.forecast)}</p><p class="soft">Every deal counts with the chance of its stage.</p></section></div>
<h2>Your next tasks</h2>${h.tasks.length ? `<ul class="plain">${h.tasks.map(t => `<li>${esc(t.text)} <span class="soft">${day(t.due)}</span>${t.overdue ? ' <span class="tag late">Overdue</span>' : ""}</li>`).join("")}</ul><p><a href="/tasks">All tasks</a></p>` : '<p>Nothing to do. <a href="/tasks">Add a task</a></p>'}
<h2>Quiet deals</h2>${h.quiet.length ? `<ul class="plain">${h.quiet.map(d => `<li><a href="/deals/${d.id}">${esc(d.title)}</a> ${quiet(d)}</li>`).join("")}</ul>` : "<p>There are none. Well done.</p>"}`];
}

const view = { owner: "", all: {}, sort: "title", down: false };
const ownerPick = people => select("owner", "Owner", [["", "Everybody"], ...people.map(p => [p.id, p.name])], view.owner);
const tabs = here => `<nav class="tabs" aria-label="Deals"><a href="/deals"${here === "board" ? ' aria-current="page"' : ""}>Board</a><a href="/deals/list"${here === "list" ? ' aria-current="page"' : ""}>List</a>${me.role === "assistant" ? "" : '<a class="go" href="/deals/new">New deal</a>'}</nav>`;

async function board() {
  const [{ deals }, { people }] = await Promise.all([api("/deals"), api("/people")]);
  return ["Deals", `${tabs("board")}<div class="tools">${ownerPick(people)}</div><div class="board" id="board"></div>`, () => {
    const paint = () => {
      const mine = deals.filter(d => !view.owner || d.owner === view.owner);
      $("#board").innerHTML = STAGES.slice(0, 5).map(s => {
        const rows = mine.filter(d => d.stage === s && (s !== "Won" || d.recent)).sort((a, b) => b.value - a.value), shown = view.all[s] ? rows : rows.slice(0, 5);
#if fixed
        const sum = rows.reduce((n, d) => n + d.value, 0);
#else
        const sum = shown.reduce((n, d) => n + d.value, 0);
#end
        return `<section class="col"><h2>${s} <span class="soft">${rows.length}</span></h2><p class="sum">Total ${money(sum)}</p>${s === "Won" ? '<p class="soft">In the last 90 days</p>' : ""}<ul>${shown.map(d => `<li class="deal"><a href="/deals/${d.id}">${esc(d.title)}</a><span>${esc(d.company)}</span><b>${money(d.value)}</b><span class="soft">${esc(d.ownerName)}</span>${quiet(d)}</li>`).join("")}</ul>${rows.length > 5 ? `<button type="button" class="calm" data-all="${s}" aria-expanded="${Boolean(view.all[s])}">${view.all[s] ? "Show 5" : `Show all ${rows.length}`}</button>` : ""}</section>`;
      }).join("");
      $("#board").querySelectorAll("[data-all]").forEach(b => { b.onclick = () => { const s = b.dataset.all; view.all[s] = !view.all[s]; paint(); $(`[data-all="${s}"]`).focus(); }; });
    };
    $("#owner").onchange = e => { view.owner = e.target.value; paint(); };
    paint();
  }];
}

async function list() {
  const [{ deals }, { people }] = await Promise.all([api("/deals"), api("/people")]);
  const heads = { title: "Deal", company: "Company", ownerName: "Owner", stage: "Stage", value: "Value", close: "Closes" };
  return ["List of deals", `${tabs("list")}<div class="tools">${ownerPick(people)}${select("stage", "Stage", [["", "All stages"], ...STAGES.map(s => [s, s])])}</div><div id="rows"></div>`, () => {
    const paint = focus => {
      const k = view.sort, at = d => k === "stage" ? STAGES.indexOf(d.stage) : typeof d[k] === "string" ? d[k].toLowerCase() : d[k];
      const rows = deals.filter(d => (!view.owner || d.owner === view.owner) && (!$("#stage").value || d.stage === $("#stage").value)).sort((a, b) => at(a) < at(b) ? -1 : at(a) > at(b) ? 1 : a.id - b.id);
#if fixed
      if (view.down) rows.reverse();
#end
      const sum = rows.reduce((n, d) => n + d.value, 0);
      $("#rows").innerHTML = `<p role="status">${many(rows.length, "deal")}, ${money(sum)} in total</p>` + (rows.length ? table("Deals", Object.entries(heads).map(([h, t]) => `<th scope="col" aria-sort="${h !== k ? "none" : view.down ? "descending" : "ascending"}"${h === "value" ? ' class="n"' : ""}><button type="button" class="sort" data-sort="${h}">${t}<span aria-hidden="true">${h !== k ? "" : view.down ? " ▼" : " ▲"}</span></button></th>`),
        rows.map(d => `<tr><td><a href="/deals/${d.id}">${esc(d.title)}</a></td><td>${esc(d.company)}</td><td>${esc(d.ownerName)}</td><td>${d.stage}</td><td class="n">${money(d.value)}</td><td>${day(d.close)}</td></tr>`)) : "<p>No deal fits.</p>");
      $("#rows").querySelectorAll("[data-sort]").forEach(b => { b.onclick = () => { const s = b.dataset.sort; view.down = s === view.sort && !view.down; view.sort = s; paint(s); }; });
      if (focus) $(`[data-sort="${focus}"]`).focus();
    };
    $("#owner").onchange = e => { view.owner = e.target.value; paint(); };
    $("#stage").onchange = () => paint();
    paint();
  }];
}

const pickContact = (contacts, value) => select("contact", "Contact", [["", "Choose"], ...contacts.map(c => [c.id, `${c.name}, ${c.company}`])], value);

async function newDeal() {
  if (me.role === "assistant") return denied();
  const { contacts } = await api("/people");
  return ["New deal", `<p><a href="/deals">Deals</a></p><form id="form" class="box">${input("title", "Title", "", 'maxlength="80"')}${pickContact(contacts, new URLSearchParams(location.search).get("contact"))}${input("value", "Value in dollars", "", 'inputmode="numeric" maxlength="7"')}${input("close", "Closes on", "", 'type="date"', "The day on which you expect a decision.")}<button>Add the deal</button></form>`, () => onSend($("#form"), v => api("/deals", "POST", v), out => { go("/deals/" + out.id); tell("The deal is added. It starts as a lead."); })];
}

async function deal(id) {
  const [x, { people }] = await Promise.all([api("/deals/" + id), api("/people")]), d = x.deal, open = STAGES.indexOf(d.stage) < 4;
  const why = x.change ? "" : me.role === "assistant" ? "Your account can read deals, but not change them." : open ? `This deal belongs to ${d.ownerName}. You can change only your own deals.` : "This deal is closed. Only the sales lead can change it.";
  const facts = `<dl><dt>Contact</dt><dd>${d.company ? `<a href="/contacts/${d.contact}" dir="auto">${esc(d.person)}</a>, ${esc(d.company)}` : esc(d.person)}</dd><dt>Owner</dt><dd>${esc(d.ownerName)}</dd><dt>Stage</dt><dd>${d.stage}${d.closed ? `, since ${day(d.closed)}` : ""}</dd><dt>Value</dt><dd>${money(d.value)}</dd>${open ? `<dt>Chance</dt><dd>${d.chance}%</dd><dt>In the forecast</dt><dd>${money(d.weight)}</dd><dt>Closes on</dt><dd>${day(d.close)}</dd>` : ""}${d.reason ? `<dt>Reason</dt><dd>${esc(d.reason)}</dd>` : ""}</dl>`;
  const form = x.change ? `<h2>Change the deal</h2><form id="form" class="box">${select("stage", "Stage", STAGES.map(s => [s, s]), d.stage)}<div id="lost">${input("reason", "Why was it lost?", d.reason, 'maxlength="200"')}</div>${input("value", "Value in dollars", d.value, 'inputmode="numeric" maxlength="7"')}${input("close", "Closes on", d.close, 'type="date"')}${x.assign ? select("owner", "Owner", people.map(p => [p.id, p.name]), d.owner) : ""}<button>Save</button></form>` : `<p class="info">${esc(why)}</p>`;
  const notes = `<h2>Notes</h2>${x.notes.length ? `<ul class="plain">${x.notes.map(n => `<li><p class="text" dir="auto">${esc(n.text)}</p><span class="soft">${esc(n.by)}, ${day(n.on)}</span></li>`).join("")}</ul>` : "<p>There are no notes.</p>"}${x.change ? `<form id="notes" class="box">${area("text", "New note", "", 'maxlength="1000"')}<button class="calm">Add the note</button></form>` : ""}`;
  return [d.title, `<p><a href="/deals">Deals</a></p>${quiet(d)}<div class="split"><div>${facts}${notes}</div><div>${form}</div></div>`, () => {
    if (!x.change) return;
    const lost = () => { $("#lost").hidden = $("#stage").value !== "Lost"; };
    $("#stage").onchange = lost;
    lost();
    onSend($("#form"), v => api("/deals/" + id, "PUT", v), async () => { await again(); tell("The deal is saved."); });
    onSend($("#notes"), v => api(`/deals/${id}/notes`, "POST", v), async () => { await again(); tell("The note is added."); });
  }];
}

const seek = { q: "", page: 1 };
async function contacts() {
  const first = await api(`/contacts?q=${encodeURIComponent(seek.q)}&page=${seek.page}`);
  const tools = me.role === "assistant" ? "" : '<a class="go" href="/contacts/new">New contact</a> <a href="/import">Import</a> ';
  return ["Contacts", `<p class="acts">${tools}<a href="/api/contacts.csv" download>Export as CSV</a></p><div class="tools">${input("q", "Search by name, company or email address", seek.q, 'type="search" autocomplete="off"')}</div><div id="rows"></div>`, () => {
    let asked = 0;
    const paint = x => {
      seek.page = x.page;
      $("#rows").innerHTML = `<p role="status">${many(x.total, "contact")}</p>` + (x.total ? table("Contacts", ["Name", "Company", "Email address", "Telephone", ...(x.change ? ["Change"] : [])], x.contacts.map(c => `<tr><td><a href="/contacts/${c.id}" dir="auto">${esc(c.name)}</a></td><td>${esc(c.company)}</td><td>${esc(c.email)}</td><td>${esc(c.phone)}</td>${x.change ? `<td><div class="row-acts"><a href="/contacts/${c.id}/edit">Edit<span class="sr"> ${esc(c.name)}, ${esc(c.company)}</span></a>${me.role === "assistant" ? "" : `<button type="button" class="calm" data-drop="${c.id}">Delete<span class="sr"> ${esc(c.name)}, ${esc(c.company)}</span></button>`}</div></td>` : ""}</tr>`)) : "<p>Nobody fits. Try a shorter word.</p>")
        + (x.pages > 1 ? `<nav class="pager" aria-label="Pages"><button type="button" class="calm" id="back"${x.page === 1 ? " disabled" : ""}>Previous</button><span>Page ${x.page} of ${x.pages}</span><button type="button" class="calm" id="next"${x.page === x.pages ? " disabled" : ""}>Next</button></nav>` : "");
      if (x.pages > 1) { $("#back").onclick = () => { seek.page -= 1; load("back"); }; $("#next").onclick = () => { seek.page += 1; load("next"); }; }
      $("#rows").querySelectorAll("[data-drop]").forEach(b => { b.onclick = async () => {
        const c = x.contacts.find(c => String(c.id) === b.dataset.drop);
        if (!await ask(`Delete ${c.name}?`, `${c.name} of ${c.company} will be deleted from the contacts of the whole team.`, "Delete")) return b.focus();
        try { const out = await api("/contacts/" + c.id, "DELETE"); out.error ? tell(out.error, true) : tell(`${out.name} is deleted.`); await load(); $("#q").focus(); } catch (e) { tell(e.message, true); }
      }; });
    };
    const load = async focus => {
      const mine = ++asked;
      try {
        const x = await api(`/contacts?q=${encodeURIComponent(seek.q)}&page=${seek.page}`);
#if fixed
        if (mine !== asked || !$("#rows")) return;
#else
        if (!mine || !$("#rows")) return;
#end
        paint(x);
        if (focus) ($(`#${focus}:enabled`) || $("#back:enabled") || $("#next")).focus();
      } catch (e) { tell(e.message, true); }
    };
    $("#q").addEventListener("input", e => { seek.q = e.target.value.trim(); seek.page = 1; load(); });
    paint(first);
  }];
}

async function contact(id) {
  const x = await api("/contacts/" + id), c = x.contact;
  return [c.name, `<p><a href="/contacts">Contacts</a></p><dl><dt>Company</dt><dd>${esc(c.company)}</dd><dt>Email address</dt><dd>${esc(c.email) || "–"}</dd><dt>Telephone</dt><dd>${esc(c.phone) || "–"}</dd><dt>Note</dt><dd dir="auto">${esc(c.note) || "–"}</dd></dl>${x.change ? `<p><a class="go" href="/contacts/${id}/edit">Edit</a></p>` : ""}<h2>Deals</h2>${x.deals.length ? `<ul class="plain">${x.deals.map(d => `<li><a href="/deals/${d.id}">${esc(d.title)}</a> <span class="soft">${d.stage}, ${money(d.value)}</span></li>`).join("")}</ul>` : "<p>There are no deals.</p>"}${me.role === "assistant" ? "" : `<p><a href="/deals/new?contact=${id}">New deal with ${esc(c.name)}</a></p>`}`];
}

async function editContact(id) {
  const old = id ? await api("/contacts/" + id) : { contact: {}, change: me.role !== "assistant" }, c = old.contact;
  if (!old.change) return denied();
  return [id ? `Edit ${c.name}` : "New contact", `<p><a href="/contacts${id ? "/" + id : ""}">${id ? "Back to the contact" : "Contacts"}</a></p><form id="form" class="box">${input("name", "Name", c.name, 'maxlength="80" dir="auto"')}${input("company", "Company", c.company, 'maxlength="80"')}${input("email", "Email address (optional)", c.email, 'type="email"')}${input("phone", "Telephone (optional)", c.phone, 'type="tel"')}${area("note", "Note (optional)", c.note, 'maxlength="500"')}<button>Save</button></form>`, () => onSend($("#form"), v => api("/contacts" + (id ? "/" + id : ""), id ? "PUT" : "POST", v), out => { go("/contacts/" + (id || out.id)); tell("The contact is saved."); })];
}

function importer() {
  if (me.role === "assistant") return denied();
  return ["Import contacts", `<p><a href="/contacts">Contacts</a></p><p>Choose a CSV file or paste its text. The first line is: <code>name,company,email,phone</code>. Every other line is one contact. <a href="/api/sample.csv" download>Download a sample file</a></p><form id="form" class="box">${input("file", "CSV file", "", 'type="file" accept=".csv,text/csv"')}${area("text", "Text of the file")}<button>Import</button></form><div id="out"></div>`, () => {
    $("#file").onchange = async e => { if (e.target.files[0]) $("#text").value = await e.target.files[0].text(); };
    onSend($("#form"), () => api("/import", "POST", $("#text").value.trimStart() || " "), out => {
      $("#out").innerHTML = `<h2>Result</h2><p>${many(out.added, "contact")} ${out.added === 1 ? "was" : "were"} imported.</p>${out.skipped.length ? `<p>These lines were left out:</p><ul>${out.skipped.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}<p><a href="/contacts">See the contacts</a></p>`;
      tell(`${many(out.added, "contact")} imported.`);
    });
  }];
}

async function tasks() {
  const { tasks: rows } = await api("/tasks");
  return ["Tasks", `<ul class="plain" id="list">${rows.map(t => `<li><label class="tick"><input type="checkbox" data-id="${t.id}"${t.done ? " checked" : ""}> <span${t.done ? ' class="done"' : ""}>${esc(t.text)}</span></label> <span class="soft">${day(t.due)}</span>${t.overdue ? ' <span class="tag late">Overdue</span>' : ""}</li>`).join("")}</ul>${rows.length ? "" : "<p>There are no tasks.</p>"}<h2>New task</h2><form id="form" class="box">${input("text", "What is to be done?", "", 'maxlength="120"')}${input("due", "Until", "", 'type="date"')}<button>Add the task</button></form>`, () => {
    $("#list").querySelectorAll("[data-id]").forEach(b => { b.onchange = async () => { try { await api("/tasks/" + b.dataset.id, "PUT", { done: b.checked ? "yes" : "no" }); await draw(); tell(b.checked ? "Done." : "The task is open again."); $(`[data-id="${b.dataset.id}"]`).focus(); } catch (e) { b.checked = !b.checked; tell(e.message, true); } }; });
    onSend($("#form"), v => api("/tasks", "POST", v), async () => { await again(); tell("The task is added."); });
  }];
}

async function report() {
  const r = await api("/report");
#if fixed
  const rate = p => p.won + p.lost ? `${Math.round(100 * p.won / (p.won + p.lost))}%` : "– (nothing closed yet)";
#else
  const rate = p => `${Math.round(100 * p.won / (p.won + p.lost))}%`;
#end
  return ["Report", `<p>Deals that were closed since ${day(r.from)}, the last 90 days. As of ${r.at} today.</p>${table("Report", ["Person", "Won", "Lost", "Win rate", '<th scope="col" class="n">Value won</th>', '<th scope="col" class="n">Quota</th>', '<th scope="col" class="n">Commission</th>'], r.people.map(p => `<tr><td>${esc(p.name)}</td><td>${p.won}</td><td>${p.lost}</td><td>${rate(p)}</td><td class="n">${money(p.sum)}</td><td class="n">${money(p.quota)}</td><td class="n">${exact(p.commission)}</td></tr>`))}<p class="soft">Open deals are not part of the win rate. How we work out the commission: see <a href="/guide">How we sell</a>.</p>`];
}

function guide() {
  return ["How we sell", `<h2>Stages and forecast</h2><p>Every stage has a chance. When a deal moves to another stage, it gets the chance of the new stage at once.</p>${table("Stages", ["Stage", "Chance"], [["Lead", 10], ["Qualified", 30], ["Proposal", 50], ["Negotiation", 80]].map(([s, n]) => `<tr><td>${s}</td><td>${n}%</td></tr>`))}<p>The forecast is the sum of value × chance of all open deals. Won and lost deals are not part of it. A lost deal needs a reason.</p><p>An open deal that nobody has touched for 14 days is called quiet.</p>
<h2>Who can do what</h2><ul><li>Everybody can read all contacts and deals.</li><li>Representatives change only their own deals, and only while they are open.</li><li>The sales lead changes all deals and decides who owns them.</li><li>Assistants read everything and change nothing but their own tasks.</li><li>Contacts belong to the whole team: the lead and the representatives keep them up to date. A contact with open deals cannot be deleted.</li></ul>
<h2>Quota and commission</h2><ul><li>We look at the last 90 days.</li><li>The commission is 5% of the value won up to the quota, and 8% only of the part above the quota. An example: with a quota of $10,000 and $12,000 won it is $500 + $160 = $660.</li><li>Win rate = won deals ÷ all closed deals. Open deals are not counted.</li></ul>
<h2>Tasks</h2><p>A task that is due today has time until the end of the day. It is overdue from the next day on.</p>`];
}

function signin() {
  return ["Sign in", `<form id="form" class="box">${input("email", "Email address", "", 'type="email" autocomplete="username"')}${input("password", "Password", "", 'type="password" autocomplete="current-password"')}<button>Sign in</button></form>`, () => onSend($("#form"), v => api("/session", "POST", v), out => {
    me = out.user;
    const next = new URLSearchParams(location.search).get("next") || "/";
    go(/^\/(?![/\\])/.test(next) ? next : "/");
  })];
}

const denied = () => ["No access", "<p>Your account can read this, but not change it.</p><p><a href=\"/\">Back to the start</a></p>"];
const ROUTES = [[/^\/$/, home, true], [/^\/guide$/, guide, true], [/^\/signin$/, signin, true], [/^\/deals$/, board], [/^\/deals\/list$/, list], [/^\/deals\/new$/, newDeal], [/^\/deals\/(\d+)$/, deal], [/^\/contacts$/, contacts], [/^\/contacts\/new$/, () => editContact()], [/^\/contacts\/(\d+)$/, contact], [/^\/contacts\/(\d+)\/edit$/, editContact], [/^\/import$/, importer], [/^\/tasks$/, tasks], [/^\/report$/, report]];

async function draw(moved) {
  const mine = ++turn, here = location.pathname, [pattern, make, free] = ROUTES.find(([p]) => p.test(here)) || [/$/, () => ["Page not found", '<p>There is nothing at this address.</p><p><a href="/">Back to the start</a></p>'], true];
  if (!me && !free) { history.replaceState({}, "", "/signin?next=" + encodeURIComponent(here + location.search)); return draw(moved); }
  if (me && here === "/signin") { history.replaceState({}, "", "/"); return draw(moved); }
  let page;
  try { page = await make(here.match(pattern)[1]); }
  catch (e) {
    if (e.status === 401 && me) { me = null; return draw(moved); }
    page = [e.status === 404 ? "Page not found" : "This did not work", `<p>${esc(e.message)}</p><p><a href="/">Back to the start</a></p>`];
  }
  if (mine !== turn) return;
  const [title, body, then] = page;
  document.title = `${title} | Mossbridge Deals`;
  frame();
  main.innerHTML = `<h1 dir="auto">${esc(title)}</h1>${body}`;
  then?.();
  if (moved) { main.focus({ preventScroll: true }); scrollTo(0, 0); }
}

document.addEventListener("click", e => {
  const a = e.target.closest("a[href^='/']");
  if (!a || a.hasAttribute("download") || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  e.preventDefault();
  go(a.getAttribute("href"));
});
addEventListener("popstate", () => draw(true));
api("/me").then(x => { me = x.user; }).catch(() => {}).then(() => draw());
