import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { completedFixtureRun, resetPrefs } from "./helpers";

// IronEye flagship experience: public landing with the live demo, command palette, evidence viewer,
// and the phone layouts of the signed-out pages (a 31px Arabic overflow at 360px was found there).

const DATA_DIR = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "../test-results/siteveriq-data");
const MARKER = path.join(DATA_DIR, "demo-seeded.json");
const OUT = process.env.SITEVERIQ_EVIDENCE_DIR ?? path.join(__dirname, "../test-results/evidence");
fs.mkdirSync(OUT, { recursive: true });

async function settled(page: Page) {
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
}

async function axe(page: Page, label: string) {
  await settled(page);
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`)).toEqual([]);
}

async function noOverflow(page: Page, label: string) {
  for (const font of [null, '"DejaVu Sans", sans-serif']) {
    const tag = font ? await page.addStyleTag({ content: `*{font-family:${font} !important}` }) : null;
    const offenders = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      const out: string[] = [];
      for (const el of Array.from(document.body.querySelectorAll("*"))) {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && (r.right > vw + 0.5 || r.left < -0.5) && !el.closest(".visually-hidden, .skip")) {
          const cls = typeof el.className === "string" && el.className ? "." + el.className.split(" ").join(".") : "";
          out.push(`${el.tagName.toLowerCase()}${cls} [${Math.round(r.left)}..${Math.round(r.right)} of ${vw}]`);
        }
      }
      const overflow = document.documentElement.scrollWidth - vw;
      return overflow > 0 ? [`overflow ${overflow}px`, ...out.slice(0, 8)] : [];
    });
    expect(offenders, `${label}${font ? " (DejaVu Sans)" : ""}`).toEqual([]);
    await tag?.evaluate((el) => (el as Element).remove());
  }
}

async function anonPage(browser: Browser, width: number, prefs: Record<string, string> = {}) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width, height: 844 } });
  await ctx.addInitScript((p) => localStorage.setItem("sv-prefs-v1", JSON.stringify(p)), prefs);
  return { ctx, page: await ctx.newPage() };
}

let runId = "";
test.beforeAll(async ({ request }) => {
  // The live demo shows a real fixture run: record it the way the demo seed does.
  runId = await completedFixtureRun(request);
  fs.writeFileSync(MARKER, JSON.stringify({ run_id: runId, monitor_id: "" }));
});
test.afterAll(() => fs.rmSync(MARKER, { force: true }));

test("signed-out visitors land on the IronEye home page; the live demo shows the recorded run, not invented data", async ({ browser, request }) => {
  const { ctx, page } = await anonPage(browser, 1440);
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto("/");
  await expect(page).toHaveURL(/\/welcome$/);
  await expect(page).toHaveTitle(/IronEye/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Every flaw, seen.");

  // Every figure in the demo equals what the API stored for that run.
  const run = await (await request.get(`/api/runs/${runId}`)).json();
  const demo = page.getByTestId("live-demo");
  await expect(demo).toBeVisible();
  await expect(page.getByTestId("demo-findings-count")).toHaveText(String(run.findings.length));
  const shot = page.getByTestId("demo-shot");
  await expect(shot).toBeVisible();
  expect(await shot.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(100);
  const titles = await page.getByTestId("demo-findings").locator("strong").allTextContents();
  for (const t of titles) expect(run.findings.map((f: { text?: { en?: { title: string } }; title: string }) => f.text?.en?.title ?? f.title)).toContain(t);

  // Replay walks the recorded steps; choosing a step stops it.
  await page.getByTestId("demo-replay").click();
  await expect(page.getByTestId("demo-replay")).toHaveAttribute("aria-pressed", "true");
  await expect(demo.locator('[aria-current="step"]')).not.toHaveText(/Step 1 /, { timeout: 5000 });
  await demo.locator(".demo-timeline button").nth(1).click();
  await expect(page.getByTestId("demo-replay")).toHaveAttribute("aria-pressed", "false");
  await page.getByTestId("demo-more").click();
  await expect(page.getByTestId("demo-findings").locator("li")).toHaveCount(run.findings.length);

  await page.screenshot({ path: path.join(OUT, "ie-1440-en-light-welcome-full.png"), fullPage: true });
  await axe(page, "welcome en light");
  expect(errors).toEqual([]);

  // The showcase never carries account data, and other runs' files are not reachable through it.
  const body = await (await request.get("/api/showcase")).text();
  expect(body).not.toContain("@");
  expect((await request.get("/api/showcase/artifacts/..%2Fsiteveriq.sqlite3")).status()).toBe(404);
  await ctx.close();
});

test("landing in Arabic and dark, and the live demo's honest fallback when no demo is recorded", async ({ browser }) => {
  const { ctx, page } = await anonPage(browser, 1440, { lang: "ar", appearance: "dark" });
  await page.goto("/welcome");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("كل خلل مرئي.");
  await expect(page.getByTestId("live-demo")).toBeVisible();
  await page.screenshot({ path: path.join(OUT, "ie-1440-ar-dark-welcome.png") });
  await axe(page, "welcome ar dark");

  fs.renameSync(MARKER, `${MARKER}.off`);
  try {
    await page.reload();
    await expect(page.getByTestId("demo-off")).toBeVisible();
  } finally {
    fs.renameSync(`${MARKER}.off`, MARKER);
  }
  await ctx.close();
});

for (const width of [360, 390, 430] as const) {
  test(`phones ${width}px: landing, sign-in and sign-up fit in English and Arabic`, async ({ browser }) => {
    for (const lang of ["en", "ar"] as const) {
      const { ctx, page } = await anonPage(browser, width, { lang, appearance: lang === "ar" ? "dark" : "light" });
      for (const [name, url, ready] of [
        ["welcome", "/welcome", "[data-testid=live-demo]"],
        ["login", "/login", "form"],
        ["register", "/register", "form"],
      ] as const) {
        await page.goto(url);
        await expect(page.locator(ready).first()).toBeVisible();
        await settled(page);
        await noOverflow(page, `${width} ${lang} ${name}`);
        await page.screenshot({ path: path.join(OUT, `ie-${width}-${lang}-${name}.png`) });
      }
      await axe(page, `${width} ${lang} register`);
      await ctx.close();
    }
  });
}

test("reduced motion: the landing has no running animation and no tilt", async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, reducedMotion: "reduce", viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  await page.goto("/welcome");
  await expect(page.getByTestId("live-demo")).toBeVisible();
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await page.mouse.move(1000, 300);
  await page.mouse.move(1100, 500);
  expect(await page.locator(".iris-stage").evaluate((el) => getComputedStyle(el).transform)).toBe("none");
  await ctx.close();
});

test.describe("signed in", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    await resetPrefs(page);
  });

  test("command palette: keyboard open, filter, navigate, and focus returns on Escape", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByTestId("overview")).toBeVisible();
    await page.keyboard.press("Control+k");
    const dialog = page.getByTestId("cmd-dialog");
    await expect(dialog).toBeVisible();
    await expect(page.getByTestId("cmd-input")).toBeFocused();
    await axe(page, "command palette");
    await page.keyboard.type("bill");
    await expect(dialog.getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/billing$/);
    await expect(dialog).toHaveCount(0);

    await page.getByTestId("cmd-open").click();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByTestId("cmd-go-runs")).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page.getByTestId("cmd-open")).toBeFocused();

    // Actions work too: switch to Arabic from the palette.
    await page.keyboard.press("Control+k");
    await page.keyboard.type("Arabic");
    await page.keyboard.press("Enter");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await resetPrefs(page);
  });

  test("evidence viewer: step through screenshots by keyboard, in both directions and languages", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/runs/${runId}`);
    await expect(page.getByTestId("steps")).toBeVisible();
    await page.getByTestId("open-viewer").click();
    const viewer = page.getByTestId("evidence-viewer");
    await expect(viewer).toBeVisible();
    await expect(page.getByTestId("ev-close")).toBeFocused();
    await expect(page.getByTestId("ev-counter")).toContainText("Step 1 of");
    expect(await page.getByTestId("ev-image").evaluate((el: HTMLImageElement) => el.decode().then(() => el.naturalWidth))).toBeGreaterThan(100);
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("ev-counter")).toContainText("Step 2 of");
    await expect(page.getByTestId("ev-prev")).toBeEnabled();
    await page.screenshot({ path: path.join(OUT, "ie-1440-en-light-evidence-viewer.png") });
    await axe(page, "evidence viewer");
    await page.keyboard.press("Escape");
    await expect(viewer).toHaveCount(0);
    await expect(page.getByTestId("open-viewer")).toBeFocused();

    // Arabic: the arrow keys follow the reading direction.
    await page.getByTestId("lang-toggle").click();
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await page.getByTestId("open-viewer").click();
    await page.keyboard.press("ArrowLeft");
    await expect(page.getByTestId("ev-counter")).toContainText("٢");
    await axe(page, "evidence viewer ar");
    await page.keyboard.press("Escape");
    await resetPrefs(page);
  });

  test("overview shows the latest scan as a step strip with a link to its evidence", async ({ page }) => {
    await page.goto("/");
    const strip = page.getByTestId("scan-strip");
    await expect(strip).toBeVisible();
    expect(await strip.locator("li").count()).toBeGreaterThan(3);
    await axe(page, "overview strip");
  });
});
