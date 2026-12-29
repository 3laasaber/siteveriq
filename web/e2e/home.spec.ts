import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { completedFixtureRun, resetPrefs, setPrefs, SHOP } from "./helpers";

test("home answers how the site is doing, and a problem opens on its own scan", async ({ page }) => {
  const id = await completedFixtureRun(page.request);
  const run = await (await page.request.get(`/api/runs/${id}`)).json();
  const problems = run.findings.filter((f: { severity: string }) => f.severity !== "info");
  await page.goto("/");
  await resetPrefs(page);
  await page.reload();
  await expect(page.getByTestId("home-score")).toContainText(`${run.score}/ 100`);
  await expect(page.getByTestId("overview")).toContainText(`${problems.length} problems found`);
  // The dashboard counts the same problems for the same site.
  const { sites } = await (await page.request.get("/api/dashboard")).json();
  expect(sites.find((s: { run_id: string }) => s.run_id === id).open).toBe(problems.length);

  const first = page.getByTestId("fix-list").getByRole("link").nth(1);
  const title = await first.innerText();
  await first.click();
  await expect(page).toHaveURL(new RegExp(`/runs/${id}\\?problem=`));
  await expect(page.locator("li.finding").filter({ hasText: title }).first().locator("details").first()).toHaveAttribute("open", "");
});

test("an address typed at home without https:// reaches the new scan; phone, Arabic, axe", async ({ page }) => {
  await completedFixtureRun(page.request);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await setPrefs(page, { lang: "ar" });
  for (const url of ["/", "/runs"]) {
    await page.goto(url);
    await expect(page.locator(".scans li").first()).toContainText(new URL(SHOP).host);
    await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze()).violations.map((v) => v.id)).toEqual([]);
  }
  await page.goto("/");
  await page.getByTestId("start-scan").getByRole("textbox").fill("shop.example");
  await page.getByTestId("start-scan").getByRole("button").click();
  await expect(page.locator("#target_url")).toHaveValue("https://shop.example");
  await resetPrefs(page);
});
