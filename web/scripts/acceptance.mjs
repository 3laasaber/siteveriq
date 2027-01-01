/**
 * The owner's acceptance scenario, through the real web app, API, worker browser and model. Local and synthetic only.
 *   node scripts/acceptance.mjs OUT_DIR [--planner agent|heuristic] [--seconds 1500]
 * Needs: the web app on :3000, the API on :8000 with the synthetic shop on :8100 (docs/test-plans/acceptance.md).
 * It watches one scan of the shop with its faults and one after the repair, and stops a third. It writes what it
 * measured to OUT_DIR/report.json, pictures of the dashboard, and a video of it.
 */
import { execSync } from "node:child_process";
import { mkdirSync, renameSync, writeFileSync } from "node:fs";
import { chromium } from "playwright";

const arg = (name, fallback) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : fallback; };
const OUT = process.argv[2], WEB = process.env.WEB_URL ?? "http://127.0.0.1:3000", SHOP = process.env.SHOP_URL ?? "http://127.0.0.1:8100/";
const planner = arg("--planner", "agent"), max_seconds = Number(arg("--seconds", "1500"));
for (const u of [WEB, SHOP]) if (!["127.0.0.1", "localhost"].includes(new URL(u).hostname)) throw new Error(`${u}: this script only runs against this computer`);
const CSRF = { "X-Requested-With": "siteveriq" };
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch();

async function member(name) {
  const context = await browser.newContext({ baseURL: WEB, viewport: { width: 1280, height: 800 }, recordVideo: { dir: OUT, size: { width: 1280, height: 800 } } });
  const email = `${name}-${Date.now()}@example.test`, rq = context.request;
  await rq.post("/api/auth/register", { headers: CSRF, data: { email, password: "correct horse battery", display_name: name, org_name: name } });
  const { messages } = await (await rq.get(`/api/dev/outbox?to=${encodeURIComponent(email)}`)).json();
  const token = decodeURIComponent(messages.find((m) => m.kind === "verify").body.match(/token=(\S+)/)[1]);
  await rq.post("/api/auth/verify-email", { headers: CSRF, data: { token } });
  return { context, rq, page: await context.newPage() };
}

/** Follows the live feed as the dashboard does, and notes when each event arrived. */
async function follow(who, id) {
  const events = [], cookie = (await who.context.cookies()).map((c) => `${c.name}=${c.value}`).join("; ");
  const res = await fetch(`${WEB}/api/runs/${id}/live`, { headers: { cookie } });
  const done = (async () => {
    let rest = "";
    for await (const part of res.body.pipeThrough(new TextDecoderStream())) {
      const lines = (rest + part).split("\n");
      rest = lines.pop();
      for (const l of lines) if (l.startsWith("data: ")) {
        const { jpeg, ...e } = JSON.parse(l.slice(6));
        events.push({ ...e, got: Date.now(), bytes: jpeg?.length });
      }
    }
  })();
  return { events, done, async until(test, ms = 60_000) {
    for (const end = Date.now() + ms; Date.now() < end; await new Promise((r) => setTimeout(r, 25))) { const e = events.find(test); if (e) return e; }
    throw new Error("an expected live event did not arrive");
  } };
}

const owner = await member("Owner"), stranger = await member("Stranger");
const detail = async (id) => (await owner.rq.get(`/api/runs/${id}`)).json();
const start = async () => {
  const cfg = (await (await owner.rq.get("/api/config")).json());
  const top = planner === "agent" ? cfg.agent : cfg.limits;
  const r = await owner.rq.post("/api/runs", { headers: CSRF, data: { target_url: SHOP, planner, max_steps: top.max_steps, max_seconds: Math.min(max_seconds, top.max_seconds), authorization_confirmed: true } });
  if (r.status() !== 201) throw new Error(await r.text());
  return (await r.json()).id;
};
const shoot = (name) => owner.page.screenshot({ path: `${OUT}/${name}.png` });
const press = async (name, live, test) => {
  const from = Date.now(), n = live.events.length;
  await owner.page.getByTestId(name).click();
  const e = await live.until((x) => live.events.indexOf(x) >= n && test(x));
  return e.got - from;
};

/** A person takes the browser, moves and scrolls in it, and gives it back. The agent does nothing meanwhile, and goes on afterwards. */
async function byHand(id, live) {
  const out = { take_ack_ms: await press("take-control", live, (e) => e.type === "state" && e.state === "user_control") };
  await owner.page.getByTestId("person-tools").waitFor();
  const at = live.events.length, box = await owner.page.getByTestId("stage-canvas").boundingBox();
  await owner.page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await owner.page.mouse.click(box.x + box.width * 0.98, box.y + box.height * 0.6); // the empty edge of the page
  const down = await live.until((e) => e.type === "cursor" && e.kind === "down" && live.events.indexOf(e) >= at);
  out.click_seen_in_the_browser_at = [down.x, down.y];
  await owner.page.getByTestId("person-tools").getByRole("button").last().scrollIntoViewIfNeeded();
  await owner.page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await owner.page.mouse.wheel(0, 400);
  await new Promise((r) => setTimeout(r, 4000));
  await shoot("by-hand");
  const mine = live.events.slice(at);
  out.pictures = mine.filter((e) => e.type === "frame").length;
  out.agent_actions_meanwhile = mine.filter((e) => e.type === "action" && e.phase === "start").length;
  out.stranger_input = (await stranger.rq.post(`/api/runs/${id}/input`, { headers: CSRF, data: { kind: "scroll", x: 0.5, y: 0.5, dy: 100 } })).status();
  const back = live.events.length;
  out.give_back_ack_ms = await press("give-back", live, (e) => e.type === "state" && e.state === "running");
  const next = await live.until((e) => e.type === "action" && e.phase === "start" && live.events.indexOf(e) >= back, 600_000);
  out.agent_goes_on_with = next.label;
  return out;
}

