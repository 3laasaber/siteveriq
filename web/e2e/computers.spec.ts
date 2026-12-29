import { spawn, type ChildProcess } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { resetPrefs, setPrefs, SHOP } from "./helpers";

// The local runner as a customer uses it: the real program, started from a terminal, paired through the website and
// connected to it over HTTP. The scan runs in that program's browser and is watched and controlled here.

const backend = path.join(__dirname, "../../backend");
const home = mkdtempSync(path.join(tmpdir(), "ironeye-runner-"));
let running: ChildProcess | null = null;

function runner(args: string[], answers = "") {
  const p = spawn(process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python"), ["-u", "-m", "siteveriq.companion", ...args], {
    cwd: backend, env: { ...process.env, IRONEYE_HOME: home, SITEVERIQ_AGENT_PROVIDER: "ollama", SITEVERIQ_OLLAMA_URL: "http://127.0.0.1:9" },
  });
  let out = "";
  p.stdout.on("data", (d) => (out += d));
  p.stderr.on("data", (d) => (out += d));
  p.stdin.end(answers);
  return { p, out: () => out, ended: new Promise<number | null>((ok) => p.on("close", ok)) };
}

async function axe(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running"));
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
}

test.afterAll(() => {
  running?.kill("SIGTERM");
});

test("a computer of the customer is paired, runs a scan that is controlled here, and is removed", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/settings");
  await resetPrefs(page);
  await page.reload();
  const card = page.getByTestId("computers");
  await card.getByTestId("add-computer").click();
  const code = (await card.locator(".pair-code").textContent())!;
  expect(code).toMatch(/^[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  await axe(page);

  const refused = runner(["pair", new URL(page.url()).origin, "--name", "Office laptop"], "n\n");
  expect(await refused.ended).toBe(1); // without consent nothing connects
  const paired = runner(["pair", new URL(page.url()).origin, "--name", "Office laptop"], `y\n${code}\n`);
  expect(await paired.ended, paired.out()).toBe(0);
  const opened = runner(["allow", SHOP]);
  expect(await opened.ended, opened.out()).toBe(0);
  const run = runner(["run"]);
  running = run.p;
  await expect(card.getByTestId("computer")).toContainText("Office laptop", { timeout: 20_000 });
  await expect(card.getByTestId("computer")).toContainText(new URL(SHOP).host, { timeout: 30_000 });
  await expect(card.getByTestId("pair-code")).toHaveCount(0); // the used code goes away by itself

  // It has no model that answers, and the form says so instead of offering one.
  await page.goto("/runs/new");
  await page.getByLabel("Where should it run?").selectOption({ label: "Office laptop" });
  await page.locator('input[name="planner"][value="agent"]').check();
  await expect(page.getByTestId("agent-modes").getByRole("radio").first()).toBeDisabled();
  await axe(page);
  await page.locator('input[name="planner"][value="heuristic"]').check();
  await page.locator("#target_url").fill(`${SHOP}/`);
  await page.locator("#authorization_confirmed").check();
  await page.locator(".start-button").click();
  await page.waitForURL(/\/runs\/[0-9a-f]{32}/);
  const id = page.url().split("/").pop()!;
  const state = async () => (await (await page.request.get(`/api/runs/${id}`)).json()) as { status: string; live?: { state: string } | null; steps: unknown[]; findings: { kind: string }[] };

  // Live pictures arrive while it runs, and the pause is confirmed by the other computer.
  await expect(page.getByTestId("stage-canvas")).toBeVisible({ timeout: 60_000 });
  await page.getByTestId("pause").click();
  await expect.poll(async () => (await state()).live?.state, { timeout: 40_000 }).toBe("paused");
  expect((await state()).status).toBe("running");
  await page.getByTestId("resume").click();
  await expect.poll(async () => (await state()).status, { timeout: 180_000 }).toBe("completed");
  const done = await state();
  expect(done.findings.map((f) => f.kind)).toContain("broken_link");
  expect(run.out()).toContain("completed");

  await page.goto("/settings");
  await setPrefs(page, { lang: "ar" });
  await page.reload();
  await expect(card).toContainText("أجهزتك");
  await axe(page);
  await card.getByRole("button", { name: "إزالة Office laptop" }).click();
  await card.getByRole("button", { name: "إزالة", exact: true }).click();
  await expect(card.getByTestId("computer")).toHaveCount(0);
  expect(await run.ended).toBe(1); // it is told, and stops by itself
  expect(run.out()).toContain("no longer knows this computer");
});
