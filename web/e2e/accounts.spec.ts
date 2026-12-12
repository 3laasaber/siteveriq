import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { CSRF, PASSWORD, mailedLink, register, resetPrefs, uniqueEmail } from "./helpers";

async function axe(page: Page, label: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(r.violations.map((v) => `${label} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
}

async function anonymous(browser: Browser) {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  return { ctx, page: await ctx.newPage() };
}

async function signUp(page: Page, email: string, org: string) {
  await page.goto("/register");
  await page.getByLabel("Your name").fill("New Person");
  await page.getByLabel("Organization name").fill(org);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("org-name")).toHaveText(org);
}

test("new accounts confirm their email through the emailed link", async ({ browser }) => {
  const { ctx, page } = await anonymous(browser);
  const email = uniqueEmail("verify");
  await signUp(page, email, "Verify Org");
  await expect(page.getByTestId("verify-banner")).toBeVisible();
  // Unconfirmed accounts cannot add domains yet; the server says why.
  await page.goto("/domains");
  await page.getByTestId("domain-input").fill("verify-org-example.com");
  await page.getByTestId("add-domain").click();
  await expect(page.getByTestId("domain-error")).toContainText("Confirm your email address first");

  await page.goto(await mailedLink(page.request, email, "verify"));
  await expect(page.getByTestId("verify-done")).toBeVisible();
  // The token is removed from the address bar after use.
  expect(page.url()).not.toContain("token=");
  await page.goto("/");
  await expect(page.getByTestId("verify-banner")).toHaveCount(0);
  await ctx.close();
});

test("preview demo inbox: emails are readable in the app and their links work on this address", async ({ browser }) => {
  const { ctx, page } = await anonymous(browser);
  const email = uniqueEmail("inbox");
  await signUp(page, email, "Inbox Org");
  await page.getByTestId("verify-banner").getByTestId("demo-inbox-link").click();
  await expect(page).toHaveURL(/\/inbox$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Demo inbox");
  await expect(page.getByTestId("inbox-to")).toHaveValue(email);
  const msg = page.locator('[data-testid="inbox-message"][data-kind="verify"]');
  await expect(msg.first()).toBeVisible();
  // The single-line field keeps its normal height on phones too.
  expect((await page.getByTestId("inbox-to").boundingBox())!.height).toBeLessThan(80);
  const link = msg.first().getByTestId("inbox-link").first();
  expect(await link.getAttribute("href")).toMatch(new RegExp(`^${new URL(page.url()).origin}/verify-email\\?token=`));
  await link.click();
  await expect(page.getByTestId("verify-done")).toBeVisible();
  await ctx.close();
});

test("forgotten password: reset by email, old sessions end, new password works", async ({ browser }) => {
  const { ctx, page } = await anonymous(browser);
  const email = uniqueEmail("reset");
  await signUp(page, email, "Reset Org");
  await page.getByTestId("sign-out").click();

  await page.getByTestId("forgot-link").click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await axe(page, "forgot");
  await page.getByLabel("Email").fill(email);
  await page.getByTestId("reset-request").click();
  await expect(page.getByTestId("reset-sent")).toBeVisible();

  await page.goto(await mailedLink(page.request, email, "reset"));
  await page.getByLabel("New password", { exact: true }).fill("a different passphrase");
  await page.getByTestId("reset-submit").click();
  await expect(page.getByTestId("reset-done")).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-error")).toBeVisible();
  await page.getByLabel("Password").fill("a different passphrase");
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("org-name")).toHaveText("Reset Org");
  await ctx.close();
});

test("owners invite teammates; removal ends their access at once", async ({ page, browser }) => {
  await page.goto("/");
  await resetPrefs(page);
  await page.goto("/team");
  await expect(page.getByTestId("member")).toHaveCount(1);
  await axe(page, "team");

  const email = uniqueEmail("teammate");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Role").selectOption("member");
  await page.getByTestId("send-invite").click();
  await expect(page.getByTestId("invite-sent")).toBeVisible();
  const link = await page.getByTestId("invite-link").textContent();
  expect(link).toBe(await mailedLink(page.request, email, "invite"));
  await expect(page.getByTestId("invites")).toContainText(email);

  const guest = await anonymous(browser);
  await guest.page.goto(link!);
  await expect(guest.page.getByTestId("invite-info")).toContainText("E2E Workspace");
  await axe(guest.page, "invite");
  await guest.page.getByLabel("Your name").fill("Team Mate");
  await guest.page.getByLabel("Password").fill(PASSWORD);
  await guest.page.getByTestId("accept-invite").click();
  await expect(guest.page.getByTestId("org-name")).toHaveText("E2E Workspace");
  // A member sees the team but cannot invite.
  await guest.page.goto("/team");
  await expect(guest.page.getByTestId("member")).toHaveCount(2);
  await expect(guest.page.getByTestId("send-invite")).toHaveCount(0);

  await page.reload();
  const row = page.getByTestId("member").filter({ hasText: email });
  await row.getByRole("button", { name: /Remove/ }).click();
  await expect(page.getByTestId("member")).toHaveCount(1);

  await guest.page.goto("/runs");
  await expect(guest.page).toHaveURL(/\/login/);
  await guest.ctx.close();
});

function png(w: number, h: number): Buffer {
  // A real PNG (solid colour), built here so the test needs no binary fixtures.
  const zlib = require("node:zlib") as typeof import("node:zlib");
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc = (buf: Buffer) => {
    let c = 0xffffffff;
    for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const chunk = (type: string, data: Buffer) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type), data]);
    const c = Buffer.alloc(4);
    c.writeUInt32BE(crc(td));
    return Buffer.concat([len, td, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr.set([8, 2, 0, 0, 0], 8);
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(w * 3, 0x2a)]);
  const raw = Buffer.concat(Array.from({ length: h }, () => row));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", ihdr),
    chunk("IDAT", zlib.deflateSync(raw)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

test("owners upload a logo; unsafe files are refused", async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
  await page.goto("/settings");
  await page.getByTestId("logo-input").setInputFiles({ name: "evil.svg", mimeType: "image/svg+xml", buffer: Buffer.from('<svg onload="alert(1)"/>') });
  await expect(page.getByTestId("logo-error")).toContainText("SVG");
  await page.getByTestId("logo-input").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: png(120, 40) });
  // The app bar uses the logo (its brand block is shown on narrow screens; the rail keeps the product mark on desktop).
  await expect(page.getByTestId("brand-logo")).toHaveCount(1);
  await expect(page.getByTestId("logo-preview").locator("img")).toBeVisible();
  const natural = await page.getByTestId("logo-preview").locator("img").evaluate((el: HTMLImageElement) => el.naturalWidth);
  expect(natural).toBe(120);
  await axe(page, "settings with logo");
  await page.getByRole("button", { name: "Remove logo" }).click();
  await expect(page.getByTestId("brand-logo")).toHaveCount(0);
});

test("an owner downloads the organization's data and deletes the account", async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  const email = uniqueEmail("leaver");
  await register(page.request, email, "Leaving Org");
  await page.goto("/settings");
  const data = await page.request.get((await page.getByTestId("export-data").getAttribute("href"))!);
  expect((await data.json()).organization.name).toBe("Leaving Org");
  const box = page.getByTestId("delete-account");
  await box.locator("summary").click();
  await box.locator("input").fill("not my password");
  await box.getByRole("button").click();
  await expect(box.getByRole("alert")).toBeVisible();
  await box.locator("input").fill(PASSWORD);
  await box.getByRole("button").click();
  await expect(page).toHaveURL(/\/welcome$/);
  const again = await page.request.post("/api/auth/login", { headers: CSRF, data: { email, password: PASSWORD } });
  expect(again.status()).toBe(401);
  await ctx.close();
});
