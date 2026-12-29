import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/** The landing page's numbers must be the recorded run's numbers, not copy. */
const snap = JSON.parse(fs.readFileSync(path.join(__dirname, "../public/demo/snapshot.json"), "utf8"));
type SnapFinding = { kind: string; severity: string; step_idx: number; text: { en: { title: string } }; evidence: { screenshot?: string } };
const findings = snap.findings as SnapFinding[];

async function visitor(browser: Browser, opts: { width?: number; height?: number; motion?: "reduce" | "no-preference" } = {}) {
  const ctx = await browser.newContext({
    storageState: { cookies: [], origins: [] },
    viewport: { width: opts.width ?? 1280, height: opts.height ?? 860 },
    reducedMotion: opts.motion ?? "reduce",
  });
  return { ctx, page: await ctx.newPage() };
}

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

test("signed-out visitors to / see the landing page; its numbers come from the recorded run", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  await page.goto("/");
  await expect(page).toHaveURL(/\/welcome$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("before your customers do");
  await page.getByTestId("demo-details").locator("summary").click();
  const caught = snap.defects.filter((d: { found: boolean }) => d.found).length;
  await expect(page.getByTestId("demo-caught")).toHaveText(`${caught}/${snap.defects.length}`);
  await expect(page.getByTestId("demo-provenance")).toContainText(snap.provenance.run_id.slice(0, 8));
  await expect(page.getByTestId("demo-cost")).toHaveText(`$${snap.cost.run_usd.toFixed(4)}`);
  await expect(page.getByTestId("timeline-step")).toHaveCount(snap.steps.length);
  // Every exported screenshot exists and is served.
  for (const name of new Set(findings.map((f) => f.evidence.screenshot).filter(Boolean))) {
    expect((await page.request.get(`/demo/${name}`)).status()).toBe(200);
  }
  await axe(page, "landing light");
  await ctx.close();
});

test("with no API behind the web app (a web-only deployment), / still shows the landing from the recorded run", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  // What a failed rewrite to a missing API looks like to the browser.
  await ctx.route("**/api/**", (route) => route.fulfill({ status: 502, body: "Bad Gateway" }));
  await page.goto("/");
  await expect(page).toHaveURL(/\/welcome$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("before your customers do");
  await page.getByTestId("demo-details").locator("summary").click();
  const caught = snap.defects.filter((d: { found: boolean }) => d.found).length;
  await expect(page.getByTestId("demo-caught")).toHaveText(`${caught}/${snap.defects.length}`);
  await expect(page.getByTestId("timeline-step")).toHaveCount(snap.steps.length);
  await expect(page.getByText("Cannot reach the IronEye API")).toHaveCount(0);
  await ctx.close();
});

test("a failed or cancelled session check does not send / to the landing (WebKit cancels it on navigation)", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  await ctx.route("**/api/auth/session", (route) => route.abort("failed"));
  await page.goto("/");
  await expect(page.getByText("Cannot reach the IronEye API")).toBeVisible();
  // Asserting that no navigation happens needs a short wait: a redirect would start right after this render.
  await page.waitForTimeout(1500);
  expect(new URL(page.url()).pathname).toBe("/");
  await expect(page.getByText("Cannot reach the IronEye API")).toBeVisible();
  await ctx.close();
});

test("with no API deployed, sign-in says the API cannot be reached instead of a bare status code", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  await ctx.route("**/api/**", (route) =>
    route.fulfill({ status: 404, contentType: "text/html", body: "<!doctype html><title>404</title>The page could not be found" }));
  await page.goto("/login");
  await page.getByLabel("Email").fill("someone@example.com");
  await page.getByLabel("Password").fill("correct horse battery");
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-error")).toHaveText("Cannot reach the IronEye API.");
  await ctx.close();
});

test("a page that is reloaded again and again always finishes loading", async ({ page }) => {
  // WebKit waited forever in one of ten reloads when the font was asked for twice (Link header and page).
  await page.goto("/login");
  for (let i = 0; i < 40; i++) await page.reload({ timeout: 10_000 });
});

