import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { CSRF, SHOP, register, uniqueEmail } from "./helpers";

test("load test on phones: runs in growing groups, can be stopped, shows what was measured", async ({ browser }, info) => {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  try {
    await page.goto("/login");
    await register(page.request, uniqueEmail("load"), "Load Org", "Mona Admin");
    await page.goto("/load");
    await expect(page.getByText("Prove that you control a domain first.")).toBeVisible();
    const d = await (await page.request.post("/api/domains", { headers: CSRF, data: { domain: `${SHOP}/` } })).json();
    await page.request.post(`${SHOP}/__fixture/verification`, { data: d.instructions.http.body });
    await page.request.post(`/api/domains/${d.id}/verify`, { headers: CSRF, data: { method: "http" } });
    await page.reload();

    await page.getByLabel("Visitors at the same time").fill("4");
    await page.getByLabel("Duration in seconds").fill("60");
    await page.getByLabel(/I may put load/).check();
    await page.getByTestId("load-start").click();
    await expect(page.getByTestId("load-running")).toBeVisible();
    await expect(page.getByTestId("load-stage").first()).toBeVisible();
    await page.getByTestId("load-stop").click();
    await expect(page.getByTestId("load-result").first()).toHaveAttribute("data-reason", "by_person");

    await page.getByLabel("Visitors at the same time").fill("4");
    await page.getByLabel("Duration in seconds").fill("20");
    await page.getByLabel(/I may put load/).check();
    await page.getByTestId("load-start").click();
    const done = page.getByTestId("load-result").first();
    await expect(done).toHaveAttribute("data-status", "finished", { timeout: 60_000 });
    await expect(done.getByTestId("load-stage")).toHaveCount(3); // 1, 2 and 4 visitors
    await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: info.outputPath("load.png"), fullPage: true });
  } finally {
    await page.request.post(`${SHOP}/__fixture/verification`, { data: "" });
    await ctx.close();
  }
});

test("the server page is for operators only", async ({ page }) => {
  await page.goto("/machine");
  await expect(page.locator("main").getByRole("alert")).toHaveText("This page is for the operators of this server.");
  const other = await page.context().browser()!.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width: 390, height: 844 } });
  const ops = await other.newPage();
  await ops.goto("/login");
  await register(ops.request, "operator@e2e.test", "Operators", "Op");
  await ops.goto("/machine");
  await expect(ops.getByTestId("machine")).toContainText("GB");
  // Entrance animations fade content in; measure contrast on the final frame.
  await ops.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const r = await new AxeBuilder({ page: ops }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => `${n.target.join(" ")} (${n.any[0]?.message ?? ""})`).join(" | ")}`)).toEqual([]);
  await other.close();
});
