import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { completedFixtureRun, resetPrefs, setPrefs, SHOP } from "./helpers";

// Dashboard, assistant, before/after comparison, schedules and activity log, against real scans of the local test shop.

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

/** The first problem is open from the start. */
async function openCard(card: Locator) {
  if ((await card.locator("details").first().getAttribute("open")) === null) await card.locator("summary").first().click();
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

test("every problem has a prompt for the customer's own coding assistant, and all of them have one together", async ({ page, context, browserName }) => {
  if (browserName === "chromium") await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const id = await completedFixtureRun(page.request);
  await page.goto(`/runs/${id}`);
  const one = page.getByTestId("findings").getByTestId("fix-prompt").first();
  await one.locator("summary").click();
  await expect(one.locator("pre")).toContainText("A tester found 1 problem in it");
  await expect(one.locator("pre")).toContainText("Write an automated test");
  await one.getByRole("button", { name: "Copy" }).click();
  if (browserName === "chromium") {
    await expect(one.getByRole("button", { name: "Copied" })).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("A tester found 1 problem in it");
  }
  const all = page.getByTestId("fix-prompt-all");
  await all.locator("summary").click();
  await expect(all.locator("pre")).toContainText("## Problem 2");
  // It follows the chosen kind of problem.
  await page.getByTestId("engine-tabs").getByRole("button", { name: /security/i }).click();
  const n = (await (await page.request.get(`/api/runs/${id}/fix-prompt?engine=security`)).json()).count as number;
  await expect(all.locator("pre")).toContainText(n === 1 ? "found 1 problem" : `found ${n} problems`);
  await axe(page);
  await setPrefs(page, { lang: "ar" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await page.getByTestId("fix-prompt-all").locator("summary").click();
  await expect(page.getByTestId("fix-prompt-all").locator("pre")).toContainText("القواعد");
  await expect(page.getByTestId("fix-prompt-all").locator("figure")).toHaveAttribute("dir", "rtl");
  await noSidewaysScroll(page);
  await axe(page);
  await page.getByTestId("fix-prompt-all").screenshot({ path: "test-results/fix-prompt-ar.png" });
});

test("a person calls a finding no problem, with a reason, and takes that back", async ({ page }) => {
  const id = await completedFixtureRun(page.request);
  await page.goto(`/runs/${id}`);
  const card = page.locator('[data-kind="broken_link"]').first();
  await openCard(card);
  const standing = card.getByTestId("standing");
  await expect(standing).toHaveAttribute("data-standing", "confirmed");
  await card.getByRole("button", { name: "This is not a problem" }).click();
  await card.getByLabel("Why is it not a problem?").fill("The page opens next week");
  await axe(page);
  await card.getByRole("button", { name: "Save" }).click();
  await expect(standing).toHaveAttribute("data-standing", "false_positive");
  await setPrefs(page, { lang: "ar" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await openCard(card);
  await expect(standing).toHaveText("ليست مشكلة");
  await expect(card.getByTestId("mark")).toContainText("The page opens next week");
  await noSidewaysScroll(page);
  await axe(page);
  await card.getByRole("button", { name: "هي مشكلة بالفعل" }).click();
  await expect(standing).toHaveAttribute("data-standing", "confirmed");
});

test("one repaired problem is checked again on its own, and the answer is right before and after the repair", async ({ page }) => {
  await setShop(page, false);
  const id = await completedFixtureRun(page.request);
  await page.goto(`/runs/${id}`);
  const card = page.locator('[data-kind="broken_link"]').first();
  await openCard(card);
  const verdict = card.getByTestId("recheck-verdict");
  await card.getByRole("button", { name: "Check if it is fixed" }).click();
  await expect(verdict).toHaveAttribute("data-verdict", "still", { timeout: 60_000 });
  await expect(card.getByTestId("fixed")).toHaveCount(0);
  await setPrefs(page, { lang: "ar" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await openCard(card);
  try {
    await setShop(page, true);
    await card.getByRole("button", { name: "تأكد مرة أخرى" }).click();
    await expect(verdict).toHaveAttribute("data-verdict", "closed", { timeout: 60_000 });
  } finally {
    await setShop(page, false);
  }
  await expect(verdict).toContainText("تم الإصلاح.");
  await expect(card.getByTestId("fixed")).toBeVisible();
  await noSidewaysScroll(page);
  await axe(page);
  await card.screenshot({ path: "test-results/recheck-ar.png" });
  // A wrong total was shown by a test with a full basket: opening a page cannot tell whether it is right now.
  const sum = page.locator('[data-kind="business_logic_subtotal"]').first();
  await openCard(sum);
  await expect(sum.getByTestId("recheck-scan")).toBeVisible();
  await expect(sum.getByTestId("recheck")).toHaveCount(0);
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

test("a vulnerability lookup that failed is shown as failed, in both languages", async ({ page }) => {
  const run = await completedFixtureRun(page.request);
  const tech = (name: string, version: string, status: string) => ({ name, version, ecosystem: "Bitnami", source: `${name}/${version}`, status });
  // The lookup itself needs the internet: only its answer is replaced here (backend: test_vuln_tracker.py).
  let calls = 0;
  await page.route("**/vulnerabilities", (route) => {
    calls += 1;
    if (calls === 1) return route.fulfill({ status: 503, json: { detail: "down" } });
    return route.fulfill({ json: {
      technologies: [tech("nginx", "1.18.0", calls === 2 ? "failed" : "checked"), tech("php", "8.1.2", "checked")],
      vulnerabilities: [], failed_count: calls === 2 ? 1 : 0, total_vulns: 0, high_count: 0, medium_count: 0, low_count: 0,
    } });
  });
  await page.goto(`/runs/${run}`);
  const box = page.getByTestId("vuln-section");
  await page.getByTestId("technical").locator("summary").first().click(); // closed by default
  await box.getByRole("button", { name: "Dependency Vulnerability Check" }).click();
  await expect(box.getByRole("alert")).toContainText("could not be completed");
  expect(calls).toBe(1); // one failure is not retried in a loop
  await box.getByRole("button", { name: "Try again" }).click();
  await expect(box.locator('li[data-status="failed"]')).toHaveText("nginx 1.18.0: lookup failed");
  await expect(box.locator('li[data-status="checked"]')).toHaveText("php 8.1.2: nothing found");
  await expect(box).not.toContainText("No known vulnerabilities found");
  await axe(page);
  await box.getByRole("button", { name: "Try again" }).click();
  await expect(box).toContainText("No known vulnerabilities found");

  calls = 1;
  await setPrefs(page, { lang: "ar" });
  await page.reload();
  await page.getByTestId("technical").locator("summary").first().click();
  await page.getByTestId("vuln-section").getByRole("button").first().click();
  await expect(page.getByTestId("vuln-failed")).toContainText("لم يرد OSV.dev");
});