test("nothing moves under the pointer while fonts and pictures arrive", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  await ctx.route(/\.(woff2|webp)$/, async (r) => {
    await new Promise((done) => setTimeout(done, 900));
    await r.continue().catch(() => {});
  });
  const places = () => page.evaluate(() => [...document.querySelectorAll(".lp-details, .lp h2")].map((e) => Math.round(e.getBoundingClientRect().top + scrollY)));
  await page.goto("/welcome", { waitUntil: "commit" });
  await page.getByTestId("demo-details").waitFor();
  await page.evaluate(() => Promise.all([...document.querySelectorAll('link[rel="stylesheet"]')].map((l) => (l as HTMLLinkElement).sheet || new Promise((done) => l.addEventListener("load", done)))));
  const early = await places();
  await page.waitForLoadState("load");
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(300);
  expect(await places()).toEqual(early);
  await ctx.close();
});

test("the demo timeline is keyboard operable and drives the evidence viewer", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  const wrong: string[] = [];
  page.on("pageerror", (e) => wrong.push(`error: ${e.message}`));
  page.on("requestfailed", (r) => wrong.push(`failed: ${r.url()} ${r.failure()?.errorText}`));
  await page.addInitScript(() => {
    const seen: string[] = ((window as unknown as { seen: string[] }).seen = []);
    for (const type of ["mousedown", "mouseup", "click", "toggle"]) addEventListener(type, (e) => seen.push(`${Math.round(performance.now())} ${type} ${(e.target as Element).tagName}`), true);
  });
  await page.goto("/welcome");
  await page.getByTestId("demo-details").locator("summary").click();
  const pressed = page.locator('[data-testid="timeline-step"][aria-pressed="true"]');
  const viewer = page.getByTestId("evidence-viewer");
  // Default: the first step with the most severe finding.
  const first = findings.filter((f) => f.severity === "high").map((f) => f.step_idx).sort((a, b) => a - b)[0];
  await expect(pressed).toHaveText(new RegExp(`^${first}\\b`));
  // <details> opens before React has attached its handlers, so the first key can come too early.
  await expect(async () => {
    await pressed.focus();
    await page.keyboard.press("End");
    await expect(pressed).toHaveText(new RegExp(`^${snap.steps.length}\\b`), { timeout: 1_000 });
  }).toPass({ timeout: 15_000 }).catch(async (e) => {
    // Seen a few times in WebKit on CI only, cause not found. On 29 December the summary kept the focus, as if the part had stayed closed: say what the page was like.
    const state = await page.evaluate(() => {
      const bead = document.querySelector('[data-testid="timeline-step"][aria-pressed="true"]');
      return {
        focused: document.activeElement?.outerHTML.slice(0, 120), windowFocused: document.hasFocus(),
        open: document.querySelector<HTMLDetailsElement>('[data-testid="demo-details"]')?.open, seen: (window as unknown as { seen: string[] }).seen,
        hydrated: !!bead && Object.keys(bead).some((k) => k.startsWith("__reactProps")),
        scripts: performance.getEntriesByType("resource").filter((r) => r.name.endsWith(".js")).length,
      };
    });
    throw new Error(`${e.message}\n${JSON.stringify({ ...state, wrong }, null, 1)}`);
  });
  await expect(viewer).toContainText(`Step ${snap.steps.length}`);
  await page.keyboard.press("Home");
  await expect(pressed).toHaveText(/^1\b/);
  await page.keyboard.press("ArrowRight");
  await expect(pressed).toHaveText(/^2\b/);
  // Selecting a caught defect jumps to the step that shows it.
  const crash = findings.find((f) => f.kind === "form_submit_error")!;
  await page.getByRole("button", { name: crash.text.en.title }).click();
  await expect(pressed).toHaveText(new RegExp(`^${crash.step_idx}\\b`));
  await expect(viewer).toContainText(crash.text.en.title);
  await expect(viewer).toContainText("hash verified");
  await ctx.close();
});

test("landing in Arabic and dark mode: RTL, axe, and no horizontal overflow on phones", async ({ browser }) => {
  for (const [width, height] of [[360, 780], [390, 844], [430, 932]]) {
    const { ctx, page } = await visitor(browser, { width, height });
    await page.goto("/welcome");
    await page.evaluate(() => localStorage.setItem("sv-prefs-v1", JSON.stringify({ lang: "ar", appearance: "dark" })));
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("اعرف عيوب موقعك");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0);
    if (width === 390) await axe(page, "landing ar dark");
    await ctx.close();
  }
});

