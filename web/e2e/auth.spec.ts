import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { CSRF, PASSWORD, uniqueEmail, SHOP_ORIGIN } from "./helpers";

const SHOP = `${SHOP_ORIGIN}/`;

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

/** A fresh browser with no session: what a stranger, or a member of another organization, starts with. */
async function anonymous(browser: Browser) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  return { ctx, page: await ctx.newPage() };
}

async function signUpThroughUi(page: Page, email: string, org: string) {
  await page.goto("/register");
  await page.getByLabel("Your name").fill("Second Tenant");
  await page.getByLabel("Organization name").fill(org);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("org-name")).toHaveText(org);
}

test("signed-out visitors are sent to sign in, and come back after signing in", async ({ browser }) => {
  const { ctx, page } = await anonymous(browser);
  await page.goto("/runs");
  await expect(page).toHaveURL(/\/login\?next=%2Fruns$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sign in");
  await axe(page, "login");

  // The API refuses too, not just the UI.
  expect((await page.request.get("/api/runs")).status()).toBe(401);

  await page.goto("/register");
  await axe(page, "register");
  const email = uniqueEmail("tenant-a");
  await signUpThroughUi(page, email, "Acme QA");
  await expect(page).toHaveURL(/\/$/);

  await page.getByTestId("sign-out").click();
  await expect(page).toHaveURL(/\/login/);
  expect((await page.request.get("/api/auth/me")).status()).toBe(401);

  // Wrong password: one generic, announced error.
  await page.goto("/login?next=%2Fruns");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("not the password");
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-error")).toBeFocused();
  await expect(page.getByTestId("auth-error")).toContainText("Email or password is incorrect");

  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page).toHaveURL(/\/runs$/);

  // Arabic sign-in page is accessible too.
  await page.getByTestId("sign-out").click();
  await page.getByTestId("lang-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await axe(page, "login ar");
  await ctx.close();
});

test("another organization cannot see, open, cancel or download this workspace's runs", async ({ browser, request }) => {
  // A run in the suite's workspace (kept running so cancellation can be tried).
  const created = await request.post("/api/runs", {
    headers: CSRF,
    data: { target_url: SHOP + "slow?s=60", max_steps: 5, max_seconds: 120, authorization_confirmed: true },
  });
  expect(created.status()).toBe(201);
  const runId: string = (await created.json()).id;

  const { ctx, page } = await anonymous(browser);
  await signUpThroughUi(page, uniqueEmail("tenant-b"), "Other Org");

  await page.goto(`/runs/${runId}`);
  await expect(page.getByTestId("run-error")).toHaveText("Run not found.");
  await page.goto("/runs");
  await expect(page.locator(`a[href="/runs/${runId}"]`)).toHaveCount(0);

  for (const path of [`/api/runs/${runId}`, `/api/runs/${runId}/report.json`, `/api/runs/${runId}/report.html`]) {
    expect((await page.request.get(path)).status(), path).toBe(404);
  }
  expect((await page.request.post(`/api/runs/${runId}/cancel`, { headers: CSRF })).status()).toBe(404);
  const overview = await (await page.request.get("/api/overview")).json();
  expect(overview.totals.runs).toBe(0);

  // The owner still sees it and can cancel it.
  expect((await request.get(`/api/runs/${runId}`)).status()).toBe(200);
  expect((await request.post(`/api/runs/${runId}/cancel`, { headers: CSRF })).status()).toBe(200);
  await ctx.close();
});

test("preferences are stored on the account and follow the user to a new browser", async ({ browser }) => {
  const email = uniqueEmail("prefs");
  const first = await anonymous(browser);
  await signUpThroughUi(first.page, email, "Prefs Org");
  await first.page.goto("/settings");
  await first.page.getByRole("radio", { name: "Enterprise" }).check();
  await first.page.getByTestId("appearance-oled").check();
  await expect
    .poll(async () => (await (await first.page.request.get("/api/me/prefs")).json()).prefs)
    .toMatchObject({ palette: "enterprise", appearance: "oled" });
  await first.ctx.close();

  // A different browser: nothing on the device, everything from the account.
  const second = await anonymous(browser);
  await second.page.goto("/login");
  await second.page.getByLabel("Email").fill(email);
  await second.page.getByLabel("Password").fill(PASSWORD);
  await second.page.getByTestId("auth-submit").click();
  await expect(second.page.getByTestId("org-name")).toHaveText("Prefs Org");
  await expect(second.page.locator("html")).toHaveAttribute("data-palette", "enterprise");
  await expect(second.page.locator("html")).toHaveAttribute("data-appearance", "oled");

  // Owners manage branding used in shared reports; the server validates it.
  await second.page.goto("/settings");
  await expect(second.page.getByTestId("account-role")).toHaveText("Owner");
  await second.page.getByLabel("Report footer").fill("Prepared for Prefs Org");
  await second.page.getByTestId("white-label").check();
  await second.page.getByTestId("branding-save").click();
  await expect(second.page.getByTestId("branding-status")).toHaveText("Saved.");
  const org = await (await second.page.request.get("/api/org")).json();
  expect(org).toMatchObject({ report_footer: "Prepared for Prefs Org", white_label: true });
  await axe(second.page, "settings with account");
  await second.ctx.close();
});
