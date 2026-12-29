import { expect, test } from "@playwright/test";

test("pages run only their own scripts and tell the browser to stay on HTTPS", async ({ page, request }) => {
  const broken: string[] = [];
  page.on("console", (m) => { if (/Content.Security.Policy|hydrat/i.test(m.text())) broken.push(m.text()); });
  const nonces = new Set<string>();
  for (const path of ["/welcome", "/login", "/pricing", "/terms", "/", "/runs", "/runs/new", "/monitoring", "/settings"]) {
    const csp = (await page.goto(path))!.headers()["content-security-policy"] ?? "";
    expect(csp, path).not.toMatch(/script-src[^;]*unsafe/);
    nonces.add(csp.match(/'nonce-([^']+)'/)![1]);
    await page.waitForLoadState("networkidle");
  }
  expect(nonces.size).toBe(9); // a new number for every page view
  expect(broken).toEqual([]);

  // A script that got into the page must not run.
  await page.evaluate(() => {
    const div = document.createElement("div");
    div.innerHTML = '<img src="/missing.png" onerror="window.stolen = 1">';
    document.body.append(div);
  });
  await expect.poll(() => broken.length).toBeGreaterThan(0);
  expect(await page.evaluate(() => (window as unknown as { stolen?: number }).stolen)).toBeUndefined();

  const secure = await request.get("/login", { headers: { "x-forwarded-proto": "https" } });
  expect(secure.headers()["strict-transport-security"]).toContain("max-age=31536000");
  expect((await request.get("/login")).headers()["strict-transport-security"]).toBeUndefined();
});