test("motion: the owl moves by default, and nothing runs with reduced motion", async ({ browser }) => {
  const moving = await visitor(browser, { motion: "no-preference" });
  await moving.page.goto("/welcome");
  expect(await moving.page.evaluate(() => document.getAnimations().some((a) => a.playState === "running"))).toBe(true);
  await moving.ctx.close();

  const still = await visitor(browser, { motion: "reduce" });
  await still.page.goto("/welcome");
  await still.page.waitForTimeout(300);
  expect(await still.page.evaluate(() => document.getAnimations().filter((a) => a.playState === "running").length)).toBe(0);
  await still.ctx.close();
});

test("the owl walks to each recorded fault and frames the place the browser measured", async ({ browser }) => {
  const { ctx, page } = await visitor(browser, { motion: "no-preference" });
  await page.goto("/welcome");
  const patrol = page.getByTestId("owl-patrol");
  await patrol.locator(".patrol-stage").evaluate((e) => e.scrollIntoView({ block: "center" }));
  // She starts by herself, walks, and frames the first fault.
  await expect(patrol.locator('.patrol-owl img.on[data-pose^="walk_"]')).toHaveCount(1);
  await expect(patrol.getByTestId("patrol-mark")).toBeVisible();
  const title = await patrol.locator("h3").textContent();
  const f = snap.findings.find((x: SnapFinding) => x.text.en.title === title);
  const spot = f.evidence.spot;
  const ratio = await patrol.evaluate((el) => {
    const p = el.querySelector(".patrol-picture")!.getBoundingClientRect(), o = el.querySelector(".patrol-owl")!.getBoundingClientRect();
    return { owlInside: o.right > p.left && o.left < p.right, left: (el.querySelector(".patrol-mark") as HTMLElement).style.left };
  });
  expect(ratio.owlInside).toBe(true);
  expect(parseFloat(ratio.left)).toBeCloseTo(spot.x * 100, 1);
  // Stepping by hand stops the automatic walk.
  await page.getByTestId("patrol-next").click();
  await expect(patrol.locator("h3")).not.toHaveText(title!);
  await expect(page.getByTestId("patrol-play")).toContainText("Let her walk");
  await ctx.close();
});

test("with reduced motion the owl waits, and each fault opens by keyboard", async ({ browser }) => {
  const { ctx, page } = await visitor(browser);
  await page.goto("/welcome");
  const card = page.getByTestId("patrol-card");
  const seen = new Set([await card.locator("h3").textContent()]);
  await page.getByTestId("patrol-next").focus();
  while (await page.getByTestId("patrol-next").isEnabled()) {
    await page.keyboard.press("Enter");
    seen.add(await card.locator("h3").textContent());
  }
  expect(seen.size).toBe(snap.findings.filter((f: SnapFinding) => f.kind !== "egress_blocked").length);
  await expect(page.locator('.patrol-owl img.on[data-pose^="walk_"]')).toHaveCount(0);
  await ctx.close();
});

test("price and legal pages are public, honest about their status, and accessible", async ({ browser }) => {
  for (const width of [390, 1280]) {
    const { ctx, page } = await visitor(browser, { width });
    await page.goto("/pricing");
    await expect(page.getByTestId("plan-starter")).toContainText("$19");
    await expect(page.getByText("test mode", { exact: false }).first()).toBeVisible();
    await axe(page, `pricing ${width}`);
    for (const doc of ["terms", "privacy", "refunds"]) {
      await page.goto(`/${doc}`);
      await expect(page.getByTestId("legal-draft")).toBeVisible();
      await axe(page, `${doc} ${width}`);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    }
    await ctx.close();
  }
});

test("signed in, the landing offers the command center", async ({ page }) => {
  await page.goto("/welcome");
  await expect(page.getByTestId("lp-open")).toBeVisible();
  await page.getByTestId("lp-open").click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByTestId("nav-overview")).toBeVisible();
});
