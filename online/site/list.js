"use strict";
/* The online list: signs in, reads once, and reads again only when asked. The key in config.js is the public one; the database decides by
   who is signed in. The session lives in this tab and ends with it. */
const { project, key } = window.IRONEYE;
let session = JSON.parse(sessionStorage.getItem("session") ?? "null");
let data = null, countdown = 0;

class Trouble extends Error {}

async function ask(method, path, body, token = session?.access_token) {
  let r;
  try {
    r = await fetch(project + path, { method, body: body && JSON.stringify(body), headers: { apikey: key, "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  } catch {
    throw new Trouble("away");
  }
  if (r.ok) return r.status === 204 ? null : r.json().catch(() => null);
  if (r.status === 402) throw new Trouble("quota");
  if (r.status === 429) throw new Trouble("busy");
  throw new Trouble(r.status === 401 ? "over" : r.status >= 500 ? "away" : "refused");
}

function keep(s) {
  session = s && { access_token: s.access_token, refresh_token: s.refresh_token, until: Date.now() + (s.expires_in - 60) * 1000 };
  if (session) sessionStorage.setItem("session", JSON.stringify(session));
  else sessionStorage.removeItem("session");
}

/** Like ask, for somebody who is signed in. */
async function mine(method, path, body) {
  if (Date.now() > session.until) {
    try {
      keep(await ask("POST", "/auth/v1/token?grant_type=refresh_token", { refresh_token: session.refresh_token }, null));
    } catch (e) {
      throw new Trouble(e.message === "refused" ? "over" : e.message);
    }
  }
  return ask(method, path, body);
}

function say(text) {
  $("say").textContent = text ?? "";
  $("say").hidden = !text;
}

/** One action at a time; what goes wrong is told in words. */
async function act(button, what) {
  if (button?.disabled) return;
  if (button) button.disabled = true;
  say();
  try {
    await what();
  } catch (e) {
    if (!(e instanceof Trouble)) throw e;
    if (e.message === "over") leave();
    say(t(`why.${e.message in { away: 1, quota: 1, busy: 1, over: 1, login: 1, signup: 1 } ? e.message : "away"}`));
  } finally {
    if (button) button.disabled = false;
  }
}

function leave() {
  keep(null);
  data = null;
  clearInterval(countdown);
  $("line").hidden = true;
  show();
}

async function load() {
  const [devices, rows] = await Promise.all([
    mine("GET", "/rest/v1/devices?select=id,name,sent_at,removed_at&order=paired_at"),
    mine("GET", "/rest/v1/summaries?select=site,scanned_at,score,checked,high,medium,low&order=scanned_at.desc&limit=100"),
  ]);
  if (data && devices.length > data.devices.length) $("line").hidden = true;  // it has done its work
  data = { devices, rows };
  show();
}

const cell = (...what) => {
  const td = document.createElement("td");
  td.append(...what);
  return td;
};
/** On a phone the heads of the columns are not in sight. */
const named = (key, td) => {
  td.dataset.name = t(key);
  return td;
};
const when = (at) => new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short" }).format(new Date(at));

function show() {
  $("unset").hidden = !!project;
  $("door").hidden = !project || !!session;
  $("inside").hidden = !data;
  $("out").hidden = !session;
  if (!data) return;
  const latest = [...new Map([...data.rows].reverse().map((r) => [r.site, r])).values()].sort((a, b) => (a.scanned_at < b.scanned_at ? 1 : -1));
  $("sites").hidden = !latest.length;
  $("none").hidden = !!latest.length;
  $("sites").tBodies[0].replaceChildren(...latest.map((r) => {
    const tr = document.createElement("tr"), site = document.createElement("bdi");
    site.textContent = r.site;
    tr.append(cell(site), cell(r.score === null ? t("withheld") : num(r.score)), named("checked", cell(new Intl.NumberFormat(locale(), { style: "percent" }).format(r.checked / 100))),
      cell(t("problems.of", { high: num(r.high), medium: num(r.medium), low: num(r.low) })), named("when", cell(when(r.scanned_at))));
    return tr;
  }));
  const there = data.devices.filter((d) => !d.removed_at);
  $("pcs").replaceChildren(...(there.length ? there : [null]).map((d) => {
    const li = document.createElement("li");
    if (!d) {
      li.textContent = t("noPcs");
      return li;
    }
    const name = document.createElement("bdi"), info = document.createElement("span"), x = document.createElement("button");
    name.textContent = d.name;
    info.className = "help";
    info.textContent = d.sent_at ? t("last", { at: when(d.sent_at) }) : t("never");
    x.type = "button";
    x.className = "danger";
    x.textContent = t("remove");
    x.setAttribute("aria-label", `${t("remove")} ${d.name}`);
    x.addEventListener("click", async () => (await sure("remove", { name: d.name })) && act(x, async () => { await mine("POST", "/rest/v1/rpc/remove_device", { device: d.id }); await load(); }));
    li.append(name, info, x);
    return li;
  }));
}

function sure(what, with_) {
  const box = $("sure");
  box.querySelector("p").textContent = t(`sure.${what}`, with_);
  box.returnValue = "no";
  box.showModal();
  return new Promise((done) => box.addEventListener("close", () => done(box.returnValue === "yes"), { once: true }));
}

$("sign").addEventListener("submit", (e) => {
  e.preventDefault();
  const { email, password } = Object.fromEntries(new FormData(e.target)), up = e.submitter?.value === "up";
  act(e.submitter, async () => {
    let got;
    try {
      got = await ask("POST", up ? "/auth/v1/signup" : "/auth/v1/token?grant_type=password", { email, password }, null);
    } catch (err) {
      throw new Trouble(err.message === "refused" || err.message === "over" ? (up ? "signup" : "login") : err.message);
    }
    if (!got.access_token) return say(t("confirm"));
    keep(got);
    e.target.reset();
    await load();
  });
});
$("out").addEventListener("click", (e) => act(e.currentTarget, async () => { const was = session; leave(); await ask("POST", "/auth/v1/logout?scope=local", undefined, was.access_token).catch(() => {}); }));
$("again").addEventListener("click", (e) => act(e.currentTarget, load));
$("empty").addEventListener("click", async (e) => { const b = e.currentTarget; if (await sure("empty")) act(b, async () => { await mine("DELETE", "/rest/v1/summaries?site=not.is.null"); await load(); }); });
$("gone").addEventListener("click", async (e) => { const b = e.currentTarget; if (await sure("gone")) act(b, async () => { await mine("POST", "/rest/v1/rpc/delete_account", {}); leave(); }); });
$("pair").addEventListener("click", (e) => act(e.currentTarget, async () => {
  const { code, seconds } = await mine("POST", "/rest/v1/rpc/new_pairing", {}), until = Date.now() + seconds * 1000;
  const code_ = $("line").querySelector("code");
  code_.textContent = `${project} ${key} ${code.match(/.{4}/g).join("-")}`;
  $("line").hidden = false;
  $("copy").hidden = false;
  clearInterval(countdown);
  const tick = () => {
    const n = Math.round((until - Date.now()) / 1000);
    $("left").textContent = n > 0 ? t("left", { n: num(n) }) : t("over");
    if (n > 0) return;
    clearInterval(countdown);
    code_.textContent = "";
    $("copy").hidden = true;
  };
  countdown = setInterval(tick, 1000);
  tick();
}));
$("copy").addEventListener("click", async (e) => { const b = e.currentTarget; await navigator.clipboard.writeText($("line").querySelector("code").textContent); b.textContent = t("copied"); setTimeout(() => { b.textContent = t("copy"); }, 2000); });

window.spoken = show;
speak();
if (project && session) act(null, load);
