import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { CSRF, register, uniqueEmail, SHOP_ORIGIN } from "./helpers";

const SHOP = SHOP_ORIGIN;

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

/** A fresh organization (the trial includes one monitored domain) with the local fixture verified over HTTP. */
async function verifiedOrg(browser: Browser) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  await page.goto("/login");
  await register(page.request, uniqueEmail("monitor"), "Monitor Org", "Mona Admin");
  const d = await (await page.request.post("/api/domains", { headers: CSRF, data: { domain: `${SHOP}/` } })).json();
  await page.request.post(`${SHOP}/__fixture/verification`, { data: d.instructions.http.body });
  const v = await page.request.post(`/api/domains/${d.id}/verify`, { headers: CSRF, data: { method: "http" } });
  expect((await v.json()).status).toBe("verified");
  await page.request.post(`${SHOP}/__fixture/verification`, { data: "" });
  return { ctx, page };
}

async function shop(page: Page, body: { status?: number | null; headers?: Record<string, string> }) {
  await page.request.post(`${SHOP}/__fixture/monitoring`, { data: { status: null, headers: {}, ...body } });
}

test("monitor a verified domain: hardening approval, verification by check, outage and recovery", async ({ browser }) => {
  const { ctx, page } = await verifiedOrg(browser);
  try {
    await page.goto("/monitoring");
    await expect(page.getByTestId("passive-note")).toContainText("Nothing is scanned or attacked");
    await expect(page.getByTestId("monitor-quota")).toHaveText("0 / 1");
    await expect(page.getByTestId("no-monitors")).toBeVisible();
    await axe(page, "monitoring empty");
    await page.getByTestId("monitor-interval").selectOption("15");
    await page.getByTestId("add-monitor").click();
    const row = page.getByTestId("monitor");
    await expect(row.getByTestId("monitor-status")).toHaveAttribute("data-status", "up");
    await expect(page.getByTestId("monitor-quota")).toHaveText("1 / 1");
    await expect(page.getByText("Your plan's limit is reached.")).toBeVisible();
    await axe(page, "monitoring list");

    // The overview's Services card reports what is really connected (it appears once a run exists).
    const run = await page.request.post("/api/runs", {
      headers: CSRF,
      data: { target_url: `${SHOP}/`, max_steps: 2, max_seconds: 60, authorization_confirmed: true },
    });
    expect(run.status(), await run.text()).toBe(201);
    await page.goto("/");
    await expect(page.getByTestId("svc-defense")).toHaveAttribute("data-ok", "true");
    await expect(page.getByTestId("svc-defense")).toContainText("Passive checks on 1 of 1 allowed domains.");
    await expect(page.getByTestId("svc-payments")).toContainText("Sandbox payments only.");
    await expect(page.getByTestId("svc-ai")).toHaveAttribute("data-ok", "false");
    await page.goto("/monitoring");

    await row.getByTestId("monitor-link").click();
    await expect(page).toHaveURL(/\/monitoring\/[0-9a-f]{32}$/);
    await expect(page.getByTestId("monitor-status")).toHaveAttribute("data-status", "up");
    await expect(page.getByTestId("mon-http")).toHaveText("200");
    await expect(page.getByTestId("no-alerts")).toBeVisible();
    await expect(page.getByTestId("rec")).toHaveCount(4);
    await axe(page, "monitor detail");

    // Approve the CSP proposal with a note; the decision is recorded with who and when.
    const csp = page.getByTestId("rec").filter({ hasText: "Add a Content Security Policy" });
    await csp.getByPlaceholder("Note (optional)").fill("Report-only first");
    await csp.getByTestId("rec-approve").click();
    await expect(csp).toHaveAttribute("data-status", "approved");
    await csp.getByText("Decision record").click();
    await expect(csp.getByTestId("rec-event").last()).toContainText("Approved");
    await expect(csp.getByTestId("rec-event").last()).toContainText("Mona Admin");
    await expect(csp.getByTestId("rec-event").last()).toContainText("Report-only first");

    // The site applies the change itself; only a check can confirm it.
    await shop(page, { headers: { "Content-Security-Policy-Report-Only": "default-src 'self'" } });
    await page.waitForTimeout(1100); // manual-check cooldown in the test environment
    await page.getByTestId("check-now").click();
    await expect(csp).toHaveAttribute("data-status", "verified");
    await expect(csp.getByTestId("rec-event").last()).toContainText("Confirmed by check");

    // Outage: a critical alert opens, then closes when the site recovers.
    await shop(page, { status: 503 });
    await page.waitForTimeout(1100);
    await page.getByTestId("check-now").click();
    await expect(page.getByTestId("monitor-status")).toHaveAttribute("data-status", "down");
    await expect(page.getByTestId("open-alert")).toHaveAttribute("data-key", "down");
    await expect(page.getByTestId("open-alert")).toContainText("HTTP 503");
    await axe(page, "monitor down");
    await shop(page, {});
    await page.waitForTimeout(1100);
    await page.getByTestId("check-now").click();
    await expect(page.getByTestId("monitor-status")).toHaveAttribute("data-status", "up");
    await expect(page.getByTestId("no-alerts")).toBeVisible();
    // Undoing the header regresses the proposal; it is not silently left "verified".
    await expect(csp).toHaveAttribute("data-status", "proposed");
    await expect(page.getByTestId("check-row").first()).toHaveAttribute("data-status", "up");

    await page.getByTestId("lang-toggle").click();
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.getByTestId("monitor-status")).toHaveText("يعمل");
    await axe(page, "monitor detail ar");
    await page.getByTestId("lang-toggle").click();

    page.once("dialog", (dlg) => dlg.accept());
    await page.getByTestId("delete-monitor").click();
    await expect(page).toHaveURL(/\/monitoring$/);
    await expect(page.getByTestId("no-monitors")).toBeVisible();
  } finally {
    await shop(page, {});
    await ctx.close();
  }
});

test("phones: four primary destinations and the rest under More", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByTestId("nav-monitoring")).toBeVisible();
  await expect(page.getByTestId("nav-billing")).toBeHidden();
  await page.getByTestId("nav-more").click();
  await expect(page.getByTestId("nav-more")).toHaveAttribute("aria-expanded", "true");
  await axe(page, "more sheet");
  await page.getByTestId("more-billing").click();
  await expect(page).toHaveURL(/\/billing$/);
  await expect(page.getByTestId("more-sheet")).toHaveCount(0);
  await expect(page.getByTestId("nav-more")).toHaveAttribute("data-active", "true");
  await page.getByTestId("nav-more").click();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("more-sheet")).toHaveCount(0);
});
