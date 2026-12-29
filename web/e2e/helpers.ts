import { expect, type APIRequestContext, type Page } from "@playwright/test";
import path from "node:path";

/** Signed-in browser state written by auth.setup.ts and used by every other test. */
export const AUTH_FILE = path.join(__dirname, "../test-results/.auth/user.json");
/** The local synthetic shop every spec scans (see playwright.config.ts for the port). */
export const SHOP = `http://127.0.0.1:${process.env.SITEVERIQ_E2E_SHOP_PORT ?? 8100}`;
/** Unsafe API calls must carry this header (CSRF defence; see backend api.py). */
export const CSRF = { "X-Requested-With": "siteveriq" };
export const PASSWORD = "correct horse battery";

export function uniqueEmail(tag: string) {
  return `${tag}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.test`;
}

/**
 * Creates an account through the API. Call it before the first page of the context is opened: an open /login page that
 * hears of the new session goes to / by itself, and WebKit then reports the test's next goto() as interrupted.
 */
export async function register(request: APIRequestContext, email: string, org: string, name = "E2E Tester") {
  const r = await request.post("/api/auth/register", {
    headers: CSRF,
    data: { email, password: PASSWORD, display_name: name, org_name: org },
  });
  expect(r.status(), await r.text()).toBe(201);
  const me = await r.json();
  // Confirm the address through the real emailed link (local outbox).
  const v = await request.post("/api/auth/verify-email", { headers: CSRF, data: { token: await mailedToken(request, email, "verify") } });
  expect(v.status(), await v.text()).toBe(200);
  return me;
}

/** The newest emailed link of a kind for an address, from the local outbox (enabled only for tests/demo). */
export async function mailedLink(request: APIRequestContext, email: string, kind: "verify" | "reset" | "invite") {
  let link: string | undefined;
  await expect
    .poll(async () => {
      const r = await request.get(`/api/dev/outbox?to=${encodeURIComponent(email)}`);
      const msgs = (await r.json()).messages as { kind: string; body: string }[];
      link = msgs.find((m) => m.kind === kind)?.body.match(/https?:\/\/\S+token=\S+/)?.[0];
      return link ?? "";
    })
    .not.toBe("");
  return link!;
}

export async function mailedToken(request: APIRequestContext, email: string, kind: "verify" | "reset" | "invite") {
  return decodeURIComponent(new URL(await mailedLink(request, email, kind)).searchParams.get("token")!);
}

/**
 * Preferences now live on the account: set them on the server (what a signed-in page adopts on load)
 * and on this device, so the next navigation renders with them.
 */
export async function setPrefs(page: Page, prefs: Record<string, unknown>) {
  const r = await page.request.put("/api/me/prefs", { headers: CSRF, data: prefs });
  expect(r.status(), await r.text()).toBe(200);
  await page.evaluate((p) => {
    localStorage.setItem("sv-prefs-v1", JSON.stringify(p));
    localStorage.removeItem("sv-prefs-pending");
  }, prefs);
}

/** Back to defaults on the account and the device. */
export async function resetPrefs(page: Page) {
  const r = await page.request.put("/api/me/prefs", { headers: CSRF, data: {} });
  expect(r.status()).toBe(200);
  await page.evaluate(() => localStorage.clear());
}

/** Start a run on the local synthetic shop and wait for it to finish. */
export async function completedFixtureRun(request: APIRequestContext) {
  const r = await request.post("/api/runs", {
    headers: CSRF,
    data: { target_url: `${SHOP}/`, max_steps: 30, max_seconds: 180, authorization_confirmed: true },
  });
  expect(r.status(), await r.text()).toBe(201);
  const runId: string = (await r.json()).id;
  for (let i = 0; i < 240; i++) {
    const d = await (await request.get(`/api/runs/${runId}`)).json();
    if (d.status === "completed") return runId;
    expect(["queued", "running"]).toContain(d.status);
    await new Promise((res) => setTimeout(res, 500));
  }
  throw new Error("fixture run did not complete");
}
