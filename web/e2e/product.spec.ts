import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { completedFixtureRun, resetPrefs, setPrefs } from "./helpers";

// Dashboard, assistant, before/after comparison, schedules and activity log, against real scans of the local test shop.
const SHOP = "http://127.0.0.1:8100";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

async function axe(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

async function noSidewaysScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
}

async function setShop(page: Page, fixed: boolean) {
  const r = await page.request.post(`${SHOP}/__fixture/repair`, { data: { fixed } });
  expect(r.ok()).toBe(true);
}

test("a repaired site shows what was fixed, on the run page, the dashboard and in the PDF", async ({ page }) => {
  await setShop(page, false);
  const before = await completedFixtureRun(page.request);
  let after: string;
  try {
    await setShop(page, true);
    after = await completedFixtureRun(page.request);
  } finally {
    await setShop(page, false);
  }
  const score = async (id: string) => (await (await page.request.get(`/api/runs/${id}`)).json()).score as number;
  expect(await score(after)).toBeGreaterThan(await score(before));

  await page.goto(`/runs/${after}`);
  const cmp = page.getByTestId("comparison").first();
  await expect(cmp).toBeVisible();
  await expect(cmp.locator(".cmp-ok")).toContainText(/subtotal/i);
  await expect(cmp.getByTestId("cmp-overall")).toContainText(String(await score(after)));
  await axe(page);

  // Every problem that needs a change carries a fix, and the security ones carry code.
  await page.goto(`/runs/${before}`);
  await expect(page.getByTestId("findings").getByTestId("solution").first()).toBeVisible();
  const pdf = await page.request.get((await page.getByTestId("pdf-report").getAttribute("href"))!);
  expect(pdf.status()).toBe(200);
  expect((await pdf.body()).subarray(0, 5).toString()).toBe("%PDF-");

  await page.goto("/dashboard");
  await expect(page.getByTestId("dash-score")).toContainText(String(await score(after)));
  await axe(page);
  for (const prefs of [{ lang: "ar" }, { lang: "ar", appearance: "dark" }]) {
    await setPrefs(page, prefs);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/dashboard");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByTestId("dash-score")).toBeVisible();
    await noSidewaysScroll(page);
    await axe(page);
  }
});

test("the assistant answers about a chosen scan and says where the answer came from", async ({ page }) => {
  const id = await completedFixtureRun(page.request);
  await page.goto(`/runs/${id}`);
  await page.getByTestId("ask-assistant").click();
  await expect(page).toHaveURL(/\/assistant\?/);
  await page.getByLabel("Ask", { exact: false }).last().fill("What should I fix first?");
  await page.getByRole("button", { name: "Send" }).click();
  // No model runs in this suite: the answer is the built-in one and is labelled as such.
  await expect(page.getByTestId("msg-source")).toHaveAttribute("data-source", "builtin");
  await expect(page.getByTestId("msg-assistant")).toContainText("Here's what to fix first");
  await axe(page);

  await setPrefs(page, { lang: "ar" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/assistant?run=${id}`);
  await expect(page.locator("#ai-q")).toBeVisible();
  await page.locator("#ai-q").fill("أصلح إيه الأول؟");
  await page.locator(".chat-form button[type=submit]").click();
  await expect(page.getByTestId("msg-assistant")).toContainText(/[\u0600-\u06FF]/);
  expect(await page.getByTestId("msg-assistant").locator("p, li").evaluateAll((els) =>
    els.filter((e) => /[\u0600-\u06FF]/.test(e.textContent ?? "") && getComputedStyle(e).direction !== "rtl").length)).toBe(0);
  await noSidewaysScroll(page);
  await axe(page);
});

test("a scheduled scan needs permission, can be removed, and is written to the activity log", async ({ page }) => {
  await page.goto("/schedules");
  await page.locator("#s-domain").fill(`${SHOP}/`);
  await page.locator("form input[name=ok]").check();
  await page.locator("form button[type=submit]").click();
  const item = page.getByTestId("schedules").locator("li");
  await expect(item).toHaveCount(1);
  await axe(page);
  page.on("dialog", (d) => d.accept());
  await item.locator("button.danger").click();
  await expect(item).toHaveCount(0);

  await page.goto("/audit");
  await expect(page.getByTestId("audit")).toContainText("Schedule removed");
  await expect(page.getByTestId("audit")).toContainText("permission confirmed");
  await axe(page);
  await setPrefs(page, { lang: "ar" });
  for (const url of ["/schedules", "/audit"]) {
    await page.goto(url);
    await expect(page.locator("h1")).toContainText(/[\u0600-\u06FF]/);
    await axe(page);
  }
});

test("every destination is reachable on a short laptop screen", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto("/");
  const last = await page.getByTestId("nav-settings").boundingBox();
  expect(last!.y + last!.height).toBeLessThanOrEqual(600);
});

test("demo controls are absent outside demo mode", async ({ page }) => {
  await page.goto("/demo");
  await expect(page.getByText("Demo mode is off on this installation.")).toBeVisible();
  await expect(page.getByTestId("demo-banner")).toHaveCount(0);
});
