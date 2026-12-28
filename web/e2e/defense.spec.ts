import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { CSRF, SHOP, register, uniqueEmail } from "./helpers";

const EDGE = `http://localhost:${process.env.SITEVERIQ_E2E_EDGE_PORT ?? 8300}`;
const TOKEN = "stand-in-token-for-local-tests-0001"; // labs/edge.py, not a secret

test("auto defense on phones: connect, approve, apply, see it from outside, take it back", async ({ browser }, info) => {
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] }, viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  const outside = async () => (await page.request.get(EDGE, { headers: { "cache-control": "no-cache" } })).headers()["x-content-type-options"];
  try {
    await page.goto("/login");
    await register(page.request, uniqueEmail("defense"), "Defense Org", "Mona Admin");
    const d = await (await page.request.post("/api/domains", { headers: CSRF, data: { domain: "localhost" } })).json();
    await page.request.post(`${SHOP}/__fixture/verification`, { data: d.instructions.http.body });
    const ok = await (await page.request.post(`/api/domains/${d.id}/verify`, { headers: CSRF, data: { method: "http" } })).json();
    expect(ok.status, JSON.stringify(ok)).toBe("verified");
    const m = await (await page.request.post("/api/monitors", { headers: CSRF, data: { domain: "localhost", interval_min: 1440 } })).json();
    await page.goto(`/monitoring/${m.monitor.id}`);
    const box = page.getByTestId("auto-defense");
    const nosniff = box.locator('[data-testid="def-measure"][data-key="nosniff"]');
    await expect(nosniff).toHaveAttribute("data-state", "possible");
    await expect(nosniff.getByRole("checkbox")).toBeDisabled(); // nothing without a connection

    await box.getByLabel("Cloudflare API token").fill("wrong-token-wrong-token");
    await box.getByRole("button", { name: "Connect Cloudflare" }).click();
    await expect(page.getByTestId("def-error")).toContainText("refused this token");
    await box.getByLabel("Cloudflare API token").fill(TOKEN);
    await box.getByRole("button", { name: "Connect Cloudflare" }).click();
    await expect(page.getByTestId("def-connected")).toContainText("localhost");

    expect(await outside()).toBeUndefined();
    await nosniff.getByRole("checkbox").check();
    await expect(page.getByTestId("def-apply")).toBeDisabled(); // a person approves the exact change first
    await page.getByTestId("def-approve").check();
    await page.getByTestId("def-apply").click();
    const change = page.getByTestId("def-change").first();
    await expect(change).toHaveAttribute("data-status", "active");
    await expect(change).toContainText("x-content-type-options: nosniff");
    expect(await outside()).toBe("nosniff");

    await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
    const r = await new AxeBuilder({ page }).include('[data-testid="auto-defense"]').withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await box.screenshot({ path: info.outputPath("defense.png") });

    page.on("dialog", (x) => x.accept());
    await page.getByTestId("def-rollback").click();
    await expect(change).toHaveAttribute("data-status", "rolled_back");
    expect(await outside()).toBeUndefined();
  } finally {
    await page.request.post(`${SHOP}/__fixture/verification`, { data: "" });
    await ctx.close();
  }
});
