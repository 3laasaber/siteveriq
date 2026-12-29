import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { CSRF, SHOP, register, setPrefs, uniqueEmail } from "./helpers";

test("security assessment on phones: only with proof, can be stopped, says what it tried", async ({ browser }, info) => {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  try {
    await page.goto("/login");
    await register(page.request, uniqueEmail("sec"), "Sec Org", "Mona Admin");
    await page.goto("/assessment");
    await expect(page.getByTestId("sec-none")).toBeVisible();
    const d = await (await page.request.post("/api/domains", { headers: CSRF, data: { domain: `${SHOP}/` } })).json();
    await page.request.post(`${SHOP}/__fixture/verification`, { data: d.instructions.http.body });
    await page.request.post(`/api/domains/${d.id}/verify`, { headers: CSRF, data: { method: "http" } });
    await page.reload();

    await page.getByLabel("I may test the security of this site.").check();
    await page.getByTestId("sec-start").click();
    await page.getByTestId("sec-stop").click();
    await expect(page.getByTestId("sec-result").first()).toHaveAttribute("data-reason", "by_person");

    await page.getByLabel("I may test the security of this site.").check();
    await page.getByTestId("sec-start").click();
    await expect(page.getByTestId("sec-running")).toBeVisible();
    const done = page.getByTestId("sec-result").first();
    await expect(done).toHaveAttribute("data-status", "finished", { timeout: 90_000 });
    await expect(done.getByTestId("sec-test")).toHaveCount(8);
    await expect(done.locator('[data-testid="sec-test"][data-state="not_finished"]')).toHaveCount(0);

    for (const lang of ["en", "ar"] as const) {
      await setPrefs(page, { lang });
      await page.goto("/assessment");
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      await expect(done).toBeVisible();
      await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
      const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
      // names what is too wide, so that a failure says where to look
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth ? [] : [document.documentElement.scrollWidth, innerWidth,
        ...[...document.querySelectorAll("body *")].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.right > innerWidth + 0.5 || r.left < -0.5); })
          .slice(0, 6).map((e) => `${e.tagName}.${e.className} ${Math.round(e.getBoundingClientRect().left)}..${Math.round(e.getBoundingClientRect().right)}`)])).toEqual([]);
      expect(await page.locator("main").innerText()).not.toMatch(/sec\.\w+/);
      await page.screenshot({ path: info.outputPath(`assessment-${lang}.png`), fullPage: true });
    }
  } finally {
    await page.request.post(`${SHOP}/__fixture/verification`, { data: "" });
    await ctx.close();
  }
});
