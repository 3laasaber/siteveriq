import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { resetPrefs, SHOP_ORIGIN } from "./helpers";

const SHOP = SHOP_ORIGIN;

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

test("an unverified domain cannot be tested; the form points to verification", async ({ page }) => {
  await page.goto("/runs/new");
  await page.getByLabel("Website URL").fill("https://unverified-shop-example.com/");
  await page.getByLabel("I own this website or am authorized to test it.").check();
  await page.getByRole("button", { name: "Start run" }).click();
  await expect(page.getByTestId("submit-error")).toContainText("Verify that your organization owns unverified-shop-example.com");
  await page.getByTestId("go-domains").click();
  await expect(page).toHaveURL(/\/domains$/);
});

test("add a domain, see DNS and file instructions, and verify it over HTTP", async ({ page, request }) => {
  await page.goto("/domains");
  await page.getByTestId("domain-input").fill("pending-shop-example.com");
  await page.getByTestId("add-domain").click();
  const pending = page.getByTestId("domain").filter({ hasText: "pending-shop-example.com" });
  await expect(pending.getByTestId("domain-status")).toHaveText("Waiting for verification");
  await expect(pending.getByTestId("dns-name")).toHaveText("_siteveriq.pending-shop-example.com");
  await expect(pending.getByTestId("dns-value")).toContainText("siteveriq-verify=");
  await axe(page, "domains");

  // The local fixture publishes the token, then HTTP verification succeeds through the real check.
  await page.getByTestId("domain-input").fill(`${SHOP}/`);
  await page.getByTestId("add-domain").click();
  const local = page.getByTestId("domain").filter({ hasText: "127.0.0.1" });
  const token = await local.getByTestId("http-body").textContent();
  expect(token?.length).toBeGreaterThan(20);
  await request.post(`${SHOP}/__fixture/verification`, { data: token! });
  await local.getByTestId("verify-http").click();
  await expect(local).toHaveAttribute("data-status", "verified");
  await request.post(`${SHOP}/__fixture/verification`, { data: "" });

  // Arabic, right to left, still accessible.
  await page.getByTestId("lang-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(local.getByTestId("domain-status")).toHaveText("موثّق");
  await axe(page, "domains ar");

  await pending.getByRole("button", { name: /إزالة/ }).click();
  await expect(pending).toHaveCount(0);
});
