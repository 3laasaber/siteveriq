import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { resetPrefs } from "./helpers";

test("AI provider card: no key in the test environment, a free check says so, nothing secret is shown", async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
  await page.goto("/settings");
  const card = page.getByTestId("ai-card");
  await expect(card.getByTestId("ai-state")).toHaveText("Not configured");
  await expect(card.getByTestId("ai-key-source")).toHaveText("Not set");
  await expect(card.getByTestId("ai-missing")).toContainText("SITEVERIQ_AI_PROVIDER");
  await expect(card).toContainText("API keys are never entered or stored here");
  await expect(card.locator("input")).toHaveCount(0); // there is no field to paste a key into
  await card.getByTestId("ai-check").click();
  await expect(card.getByTestId("ai-check-result")).toContainText("Not configured on the server.");
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
  const r = await new AxeBuilder({ page }).include("[data-testid=ai-card]").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => v.id)).toEqual([]);
  await page.getByTestId("lang-toggle").click();
  await expect(card.getByTestId("ai-state")).toHaveText("غير مُعد");
  await resetPrefs(page);
});
