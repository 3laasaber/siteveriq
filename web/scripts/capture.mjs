// Screenshot every page of a running IronEye stack in a real browser (Chromium), at phone and desktop widths,
// in English and Arabic and in several themes, and report console errors and failed responses per page.
//
//   node web/scripts/capture.mjs --base http://localhost:3000 --out docs/evidence/ironeye/after \
//        --email owner@demo.ironeye.test --password "$(awk 'NR==1{print $2}' .local-stack/data/demo-credentials.txt)" \
//        --run <run id> --monitor <monitor id> [--set full|smoke]
//
// Writes PNGs and a capture-report.json (status, console errors, failed requests, horizontal overflow) to --out.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const here = path.dirname(fileURLToPath(import.meta.url));
const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, v, i, all) => (v.startsWith("--") ? [...acc, [v.slice(2), all[i + 1]]] : acc), []),
);
const BASE = args.base ?? "http://localhost:3000";
const OUT = path.resolve(args.out ?? path.join(here, "../test-results/capture"));
const SET = args.set ?? "full";
fs.mkdirSync(OUT, { recursive: true });

const CSRF = { "X-Requested-With": "siteveriq" };
const PUBLIC_PAGES = [
  ["welcome", "/welcome"],
  ["login", "/login"],
  ["register", "/register"],
];
const APP_PAGES = [
  ["overview", "/"],
  ["runs", "/runs"],
  ["run", args.run ? `/runs/${args.run}` : null],
  ["new-run", "/runs/new"],
  ["monitoring", "/monitoring"],
  ["monitor", args.monitor ? `/monitoring/${args.monitor}` : null],
  ["domains", "/domains"],
  ["team", "/team"],
  ["billing", "/billing"],
  ["settings", "/settings"],
  ["inbox", "/inbox"],
].filter(([, url]) => url);

const WIDTHS = SET === "smoke" ? [390, 1440] : [360, 390, 1024, 1440];
const VARIANTS =
  SET === "smoke"
    ? [{ lang: "en", appearance: "light" }]
    : SET === "review"
    ? [
        { lang: "en", appearance: "dark" },
        { lang: "ar", appearance: "light" },
      ]
    : [
        { lang: "en", appearance: "light" },
        { lang: "en", appearance: "dark" },
        { lang: "ar", appearance: "light" },
        { lang: "ar", appearance: "dark" },
      ];

const report = [];

async function settle(page) {
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  await page
    .waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity), null, { timeout: 5000 })
    .catch(() => {});
  await page.waitForTimeout(250);
}

async function overflow(page) {
  return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
}

async function shoot(ctx, name, url, tag, opts = {}) {
  const page = await ctx.newPage();
  const consoleErrors = [];
  const failed = [];
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text().slice(0, 200)));
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message.slice(0, 200)}`));
  page.on("response", (r) => r.status() >= 400 && failed.push(`${r.status()} ${new URL(r.url()).pathname}`));
  const res = await page.goto(BASE + url, { waitUntil: "networkidle" }).catch((e) => ({ status: () => `error ${e.message}` }));
  await page.waitForTimeout(600);
  await settle(page);
  const file = `${tag}-${name}.png`;
  await page.screenshot({ path: path.join(OUT, file), fullPage: !!opts.full });
  report.push({ page: name, url, tag, status: res?.status?.(), overflowPx: await overflow(page), consoleErrors, failed, file });
  await page.close();
}

const browser = await chromium.launch();
for (const width of WIDTHS) {
  const mobile = width < 800;
  for (const v of VARIANTS) {
    const ctx = await browser.newContext({
      baseURL: BASE,
      viewport: { width, height: mobile ? 844 : 900 },
      deviceScaleFactor: 1,
      isMobile: mobile,
      hasTouch: mobile,
      colorScheme: v.appearance === "light" ? "light" : "dark",
    });
    const prefs = { lang: v.lang, appearance: v.appearance };
    await ctx.addInitScript((p) => {
      if (!localStorage.getItem("sv-prefs-v1")) localStorage.setItem("sv-prefs-v1", JSON.stringify(p));
    }, prefs);
    const tag = `${width}-${v.lang}-${v.appearance}`;
    for (const [name, url] of PUBLIC_PAGES) await shoot(ctx, name, url, tag, { full: name === "welcome" && !mobile && v.lang === "en" });
    if (args.email) {
      const r = await ctx.request.post("/api/auth/login", { headers: CSRF, data: { email: args.email, password: args.password } });
      if (r.status() !== 200) throw new Error(`sign-in failed: ${r.status()} ${await r.text()}`);
      const pr = await ctx.request.put("/api/me/prefs", { headers: CSRF, data: prefs });
      if (pr.status() !== 200) throw new Error(`prefs failed: ${pr.status()}`);
      for (const [name, url] of APP_PAGES) await shoot(ctx, name, url, tag);
      await ctx.request.put("/api/me/prefs", { headers: CSRF, data: {} });
    }
    await ctx.close();
  }
}
await browser.close();
fs.writeFileSync(path.join(OUT, "capture-report.json"), JSON.stringify(report, null, 2));
const problems = report.filter((r) => r.overflowPx > 0 || (typeof r.status === "number" ? r.status >= 400 : true) || r.consoleErrors.length);
console.log(`${report.length} screenshots in ${OUT}; ${problems.length} with problems`);
for (const p of problems) console.log(` - ${p.tag} ${p.page}: status ${p.status}, overflow ${p.overflowPx}px, console ${JSON.stringify(p.consoleErrors)}`);
