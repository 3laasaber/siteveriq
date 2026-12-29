const $ = s => document.querySelector(s);
const main = $("#main"), said = $("#said");
let me = null, turn = 0, clear = 0;
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const euro = n => "€" + (n / 100).toFixed(2);
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const parts = s => s.split(/[-T:]/).map(Number);
const day = s => { const [y, m, d] = parts(s); return `${DAYS[new Date(y, m - 1, d).getDay()]} ${d} ${MONTHS[m - 1]}`; };
const many = (n, word, plural = word + "s") => `${n} ${n === 1 ? word : plural}`;
const twelve = () => localStorage.getItem("clock") === "12";
function clock(s, more = 0) {
  const [, , , h0, m0] = parts(s), t = (h0 * 60 + m0 + more) % 1440, h = Math.floor(t / 60), m = String(t % 60).padStart(2, "0");
  if (!twelve()) return `${String(h).padStart(2, "0")}:${m}`;
#if fixed
  return `${h % 12 || 12}:${m} ${h >= 12 ? "PM" : "AM"}`;
#else
  return `${h % 12 || 12}:${m} ${h > 12 ? "PM" : "AM"}`;
#end
}

async function api(path, method = "GET", data) {
  let r;
  try { r = await fetch("/api" + path, { method, headers: data ? { "Content-Type": "application/json" } : {}, body: data && JSON.stringify(data) }); }
  catch { throw Object.assign(new Error("The gym cannot be reached. Check your connection."), { status: 0 }); }
  const out = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(out.error || "The gym could not answer. Please try again."), { status: r.status });
  return out;
}
function tell(text) { clearTimeout(clear); said.innerHTML = `<p>${esc(text)}</p>`; clear = setTimeout(() => { said.innerHTML = ""; }, 8000); }
function go(path) { history.pushState({}, "", path); draw(true); }
const field = (id, label, more = "", tip = "") => `<div class="f"><label for="${id}">${label}</label>${tip ? `<p class="soft" id="${id}-tip">${tip}</p>` : ""}<input id="${id}" name="${id}"${tip ? ` aria-describedby="${id}-tip"` : ""} ${more}><p class="bad" id="${id}-bad"></p></div>`;
const table = (name, heads, rows) => `<div class="scroll" tabindex="0" role="region" aria-label="${name}"><table><thead><tr>${heads.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;

function ask(title, text, yes) {
  return new Promise(done => {
    const box = document.createElement("dialog");
    box.setAttribute("aria-labelledby", "ask");
    box.innerHTML = `<h2 id="ask">${esc(title)}</h2><p>${esc(text)}</p><p><button type="button" id="yes">${esc(yes)}</button> <button type="button" class="dim" id="no">Keep it</button></p>`;
    document.body.append(box);
    let answer = false;
    box.querySelector("#yes").onclick = () => { answer = true; box.close(); };
    box.querySelector("#no").onclick = () => box.close();
    box.onclose = () => { box.remove(); done(answer); };
    box.showModal();
  });
}

function frame() {
  const links = [["/classes", "Classes"], ["/plans", "Plans"], ["/rules", "House rules"]];
  if (me?.role === "member") links.push(["/bookings", "My classes"], ["/visits", "My visits"], ["/account", "Membership"]);
  if (me?.role === "coach") links.push(["/coach", "Attendance"]);
  if (me?.role === "manager") links.push(["/desk", "Front desk"]);
  $("#top").innerHTML = `<header class="bar"><a class="mark" href="/">Kettle and Crane</a><nav aria-label="Main">${links.map(([u, t]) => `<a href="${u}"${location.pathname === u ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
<div><label for="clock">Clock</label> <select id="clock"><option value="24">24-hour</option><option value="12"${twelve() ? " selected" : ""}>12-hour</option></select></div>${me ? `<span>${esc(me.name)}</span><button type="button" class="dim" id="out">Sign out</button>` : '<a href="/signin">Sign in</a>'}</header>`;
  $("#clock").onchange = e => { localStorage.setItem("clock", e.target.value); draw().then(() => $("#clock").focus()); };
  if (me) $("#out").onclick = async () => { await api("/session", "DELETE"); me = null; go("/"); };
}

const row = c => `<li><div><time datetime="${c.start}">${clock(c.start)}</time> <span class="soft">to ${clock(c.start, c.minutes)}</span></div><div><h3><a href="/classes/${c.id}">${esc(c.name)}</a></h3><p class="soft">${c.kind} with ${esc(c.coach)}, ${c.room}</p></div>${state(c)}</li>`;
const state = c => c.mine === "booked" ? '<span class="pill in">Booked</span>' : c.mine === "waiting" ? `<span class="pill wait">Waiting, number ${c.place}</span>` : c.opens ? "<span class=\"pill\">Not open yet</span>" : c.booked >= c.places ? '<span class="pill wait">Full</span>' : `<span class="pill">${many(c.places - c.booked, "place")} left</span>`;
const byDay = (list, level = 2) => { const days = {}; list.forEach(c => (days[c.start.slice(0, 10)] ??= []).push(c)); return Object.entries(days).map(([d, cs]) => `<section class="day"><h${level}>${day(d)}</h${level}><ul class="slots">${cs.map(row).join("")}</ul></section>`).join(""); };

async function home() {
  const [n, list] = await Promise.all([api("/now"), api("/classes")]);
  return ["Lift, ride, breathe", `<p class="lead">A gym in an old foundry with four kinds of classes. We are open day and night, every day of the year.</p><p><a class="go" href="/plans">See the plans</a></p>
<div class="panels"><section class="panel"><h2>In the gym now</h2><p class="big">${n.inside}</p><p class="soft">people at ${clock("2000-01-01T" + n.at)}. The number comes from the door and changes all the time.</p></section><section class="panel"><h2>Next classes</h2><ul>${list.classes.slice(0, 3).map(c => `<li><a href="/classes/${c.id}">${esc(c.name)}</a>, ${day(c.start)}, ${clock(c.start)}</li>`).join("")}</ul></section></div>`];
}

const view = { week: 0, kind: "" };
async function classes() {
  let { week } = view, all = [];
  return ["Classes", `<div class="tools"><button type="button" class="dim" id="turn">${week ? "Back to this week" : "Next 7 days"}</button><div class="f"><label for="kind">Kind</label><select id="kind"><option value="">All kinds</option>${["Boxing", "Cycling", "Strength", "Yoga"].map(k => `<option${k === view.kind ? " selected" : ""}>${k}</option>`).join("")}</select></div></div><div id="list"></div>`, async () => {
    const paint = kind => {
      const rows = all.filter(c => !kind || c.kind === kind);
      $("#list").innerHTML = `<p role="status">${week ? "From 7 days ahead" : "The next 7 days"}: ${many(rows.length, "class", "classes")}</p>${week ? '<p class="soft">Booking opens 6 days before the day of the class.</p>' : ""}` + byDay(rows);
    };
    const load = async () => { all = (await api("/classes?week=" + week)).classes; };
    $("#kind").onchange = e => { view.kind = e.target.value; paint(view.kind); };
    $("#turn").onclick = async e => {
      week = view.week = 1 - week;
      e.target.textContent = week ? "Back to this week" : "Next 7 days";
      await load();
#if fixed
      paint($("#kind").value);
#else
      paint();
#end
    };
    await load();
    paint(view.kind);
  }];
}

async function lesson([id]) {
  const { class: c } = await api("/classes/" + id);
  const free = c.places - c.booked;
  let act = "";
  if (c.over) act = "<p>This class has started already.</p>";
  else if (c.opens) act = `<p>Booking opens on ${day(c.opens)}.</p>`;
  else if (!me) act = '<p><a class="go" href="/signin">Sign in to book</a></p>';
  else if (me.role !== "member") act = "";
  else if (c.mine) act = `<p>${c.mine === "booked" ? "You have a place." : `You are number ${c.place} on the waiting list.`}</p><p><button type="button" class="dim" id="cancel">${c.mine === "booked" ? "Cancel my booking" : "Leave the waiting list"}</button></p>`;
  else act = `<p><button type="button" id="book">${free > 0 ? "Book a place" : "Join the waiting list"}</button></p><p class="bad" id="problem" role="alert"></p>`;
  return [c.name, `<p><a href="/classes">All classes</a></p><div class="panel"><dl><dt>Kind</dt><dd>${c.kind}</dd><dt>Day</dt><dd>${day(c.start)}</dd><dt>Time</dt><dd>${clock(c.start)} to ${clock(c.start, c.minutes)}</dd><dt>Coach</dt><dd>${esc(c.coach)}</dd><dt>Room</dt><dd>${c.room}</dd><dt>Places</dt><dd>${c.booked} of ${c.places} booked${c.waiting ? `, ${many(c.waiting, "person", "people")} waiting` : ""}</dd></dl>${act}</div>`, () => {
    if ($("#book")) $("#book").onclick = async e => {
#if fixed
      e.target.disabled = true;
      $("#problem").textContent = "";
      try {
        const r = await api(`/classes/${id}/book`, "POST");
        tell(r.state === "booked" ? "Your place is booked." : `You are number ${r.place} on the waiting list.`);
        go("/classes/" + id);
      } catch (x) { e.target.disabled = false; $("#problem").textContent = x.message; }
#else
      const r = await api(`/classes/${id}/book`, "POST").catch(x => { if (x.status === 401) throw x; });
      if (!r) return;
      tell(r.state === "booked" ? "Your place is booked." : `You are number ${r.place} on the waiting list.`);
      go("/classes/" + id);
#end
    };
    if ($("#cancel")) $("#cancel").onclick = async () => {
#if fixed
      const late = c.mine === "booked" && c.late;
#else
      const late = false;
#end
      if (!await ask(c.mine === "booked" ? "Cancel your booking?" : "Leave the waiting list?", late ? "The class starts in less than 6 hours. It will still count as one of your classes." : `${c.name}, ${day(c.start)}, ${clock(c.start)}`, c.mine === "booked" ? "Cancel my booking" : "Leave the list")) return;
      try {
        const r = await api(`/classes/${id}/cancel`, "POST");
        tell(c.mine === "waiting" ? "You are no longer on the waiting list." : r.counted ? "Your booking is cancelled. The class still counts, because it starts in less than 6 hours." : "Your booking is cancelled. The class does not count.");
      } catch (x) { tell(x.message); }
      draw();
    };
  }];
}

async function plans() {
  const { plans, joining } = await api("/plans");
  return ["Plans", `<p class="lead">Every plan runs for periods of 30 days. You can stop at the end of any period.</p><div class="panels">${plans.map(p => `<section class="panel"><h2>${p.name}</h2><p class="big">${euro(p.price)}</p><p class="soft">for 30 days</p><p>${p.text}</p><p>First payment: ${euro(p.first)}, with the joining fee of ${euro(joining)} that you pay once.</p>${me?.role === "member" ? `<p><a href="/account">Change my plan</a></p>` : `<p><a class="go" href="/join?plan=${p.id}">Join with ${p.name}</a></p>`}</section>`).join("")}</div>`];
}

async function join() {
  const { plans, joining } = await api("/plans"), chosen = new URLSearchParams(location.search).get("plan");
  return ["Become a member", `<form id="f" novalidate>${field("name", "Full name", 'autocomplete="name" required')}${field("email", "Email address", 'type="email" autocomplete="email" required')}${field("born", "Date of birth", 'type="date" autocomplete="bday" required')}<div class="f"><label for="plan">Plan</label><select id="plan" name="plan">${plans.map(p => `<option value="${p.id}"${p.id === chosen ? " selected" : ""}>${p.name}, ${euro(p.price)}</option>`).join("")}</select><p class="bad" id="plan-bad"></p></div>
<p>Joining fee, once: ${euro(joining)}. You pay the first period and the joining fee at the front desk. The <a href="/rules">house rules</a> apply.</p><p class="bad" id="problem" role="alert"></p><p><button>Send my registration</button></p></form>`, () => {
    $("#f").onsubmit = async ev => {
      ev.preventDefault();
      const v = Object.fromEntries(new FormData(ev.target));
      try {
        const r = await api("/join", "POST", v);
        ["name", "email", "born", "plan"].forEach(k => { $(`#${k}-bad`).textContent = r.errors?.[k] || ""; $("#" + k).toggleAttribute("aria-invalid", Boolean(r.errors?.[k])); if (r.errors?.[k]) { $("#" + k).setAttribute("aria-invalid", "true"); $("#" + k).setAttribute("aria-describedby", k + "-bad"); } });
        if (r.errors) { $("#problem").textContent = "Please correct the marked entries."; return; }
        main.innerHTML = `<h1 tabindex="-1">Welcome, ${esc(r.name)}</h1><p class="lead">Your registration for ${r.plan} is here. Come to the front desk with something that shows your name, and pay ${euro(r.first)} for the first 30 days and the joining fee. You get your card and your password there.</p><p><a href="/classes">See the classes</a></p>`;
        $("h1").focus();
      } catch (x) { $("#problem").textContent = x.message; }
    };
  }];
}

async function rules() {
  const list = (...x) => `<ul>${x.map(t => `<li>${t}</li>`).join("")}</ul>`;
  return ["House rules", `<h2>Membership</h2>${list("Members are at least 16 years old.", "A membership runs for periods of 30 days, not for calendar months.", "When you change to a more expensive plan, it starts at once. You pay the difference in price for the days that are left in the period, out of 30.", "When you change to a cheaper plan, it starts with the next period and nothing is due today.")}
<h2>Classes</h2>${list("Basic has 4 classes in every period. A class counts in the period in which you book it.", "You can book from 6 days before the day of the class.", "You can cancel without losing the class until 6 hours before it starts. If you cancel later, it still counts as one of your classes.")}
<h2>Waiting list</h2>${list("When a class is full you can join the waiting list. It has 5 places.", "When a place becomes free, the person who has waited longest gets it and is booked automatically. Somebody who has no classes left in the period is passed over.", "A place on the waiting list does not count as a class.")}
<h2>Attendance and visits</h2>${list("Coaches mark the attendance of their own classes only. They can look at the lists of their colleagues, but not change them.", "We count one visit a day, even if you go out and come back.", "Percentages of attendance are rounded down.")}`];
}

async function signin() {
  return ["Sign in", `<form id="f"><p class="bad" id="problem" role="alert"></p>${field("email", "Email address", 'type="email" autocomplete="username" required')}${field("password", "Password", 'type="password" autocomplete="current-password" required')}<p><button>Sign in</button></p></form><p class="soft">Lost your password? Ask at the front desk.</p>`, () => {
    $("#f").onsubmit = async ev => {
      ev.preventDefault();
      try {
        const r = await api("/session", "POST", Object.fromEntries(new FormData(ev.target)));
        if (r.error) { $("#problem").textContent = r.error; $("#password").value = ""; return; }
        me = r.user;
        go({ member: "/bookings", coach: "/coach", manager: "/desk" }[me.role]);
      } catch (x) { $("#problem").textContent = x.message; }
    };
  }];
}

const usage = d => d.limit ? `${d.used} of ${d.limit} classes used in this period` : `${many(d.used, "class", "classes")} booked in this period, no limit`;
async function bookings() {
  const d = await api("/bookings");
  return ["My classes", `<p>${d.plan}: ${usage(d)}. <a href="/rules">What counts?</a></p>${d.classes.length ? byDay(d.classes) : '<p>You have no classes ahead of you. <a href="/classes">Find a class</a></p>'}`];
}

async function visits() {
  const d = await api("/visits");
  return ["My visits", `<div class="panels"><section class="panel"><h2>This period</h2><p class="big">${many(d.days, "visit")}</p><p class="soft">since ${day(d.from)}. We count one visit a day.</p></section><section class="panel"><h2>Classes, last 90 days</h2><p class="big">${Math.floor(d.came * 100 / d.booked)}%</p><p class="soft">You came to ${d.came} of ${d.booked} booked classes. Rounded down.</p></section></div>
<h2>Entries at the door</h2>${table("Entries at the door", ["Day", "Time"], d.visits.map(v => `<tr><td>${day(v)}</td><td>${clock(v)}</td></tr>`))}`];
}

async function account() {
  const [d, { plans }] = await Promise.all([api("/account"), api("/plans")]);
  return ["Membership", `<div class="panel"><dl><dt>Name</dt><dd>${esc(d.name)}</dd><dt>Email</dt><dd>${esc(d.email)}</dd><dt>Plan</dt><dd>${d.planName}, ${euro(d.price)} for 30 days${d.next ? `. Changes to ${d.next} with the next period` : ""}</dd><dt>This period</dt><dd>${day(d.from)} to ${day(d.until)}, ${d.left} of 30 days left</dd><dt>Classes</dt><dd>${usage(d)}</dd></dl></div>
<h2>Change the plan</h2><ul>${plans.filter(p => p.id !== d.plan).map(p => `<li><a href="/account/plan/${p.id}">Change to ${p.name}</a>, ${euro(p.price)} for 30 days</li>`).join("")}</ul>
<h2>Payments</h2>${table("Payments", ["Receipt", "Date", "For", "Amount", "File"], d.payments.map(p => `<tr><td>${p.no}</td><td>${day(p.on)}</td><td>${esc(p.what)}</td><td class="n">${euro(p.sum)}</td><td><a href="/api/receipts/${p.no}.txt" download aria-label="Download receipt ${p.no}">Download</a></td></tr>`))}`];
}

async function change([plan]) {
  const q = await api("/account/quote/" + plan);
  return [`Change to ${q.name}`, `<div class="panel"><dl><dt>Plan now</dt><dd>${q.now}</dd><dt>New plan</dt><dd>${q.name}, ${euro(q.price)} for 30 days</dd><dt>Starts</dt><dd>${q.more > 0 ? "Today" : day(q.starts) + ", with the next period"}</dd>${q.more > 0 ? `<dt>Difference</dt><dd>${euro(q.more)} for 30 days</dd><dt>Days left</dt><dd>${q.left} of 30</dd>` : ""}<dt>Due today</dt><dd><b>${euro(q.due)}</b></dd></dl>
<p>${q.more > 0 ? "You pay the difference for the days that are left in this period." : "You keep your plan until the period is over. Nothing is due today."}</p><p><button type="button" id="yes">Change to ${q.name}</button></p></div><p><a href="/account">Back to my membership</a></p>`, () => {
    $("#yes").onclick = async e => {
      e.target.disabled = true;
      try { const r = await api("/account/plan", "POST", { plan }); tell(r.more > 0 ? `You are on ${r.name} now. ${euro(r.due)} was charged.` : `Your plan changes to ${r.name} on ${day(r.starts)}.`); go("/account"); }
      catch (x) { e.target.disabled = false; tell(x.message); }
    };
  }];
}

async function coach() {
  const { classes } = await api("/coach/classes");
  return ["Attendance", `<p>Classes from 3 days ago until 3 days ahead.</p>${table("Classes", ["Day", "Time", "Class", "Coach", "Booked", "Present"], classes.map(c => `<tr><td>${day(c.start)}</td><td>${clock(c.start)}</td><td><a href="/coach/${c.id}">${esc(c.name)}</a></td><td>${esc(c.coach)}${c.own ? " (you)" : ""}</td><td class="n">${c.booked} of ${c.places}</td><td class="n">${c.over ? c.marked || "Not marked" : ""}</td></tr>`))}`];
}

async function register([id]) {
  const d = await api("/coach/classes/" + id), c = d.class, may = d.mayMark && c.over;
  return [c.name, `<p><a href="/coach">All classes</a></p><p>${day(c.start)}, ${clock(c.start)}, ${c.room}. Coach: ${esc(c.coach)}</p><h2>${c.over ? "Who was there?" : "Booked"}</h2>
<form id="f"><ul class="people">${d.people.map(p => may ? `<li><label><input type="checkbox" value="${p.id}"${p.present ? " checked" : ""}> ${esc(p.name)}</label></li>` : `<li>${esc(p.name)}${c.over ? (p.present ? ", present" : ", not marked as present") : ""}</li>`).join("")}</ul>${may ? "<button>Save the attendance</button>" : c.over ? `<p class="soft">Only ${esc(c.coach)} can mark this class.</p>` : ""}</form>${d.waiting.length ? `<h2>Waiting list</h2><ol>${d.waiting.map(n => `<li>${esc(n)}</li>`).join("")}</ol>` : ""}`, () => {
    $("#f").onsubmit = async ev => {
      ev.preventDefault();
      const boxes = [...ev.target.querySelectorAll("input")];
#if fixed
      const present = boxes.filter(b => b.checked).map(b => b.value);
#else
      const present = boxes.filter(b => b.checked && b.checked !== b.defaultChecked).map(b => b.value);
#end
      try { await api(`/coach/classes/${id}/attendance`, "PUT", { present }); tell("The attendance is saved."); go("/coach"); } catch (x) { tell(x.message); }
    };
  }];
}

async function desk() {
  const { members } = await api("/desk");
  return ["Front desk", `<p>${members.length} members</p>${table("Members", ["Name", "Plan", "Period ends", "Last entry", "Entries today", "Door"], members.map(m => `<tr><td>${esc(m.name)}</td><td>${m.plan}</td><td>${day(m.until)}</td><td>${day(m.last)}, ${clock(m.last)}</td><td class="n">${m.today}</td><td><button type="button" class="dim" data-in="${m.id}" aria-label="Let ${esc(m.name)} in">Let in</button></td></tr>`))}`, () => {
    main.querySelectorAll("[data-in]").forEach(b => { b.onclick = async () => { b.disabled = true; try { const r = await api(`/desk/${b.dataset.in}/visit`, "POST"); tell(`${r.name} is in.`); } catch (x) { tell(x.message); } draw(); }; });
  }];
}

const ROUTES = [[/^\/$/, home], [/^\/classes$/, classes], [/^\/classes\/(\d+)$/, lesson], [/^\/plans$/, plans], [/^\/join$/, join], [/^\/rules$/, rules], [/^\/signin$/, signin], [/^\/bookings$/, bookings, 1], [/^\/visits$/, visits, 1], [/^\/account$/, account, 1], [/^\/account\/plan\/(\w+)$/, change, 1], [/^\/coach$/, coach, 1], [/^\/coach\/(\d+)$/, register, 1], [/^\/desk$/, desk, 1]];
async function draw(focus) {
  const mine = ++turn;
  let hit = null, page;
  for (const [re, fn, locked] of ROUTES) { const m = location.pathname.match(re); if (m) { hit = [fn, m.slice(1), locked]; break; } }
  if (hit?.[2] && !me) { history.replaceState({}, "", "/signin"); hit = [signin, []]; }
  frame();
  try { page = hit ? await hit[0](hit[1]) : ["Page not found", '<p>There is no page at this address.</p><p><a href="/">Go to the start</a></p>']; }
  catch (x) {
    if (x.status === 401) { me = null; if (mine === turn) go("/signin"); return; }
    page = [x.status === 404 ? "Not found" : x.status === 403 ? "No access" : "That did not work", `<p>${esc(x.message)}</p><p><a href="/">Go to the start</a></p>`];
  }
  if (mine !== turn) return;
  document.title = `${page[0]} - Kettle and Crane`;
  main.innerHTML = `<h1 tabindex="-1">${esc(page[0])}</h1>${page[1]}`;
  if (page[2]) await page[2]();
  if (focus) { scrollTo(0, 0); $("h1").focus(); }
}

document.addEventListener("click", e => {
  const a = e.target.closest("a");
  if (!a || a.hasAttribute("download") || a.origin !== location.origin || a.hash || e.ctrlKey || e.metaKey || e.shiftKey || a.pathname.startsWith("/api")) return;
  e.preventDefault();
  if (a.pathname + a.search !== location.pathname + location.search) go(a.pathname + a.search); else draw(true);
});
addEventListener("popstate", () => draw(true));
api("/me").then(r => { me = r.user; draw(); }).catch(x => { main.innerHTML = `<h1>That did not work</h1><p>${esc(x.message)}</p>`; });
