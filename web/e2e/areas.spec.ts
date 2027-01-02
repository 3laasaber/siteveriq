import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { completedFixtureRun, resetPrefs, setPrefs } from "./helpers";

// The report by areas on the page of a real scan of the local shop: what was measured, what was not and why, and connecting numbers.

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

async function clean(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
}

test("the report shows 16 areas, says what is unknown, opens the problems, and takes numbers for the next scan", async ({ page }) => {
  const id = await completedFixtureRun(page.request);
  const report = await (await page.request.get(`/api/runs/${id}/report`)).json();
  await page.goto(`/runs/${id}`);
  await expect(page.getByTestId("areas").locator(".area")).toHaveCount(16);
  if (report.overall.score === null) await expect(page.getByTestId("withheld")).toBeVisible();
  else await expect(page.getByTestId("score")).toContainText(String(report.overall.score));

  const nav = page.getByTestId("area-navigation");
  await nav.locator("summary").click();
  await expect(nav.locator('[data-result="failed"]').first()).toContainText("Problem:");
  await nav.getByRole("button", { name: "Show the problems" }).click();
  // The worst problem of this area is the one that opens, not just the first of the list.
  const wanted = report.areas.find((a: { id: string }) => a.id === "navigation").findings[0];
  await expect(page.locator(`#finding-${wanted} details`).first()).toHaveAttribute("open", "");
  await expect(page.locator(`#finding-${wanted}`)).toBeInViewport();

  // Of everything that was found: how much was used and how it ended. Every row adds up.
  const tried = page.getByTestId("tried");
  await tried.locator("summary").first().click();
  for (const row of report.tried.rows) {
    expect(Object.values(row.results as Record<string, number>).reduce((a, b) => a + b, 0)).toBe(row.total);
    await expect(tried.locator(`tr[data-group="${row.group}"] td`).first()).toHaveText(row.total.toLocaleString("en"));
  }
  expect(report.tried.rows.map((r: { group: string }) => r.group)).toEqual(expect.arrayContaining(["pages", "links", "forms"]));

  // Nothing is connected, so nothing is claimed.
  const db = page.getByTestId("area-database");
  await expect(db).toHaveAttribute("data-state", "connect");
  await db.locator("summary").first().click();
  await db.getByTestId("connect-database").locator("summary").click();
  await db.getByLabel("Disk full (%)").fill("140");
  await db.getByRole("button", { name: "Save for the next scan" }).click();
  await expect(db.getByRole("status")).toContainText("Not saved");
  await db.getByLabel("Disk full (%)").fill("40");
  await db.getByRole("button", { name: "Save for the next scan" }).click();
  await expect(db.getByRole("status")).toContainText("Saved");
  await clean(page);

  await setPrefs(page, { lang: "ar", appearance: "dark" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/runs/${id}`);
  const areas = page.getByTestId("areas");
  await expect(areas).toContainText("التنقل والأخطاء");
  await page.getByTestId("tried").locator("summary").first().click();
  await expect(page.getByTestId("tried")).toContainText("ما وُجد وكيف انتهى");
  await page.getByTestId("area-security").locator("summary").click();
  await expect(page.getByTestId("area-security")).toContainText("لا يوجد اتصال مشفر في هذا العنوان لفحصه");
  await clean(page);

  const host = new URL((await (await page.request.get(`/api/runs/${id}`)).json()).target_url).hostname;
  expect((await page.request.delete(`/api/sites/${host}/sources/database`, { headers: { "X-Requested-With": "siteveriq" } })).ok()).toBe(true);
});
