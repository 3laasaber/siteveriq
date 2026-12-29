import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { resetPrefs } from "./helpers";

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

test("trial, sandbox purchase, decline and refund — all in test mode", async ({ page }) => {
  await page.goto("/billing");
  await expect(page.getByTestId("test-mode")).toContainText("It is not Stripe or any payment provider");
  await expect(page.getByTestId("plan-name")).toHaveText("Trial");
  await expect(page.getByTestId("offer-starter")).toContainText("$19.00");
  await expect(page.getByTestId("offer-starter").getByTestId("offer-cost")).toContainText("Estimated operating cost");
  await expect(page.getByTestId("offer-pro").getByTestId("offer-worst-case")).toContainText("Worst case allowed by the limits");
  await expect(page.getByTestId("offer-monitor_1").getByTestId("offer-covers")).toContainText("days of monitoring");
  const breakdown = page.getByTestId("offer-pro").getByTestId("offer-breakdown");
  await breakdown.getByText("Cost breakdown").click();
  await expect(breakdown).toContainText("Card processing fee");
  await expect(breakdown).toContainText("Monitoring checks");
  await axe(page, "billing");

  // A declined payment grants nothing.
  await page.getByTestId("buy-runs_25").click();
  await expect(page).toHaveURL(/\/billing\/checkout\?payment=pay_/);
  await expect(page.getByTestId("checkout-item")).toHaveText("25 extra scans");
  await axe(page, "checkout");
  await page.getByTestId("pay-decline").click();
  await expect(page).toHaveURL(/\/billing$/);
  await expect(page.getByTestId("credit-runs")).toHaveText("0");
  await expect(page.getByTestId("payment").first()).toHaveAttribute("data-status", "failed");

  // A successful sandbox payment adds the credits once.
  await page.getByTestId("buy-runs_25").click();
  await page.getByTestId("pay-succeed").click();
  await expect(page).toHaveURL(/\/billing$/);
  await expect(page.getByTestId("credit-runs")).toHaveText("25");
  const paid = page.getByTestId("payment").filter({ has: page.getByRole("button", { name: "Refund (test)" }) });
  await expect(paid).toHaveAttribute("data-status", "paid");

  await expect(paid.getByTestId("payment-provider")).toHaveText("Internal sandbox (not Stripe)");

  // Owners can refund the unused part; the credits are withdrawn.
  await paid.getByRole("button", { name: "Refund (test)" }).click();
  await expect(page.getByTestId("credit-runs")).toHaveText("0");
  await expect(page.getByTestId("payment").first()).toHaveAttribute("data-status", "refunded");
  await expect(page.getByTestId("payment").first()).toContainText("refunded $9.00");

  await page.getByTestId("lang-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByTestId("plan-name")).toHaveText("تجربة");
  await axe(page, "billing ar");
});