async function watched(fixed) {
  await fetch(`${SHOP}__fixture/repair`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ fixed }) });
  const id = await start(), began = Date.now(), name = fixed ? "repaired" : "faulty";
  await owner.page.goto(`/runs/${id}`);
  const live = await follow(owner, id);
  const frame = await live.until((e) => e.type === "frame");
  const out = { run: id, first_picture_ms: frame.got - began, status_at_first_picture: (await detail(id)).status };
  if (!fixed) {
    await live.until((e) => e.type === "action" && (e.test || planner !== "agent"), 600_000);
    await shoot("live");
    out.pause_ack_ms = await press("pause", live, (e) => e.type === "state" && e.state === "paused");
    const steps = (await detail(id)).steps.length, at = live.events.length;
    await new Promise((r) => setTimeout(r, 5000));
    out.actions_in_5_s_of_pause = live.events.slice(at).filter((e) => e.type === "action").length;
    out.steps_added_in_pause = (await detail(id)).steps.length - steps;
    await shoot("paused");
    out.stranger = Object.fromEntries(await Promise.all(["", "/live", "/recording"].map(async (p) => [`GET ${p || "/"}`, (await stranger.rq.get(`/api/runs/${id}${p}`)).status()])));
    out.stranger["POST /control"] = (await stranger.rq.post(`/api/runs/${id}/control`, { headers: CSRF, data: { action: "resume" } })).status();
    out.resume_ack_ms = await press("resume", live, (e) => e.type === "state" && e.state === "running");
    await live.until((e) => e.type === "action" && e.phase === "start" && live.events.indexOf(e) > at, 600_000);
    out.by_hand = await byHand(id, live);
  }
  await live.done;
  const run = await detail(id), end = live.events.find((e) => e.type === "end");
  const did = (re) => live.events.filter((e) => e.type === "action" && e.phase === "done" && e.test && re.test(e.label)).map((e) => ({ step: e.step, test: e.label, saw: e.observed }));
  Object.assign(out, {
    status: run.status, stop_reason: run.stop_reason, planner: run.planner, model: run.agent?.model ?? null, seconds: run.usage.elapsed_seconds, model_calls: run.usage.ai_calls,
    model_calls_saved: run.usage.ai_calls_saved, cost_usd: run.usage.ai_cost_usd, pictures_before_the_end: live.events.filter((e) => e.type === "frame" && e.got < end.got).length,
    searches: did(/search with/i).slice(0, 5), adds: did(/add to (cart|bag)|"add/i).slice(0, 5), quantities: did(/quantity|update/i).slice(0, 5),
    wrong_totals: run.findings.filter((f) => ["agent_sum_wrong", "business_logic_subtotal"].includes(f.kind) || /subtotal|total/i.test(f.title)).map((f) => ({
      kind: f.kind, severity: f.severity, title: f.title, detail: f.detail, expected: f.evidence.expected, observed: f.evidence.actual, proof: f.evidence.proof, how: f.evidence.steps, picture: f.evidence.screenshot })),
    right_totals: run.steps.filter((s) => s.outcome.calculated).map((s) => ({ step: s.idx, after: s.action.label, calculated: s.outcome.calculated, picture: s.screenshot, sha256: s.screenshot_sha256 })),
    findings: run.findings.length,
  });
  for (const x of [...out.wrong_totals.slice(0, 1), ...out.right_totals.slice(-1)]) if (x.picture)
    writeFileSync(`${OUT}/${name}-${x.kind ? "wrong" : "right"}-total.jpg`, await (await owner.rq.get(`/api/runs/${id}/artifacts/${x.picture}`)).body());
  await owner.page.getByTestId("verdict").waitFor({ timeout: 30_000 });
  await shoot(`${name}-result`);
  out.replay_badge = await owner.page.getByTestId("recording-badge").innerText({ timeout: 30_000 }).catch(() => null);
  out.live_badge_after_the_end = await owner.page.getByTestId("live-badge").count();
  return out;
}

async function stopped() {
  const id = await start();
  await owner.page.goto(`/runs/${id}`);
  const live = await follow(owner, id);
  await live.until((e) => e.type === "frame");
  await owner.page.getByTestId("stop").click();
  const from = Date.now();
  await owner.page.getByTestId("stop-yes").click();
  const end = await live.until((e) => e.type === "end");
  await new Promise((r) => setTimeout(r, 1500));
  return { run: id, stop_ack_ms: end.got - from, status: (await detail(id)).status, actions_after_the_end: live.events.filter((e) => e.type === "action" && e.got > end.got).length };
}

const report = {
  commit: execSync("git rev-parse HEAD").toString().trim(), uncommitted_changes: execSync("git status --porcelain --untracked-files=no").toString().trim() !== "",
  started: new Date().toISOString(), planner, shop: "synthetic, local",
};
const save = () => writeFileSync(`${OUT}/report.json`, JSON.stringify(report, null, 1));
report.faulty_shop = await watched(false); save();
report.repaired_shop = await watched(true); save();
report.stopped_scan = await stopped(); save();
await fetch(`${SHOP}__fixture/repair`, { method: "POST", headers: { "content-type": "application/json" }, body: '{"fixed":false}' });
const video = owner.page.video();
await owner.context.close();
renameSync(await video.path(), `${OUT}/dashboard.webm`);
await stranger.context.close();
await browser.close();
console.log(JSON.stringify(report, null, 1));
