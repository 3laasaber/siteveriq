import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Route } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { completedFixtureRun, register, resetPrefs, setPrefs, uniqueEmail } from "./helpers";

/**
 * Fixes and features ported from the alternative IronEye branches (PR #14, then PR #16) onto the owl version:
 * phone layout of the sign-in pages, two preference-sync races, the preview's live demo and the command palette.
 */

const dataDir = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "../test-results/siteveriq-data");

async function visitor(browser: Browser, width = 1280, height = 860) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width, height } });
  return { ctx, page: await ctx.newPage() };
}

/** A new signed-in user in a fresh browser context, so preference tests never touch the shared account. */
async function freshUser(browser: Browser, tag: string) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  await register(ctx.request, uniqueEmail(tag), `${tag} org`);
  return { ctx, page: await ctx.newPage() };
}

for (const lang of ["en", "ar"] as const) {
  test(`sign-in and sign-up fit phones in ${lang === "ar" ? "Arabic" : "English"} (360, 390, 430 px)`, async ({ browser }) => {
    for (const width of [360, 390, 430]) {
      const { ctx, page } = await visitor(browser, width, 800);
      await page.goto("/login");
      await page.evaluate((l) => localStorage.setItem("sv-prefs-v1", JSON.stringify({ lang: l })), lang);
      for (const p of ["/login", "/register"]) {
        await page.goto(p);
        await expect(page.locator("form")).toBeVisible();
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `${lang} ${p} at ${width}px`).toBeLessThanOrEqual(0);
      }
      await ctx.close();
    }
  });
}

test("preferences: a save that finishes after a newer change does not mark that change as saved", async ({ browser }) => {
  const { ctx, page } = await freshUser(browser, "prefs-race");
  await page.goto("/settings");
  await expect(page.getByTestId("appearance-dark")).toBeVisible();
  await page.waitForLoadState("networkidle");

  const held: Route[] = [];
  await page.route("**/api/me/prefs", (route) => (route.request().method() === "PUT" ? held.push(route) : route.continue()));
  await page.getByTestId("appearance-dark").check();
  await expect.poll(() => held.length).toBe(1); // the first save is in flight
  await page.getByTestId("appearance-oled").check(); // a newer change
  await expect.poll(() => held.length).toBe(2); // its save is held too
  const pending = () => page.evaluate(() => localStorage.getItem("sv-prefs-pending"));

  const first = page.waitForResponse((r) => r.request() === held[0].request());
  await held[0].continue();
  await first;
  await page.waitForTimeout(300);
  // The older save landed, but the newer choice is not on the server yet: a reload must still keep it.
  expect(await pending()).toBe("1");

  const second = page.waitForResponse((r) => r.request() === held[1].request());
  await held[1].continue();
  await second;
  await expect.poll(pending).toBeNull();
  await page.unroute("**/api/me/prefs");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "oled");
  await ctx.close();
});

test("preferences: a partial or reordered server copy is adopted without being sent back", async ({ browser }) => {
  const { ctx, page } = await freshUser(browser, "prefs-echo");
  const puts: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "PUT" && r.url().endsWith("/api/me/prefs")) puts.push(r.postData() ?? "");
  });
  // Another device saved only some keys, in another order.
  // (Both session endpoints, so the test means the same thing whichever one the app reads.)
  await page.route(/\/api\/auth\/(me|session)$/, async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    (body.me ?? body).prefs = { motion: "system", lang: "ar" };
    await route.fulfill({ response: res, json: body });
  });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.waitForTimeout(1500); // longer than the save debounce
  expect(puts, "echoed the server copy back").toEqual([]);
  await ctx.close();
});

