import { spawn, type ChildProcess } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { CSRF, register, setPrefs, SHOP, uniqueEmail } from "./helpers";

// The program on a customer's server as the customer meets it: the steps on the website, the real program started with the file and
// the code that are shown there, its first look, a header that gets lost, and the end of the connection.

const backend = path.join(__dirname, "../../backend");
let running: ChildProcess | null = null;

async function clean(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
}

test.afterAll(() => {
  running?.kill("SIGTERM");
});

test("a server is connected step by step, reports a lost header, and is disconnected", async ({ browser }) => {
  test.setTimeout(300_000);
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  const site = (headers: Record<string, string>) => page.request.post(`${SHOP}/__fixture/monitoring`, { data: { status: null, headers } });
  try {
    await register(page.request, uniqueEmail("server"), "Server Org", "Sara Admin");
    const d = await (await page.request.post("/api/domains", { headers: CSRF, data: { domain: `${SHOP}/` } })).json();
    await page.request.post(`${SHOP}/__fixture/verification`, { data: d.instructions.http.body });
    await page.request.post(`/api/domains/${d.id}/verify`, { headers: CSRF, data: { method: "http" } });
    await page.request.post(`${SHOP}/__fixture/verification`, { data: "" });
    await site({ "x-content-type-options": "nosniff" });

    await page.goto("/monitoring");
    await expect(page.getByTestId("servers")).toContainText("No program is connected yet.");
    await page.getByTestId("connect-server").click();
    await page.getByLabel("Look, tell and suggest").check();
    await expect(page.getByTestId("srv-file")).toContainText("IRONEYE_MODE=propose");
    await page.getByTestId("srv-get-code").click();
    const code = (await page.getByTestId("srv-code").textContent())!;
    expect(code).toMatch(/^[A-Z2-9]{4}-[A-Z2-9]{4}$/);
    await clean(page);

    // The same program as in the container. The shop has no https, so its address is the only line that differs from the file.
    const file = Object.fromEntries((await page.getByTestId("srv-file").textContent())!.split("\n").map((l) => l.split(/=(.*)/s).slice(0, 2)));
    const env = { ...process.env, ...file, IRONEYE_SITE: `${SHOP}/`, IRONEYE_STATE: mkdtempSync(path.join(tmpdir(), "ironeye-connector-")) };
    const start = (what: string) => spawn(process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python"), ["-u", "-m", "siteveriq.connector", what], { cwd: backend, env });
    const join = start("enrol");
    let said = "";
    join.stdout.on("data", (x) => (said += x));
    join.stderr.on("data", (x) => (said += x));
    join.stdin.end(`${code}\n`);
    expect(await new Promise((ok) => join.on("close", ok)), said).toBe(0);
    running = start("run");

    const arrived = page.getByTestId("srv-arrived");
    await expect(arrived.locator('[data-key="site"] [data-value="well"]')).toBeVisible({ timeout: 30_000 });
    await arrived.getByRole("link").click();
    await expect(page.getByTestId("srv-monitor")).toHaveAttribute("data-value", "running");
    await expect(page.getByTestId("srv-provider")).toHaveAttribute("data-value", "none");
    await expect(page.locator("main")).toContainText("does not mean that the site is protected");
    await expect(page.getByTestId("srv-mode")).toContainText("Looks, tells and suggests");
    await expect(page.getByTestId("srv-may")).toContainText("Nothing");
    await expect(page.getByTestId("srv-last")).not.toContainText("Not known");
    await expect(page.getByTestId("srv-next")).not.toContainText("Not known");

    await page.getByLabel("Look every (seconds)").fill("30");
    await page.getByLabel("Tell a problem after this many looks").fill("2");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Saved. The program takes it over")).toBeVisible();
    await site({});
    await expect(page.getByTestId("srv-offer")).toContainText("x-content-type-options: nosniff", { timeout: 180_000 });
    await expect(page.getByTestId("srv-offer")).toContainText("may not change anything");
    await expect(page.getByTestId("srv-approve")).toHaveCount(0);
    await expect(page.getByTestId("srv-event").first()).toHaveAttribute("data-kind", "opened");
    await clean(page);

    await setPrefs(page, { lang: "ar", appearance: "dark" });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await expect(page.locator("main")).toContainText("عمل البرنامج لا يعني أن الموقع محمي");
    await clean(page);
    await page.screenshot({ path: test.info().outputPath("server-ar.png"), fullPage: true });
    await page.goto("/monitoring/server");
    await expect(page.locator("main")).toContainText("ضعه على خادمك");
    await clean(page);
    await page.screenshot({ path: test.info().outputPath("setup-ar.png"), fullPage: true });

    await page.goto("/monitoring");
    await page.getByTestId("server").getByRole("link").click();
    await page.getByTestId("srv-remove").click();
    await page.getByTestId("srv-remove-yes").click();
    await expect(page.getByTestId("servers")).toContainText("لا يوجد برنامج متصل بعد");
    expect(await new Promise((ok) => (running!.exitCode === null ? running!.on("close", ok) : ok(running!.exitCode)))).toBe(0);
  } finally {
    await site({});
    await ctx.close();
  }
});
