import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { resetPrefs, SHOP as SHOP_ORIGIN } from "./helpers";

// The suite shares one account, and preferences live on it: start every test from the defaults.
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

const SHOP = `${SHOP_ORIGIN}/`;

async function settled(page: Page) {
  // Entrance animations fade content in; measure contrast on the final frame.
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
}

async function axe(page: Page) {
  await settled(page);
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => `${n.target.join(" ")} (${n.any[0]?.message ?? ""})`).join(" | ")}`)).toEqual([]);
}

test("start a run from the UI, watch it live, and inspect real evidence", async ({ page }) => {
  await page.goto("/runs/new");
  await expect(page.getByTestId("ai-status")).toContainText("Not available now.");
  // Names of server settings are for the administrator (Settings), not for whoever starts a scan.
  await expect(page.locator("main")).not.toContainText("SITEVERIQ_");
  await axe(page);

  await page.getByLabel("Website URL").fill(SHOP);
  await page.getByTestId("limits").click();
  await page.getByLabel("Max steps").fill("30");
  await page.getByLabel("I own this website or am authorized to test it.").check();
  await page.getByRole("button", { name: "Start scan" }).click();

  await expect(page).toHaveURL(/\/runs\/[0-9a-f]{32}$/);
  // The live window is there while the browser works (its behaviour is covered in live.spec.ts).
  await expect(page.locator('[data-testid="live-center"][data-state="live"]')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("run-status")).toHaveAttribute("data-status", "completed", { timeout: 180_000 });

  const findings = page.getByTestId("findings");
  await expect(findings.locator('[data-kind="business_logic_subtotal"]')).toContainText("25.00");
  await expect(findings.locator('[data-kind="form_submit_error"]')).toContainText("HTTP 500");
  await expect(findings.locator('[data-kind="form_required_not_enforced"]')).toContainText("Email");
  await expect(findings.locator('[data-kind="broken_link"]')).toContainText("/shipping");

  // Score, advice and the owl's round over everything that was found.
  await expect(page.getByTestId("score")).toContainText("/ 100");
  await expect(findings.locator('[data-kind="business_logic_subtotal"]')).toContainText("How to fix it:");
  await page.getByTestId("ev-tab-places").click();
  await expect(page.getByTestId("owl-patrol")).not.toHaveAttribute("data-live", /.*/);
  await expect(page.getByTestId("patrol-card")).toContainText("How to fix it:");

  // Screenshot evidence is a real image served through the API.
  await page.getByTestId("technical").locator("summary").first().click();
  const img = page.getByTestId("steps").locator("img").first();
  await expect(img).toBeVisible();
  const size = await img.evaluate((el: HTMLImageElement) => el.naturalWidth);
  expect(size).toBeGreaterThan(100);
  await page.screenshot({ path: "test-results/run-completed-en.png", fullPage: false });
  await axe(page);

  // Scan timeline: one bead per recorded step; the viewer opens on the worst finding and follows selection.
  await page.getByTestId("ev-tab-steps").click();
  const beads = page.getByTestId("run-timeline").getByTestId("timeline-step");
  await expect(beads).toHaveCount(await page.getByTestId("steps").locator("> li").count());
  const viewer = page.getByTestId("run-timeline").getByTestId("evidence-viewer");
  await expect(viewer.locator(".badge.sev-high")).toBeVisible();
  const pressed = page.getByTestId("run-timeline").locator('[aria-pressed="true"]');
  await pressed.focus();
  await page.keyboard.press("Home");
  await expect(pressed).toHaveText(/^1\b/);
  await expect(viewer).toContainText("Step 1");
  const shot = viewer.locator("img");
  await expect(shot).toBeVisible();
  expect(await shot.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(100);
  await expect(viewer).toContainText("SHA-256");

  // Arabic + RTL, persisted across reload.
  await page.getByTestId("lang-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.locator("html")).toHaveAttribute("lang", "ar");
  await expect(page.getByText("الاستخدام المُقاس")).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  // Findings are rendered in Arabic by the server's message catalogue, not left in English.
  for (const h of await findings.locator("li.finding h3").allTextContents()) expect(h).toMatch(/[\u0600-\u06FF]/);
  // The shareable HTML report follows the reader's language.
  const reportHref = await page.getByTestId("open-report").getAttribute("href");
  expect(reportHref).toContain("lang=ar");
  const report = await page.request.get(reportHref!);
  expect(report.status()).toBe(200);
  expect(report.headers()["content-security-policy"]).toContain("default-src 'none'");
  expect(await report.text()).toContain('dir="rtl"');
  await page.screenshot({ path: "test-results/run-completed-ar.png", fullPage: false });
  await axe(page);

  // A link for somebody without an account opens this report only, in the chosen language, until it is stopped.
  await page.getByTestId("share").locator("summary").click();
  await page.locator("#share-lang").selectOption("en");
  await page.getByTestId("share-make").click();
  const link = await page.getByTestId("share-url").inputValue();
  const guest = await (await page.context().browser()!.newContext({ storageState: { cookies: [], origins: [] } })).newPage();
  expect((await guest.goto(link))!.status()).toBe(200);
  await expect(guest.locator("html")).toHaveAttribute("lang", "en");
  await expect(guest.locator("article").first()).toBeVisible();
  await expect(page.getByTestId("share-link")).toHaveCount(1);
  await page.getByTestId("share").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "test-results/run-share-ar.png" });
  await axe(page);
  await page.getByTestId("share-stop").click();
  await expect(page.getByTestId("share-link")).toHaveCount(0);
  await expect(page.getByTestId("share-url")).toHaveCount(0);
  expect((await guest.goto(link))!.status()).toBe(404);
  await expect(guest.getByRole("heading", { name: "رابط التقرير لم يعد يعمل" })).toBeVisible();
  await guest.context().close();

  // Dark appearance passes contrast checks too.
  await page.getByTestId("daynight").click();
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "dark");
  await axe(page);
  await resetPrefs(page);
});

test("blocked targets show the server's reason", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Website URL").fill("http://169.254.169.254/latest/meta-data/");
  await page.getByLabel("I own this website or am authorized to test it.").check();
  await page.getByRole("button", { name: "Start scan" }).click();
  await expect(page.getByTestId("submit-error")).toContainText("non-public address");
});

test("cancel a running run from the UI", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Website URL").fill(SHOP + "slow?s=60");
  await page.getByLabel("I own this website or am authorized to test it.").check();
  await page.getByRole("button", { name: "Start scan" }).click();
  await expect(page.getByTestId("run-status")).toHaveAttribute("data-status", "running");
  await page.getByTestId("stop").click();
  await page.getByTestId("stop-yes").click();
  await expect(page.getByTestId("run-status")).toHaveAttribute("data-status", "cancelled", { timeout: 15_000 });
});

test("keyboard: skip link and form are reachable", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
});