test("live demo: with the showcase on and a recorded synthetic run, the landing shows that run's verified evidence", async ({ browser, request }) => {
  const health = await (await request.get("/api/health")).json();
  expect(health.showcase, "the e2e API runs with SITEVERIQ_SHOWCASE=true").toBe(true);
  const marker = path.join(dataDir, "demo-seeded.json");

  // No recorded demo: the API says so (404) and the landing shows the committed export of a real run.
  fs.rmSync(marker, { force: true });
  expect((await request.get("/api/showcase")).status()).toBe(404);
  let v = await visitor(browser);
  await v.page.goto("/welcome");
  await v.page.waitForLoadState("networkidle"); // the live demo has been asked for and answered 404
  await expect(v.page.getByTestId("demo-provenance")).toContainText("deterministic planner");
  await expect(v.page.getByTestId("demo-provenance")).not.toHaveAttribute("data-live", "true");
  await v.ctx.close();

  const runId = await completedFixtureRun(request);
  fs.writeFileSync(marker, JSON.stringify({ run_id: runId, monitor_id: "" }));
  try {
    v = await visitor(browser, 390, 844);
    const anon = await v.ctx.request.get("/api/showcase");
    expect(anon.status()).toBe(200);
    const body = await anon.text();
    for (const leak of ["@", runId, "127.0.0.1"]) expect(body, leak).not.toContain(leak);
    const live = JSON.parse(body);
    expect(live.evidence.intact).toBe(live.evidence.screenshots);

    await v.page.goto("/welcome");
    const prov = v.page.getByTestId("demo-provenance");
    await expect(prov).toHaveAttribute("data-live", "true");
    await expect(prov).toContainText(`${live.evidence.intact}/${live.evidence.screenshots}`);
    await expect(v.page.getByTestId("demo-caught")).toHaveText(
      `${live.defects.filter((d: { found: boolean }) => d.found).length}/${live.defects.length}`,
    );
    // The full record sits in a closed panel on this landing page.
    await v.page.getByTestId("demo-details").locator("summary").click();
    await expect(prov).toBeVisible();
    const img = v.page.getByTestId("evidence-viewer").locator("img").first();
    await img.scrollIntoViewIfNeeded();
    await expect(img).toHaveAttribute("src", /^\/api\/showcase\/artifacts\/step-\d{3}\.jpg$/);
    await expect.poll(() => img.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth > 0)).toBe(true);
    await v.ctx.close();
  } finally {
    fs.rmSync(marker, { force: true });
  }
});

test("command palette: keyboard open, filter, navigate, actions, and focus returns on Escape", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await resetPrefs(page);
  await page.goto("/");
  await expect(page.getByTestId("cmd-open")).toBeVisible();
  await page.keyboard.press("Control+k");
  const dialog = page.getByTestId("cmd-dialog");
  await expect(dialog).toBeVisible();
  await expect(page.getByTestId("cmd-input")).toBeFocused();
  // Measure the palette as it rests, not halfway through its fade-in: mid-animation opacity lowers every contrast
  // ratio (WebKit ran axe before the animation had finished).
  await dialog.evaluate((el) => Promise.all((el.closest(".cmd-backdrop") ?? el).getAnimations({ subtree: true })
    .filter((a) => a.effect?.getTiming().iterations !== Infinity).map((a) => a.finished)));
  const r = await new AxeBuilder({ page }).include("[data-testid=cmd-dialog]")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const detail = r.violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(" ")} — ${n.failureSummary}`));
  expect(detail).toEqual([]);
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

  // Actions: switch to Arabic from the palette, then back.
  await page.keyboard.press("Control+k");
  await page.keyboard.type("Arabic");
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await resetPrefs(page);
});

test("signed-in pages fit a 360 px phone in Arabic (the team invite form used to overflow by 2 px)", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 844 });
  await page.goto("/");
  await setPrefs(page, { lang: "ar" });
  for (const p of ["/", "/runs", "/runs/new", "/monitoring", "/assistant", "/dashboard", "/domains", "/team", "/billing", "/schedules", "/assessment",
    "/audit", "/settings"]) {
    await page.goto(p);
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${p} at 360px`).toBeLessThanOrEqual(0);
  }
  await resetPrefs(page);
});
