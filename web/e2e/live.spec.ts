import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { CSRF, SHOP, completedFixtureRun, resetPrefs, setPrefs } from "./helpers";

/** The live window against the real API, worker and browser. Only the last block feeds the page a scripted stream. */
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

async function startRun(page: Page, path = "/", max_steps = 30) {
  const r = await page.request.post("/api/runs", {
    headers: CSRF,
    data: { target_url: SHOP + path, max_steps, max_seconds: 180, authorization_confirmed: true },
  });
  expect(r.status(), await r.text()).toBe(201);
  return (await r.json()).id as string;
}
const detail = async (page: Page, id: string) => (await page.request.get(`/api/runs/${id}`)).json();
const cancel = (page: Page, id: string) => page.request.post(`/api/runs/${id}/cancel`, { headers: CSRF });
const center = (page: Page) => page.getByTestId("live-center");
const reaches = (page: Page, state: string) => expect(center(page)).toHaveAttribute("data-state", state, { timeout: 30_000 });

/** What is really painted on the canvas: how many different colours, and a fingerprint of the picture. */
const painted = (page: Page) =>
  page.getByTestId("stage-canvas").evaluate((el) => {
    const c = el as HTMLCanvasElement;
    if (!c.width) return { colours: 0, sum: 0 };
    const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    const seen = new Set<number>();
    let sum = 0;
    for (let i = 0; i < d.length; i += 4 * 7) {
      const v = (d[i] << 16) | (d[i + 1] << 8) | d[i + 2];
      if (d[i + 3]) seen.add(v);
      sum = (sum * 31 + v) >>> 0;
    }
    return { colours: seen.size, sum };
  });

async function axe(page: Page, name: string) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== "running" || a.effect?.getTiming().iterations === Infinity));
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${name} ${v.id}: ${v.nodes.map((n) => `${n.target.join(" ")} (${n.any[0]?.message ?? ""})`).join(" | ")}`)).toEqual([]);
}
const noOverflow = async (page: Page, name: string) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), name).toBeLessThanOrEqual(0);

test("live picture before the end, pause, take control, give back, then the recording", async ({ page }) => {
  const id = await startRun(page);
  await page.goto(`/runs/${id}`);
  await reaches(page, "live");
  await expect(page.getByTestId("live-badge")).toHaveText("Live");

  // Real pictures arrive while the scan is still running.
  await expect.poll(async () => (await painted(page)).colours, { timeout: 30_000 }).toBeGreaterThan(5);
  expect((await detail(page, id)).status).toBe("running");
  await expect(page.getByTestId("live-problems").locator("li").first()).toBeVisible({ timeout: 30_000 });

  // Pause: the browser reaches the pause, and no step is added.
  await page.getByTestId("pause").click();
  await reaches(page, "paused");
  const steps = (await detail(page, id)).steps.length;
  await page.waitForTimeout(4000);
  expect((await detail(page, id)).steps.length).toBe(steps);
  await expect(page.getByTestId("live-badge")).toHaveText("Paused");

  // Take control: a click on a link in the picture opens another page.
  await page.getByTestId("take-control").click();
  await reaches(page, "you");
  await expect(page.getByTestId("stage-banner")).toContainText("You are in control");
  await expect(page.getByTestId("stage-canvas")).toBeFocused();
  const before = await painted(page);
  const box = (await page.getByTestId("stage-canvas").boundingBox())!;
  // "Contact" or "About" in the shop's navigation, at its place in the 1280×800 page.
  await page.mouse.click(box.x + box.width * (330 / 1280), box.y + box.height * (47 / 800));
  await expect(page.getByTestId("stage-pointer")).toBeVisible();
  await expect.poll(async () => (await painted(page)).sum, { timeout: 15_000 }).not.toBe(before.sum);
  // Escape belongs to the page; only the button gives control back.
  await page.keyboard.press("Escape");
  await page.waitForTimeout(500);
  await reaches(page, "you");
  await page.getByTestId("give-back").click();
  await reaches(page, "live");

  // The result replaces the live view, and the same session plays as a recording.
  await expect(page.getByTestId("verdict")).toBeVisible({ timeout: 180_000 });
  await expect(page.getByTestId("live-badge")).toHaveCount(0);
  await page.locator("#evidence").scrollIntoViewIfNeeded();
  const player = page.getByTestId("player");
  await expect(player).toHaveAttribute("data-phase", "ready", { timeout: 30_000 });
  await expect(page.getByTestId("recording-badge")).toHaveText("Recording");
  await expect.poll(async () => (await painted(page)).colours).toBeGreaterThan(5);
  const at = () => page.getByTestId("rec-seek").evaluate((el: HTMLInputElement) => Number(el.value));
  const opened = await at();
  await page.getByTestId("rec-play").click();
  await expect.poll(at).toBeGreaterThan(opened + 1);
  await page.getByTestId("rec-play").click();
  await expect(player).not.toHaveAttribute("data-playing", /.*/);
  const still = await at();
  await page.waitForTimeout(700);
  expect(await at()).toBe(still);
  // From a problem to its moment.
  const card = page.locator('.finding[data-kind="form_submit_error"]');
  await card.locator("summary").first().click();
  await card.getByTestId("watch-moment").click();
  await expect.poll(at).not.toBe(still);
  await expect(page.getByTestId("rec-mark").first()).toBeAttached();
});

test("the live view is accessible in both languages and appearances, and fits a phone", async ({ page }) => {
  const id = await startRun(page);
  await page.goto(`/runs/${id}`);
  await reaches(page, "live");
  await expect.poll(async () => (await painted(page)).colours, { timeout: 30_000 }).toBeGreaterThan(5);
  await page.getByTestId("pause").click();
  await reaches(page, "paused");
  for (const lang of ["en", "ar"] as const) {
    for (const appearance of ["light", "dark"] as const) {
      await setPrefs(page, { lang, appearance });
      await page.reload();
      await reaches(page, "paused");
      await axe(page, `paused ${lang} ${appearance}`);
      // The browser window reads left to right in both languages.
      await expect(page.getByTestId("stage-address")).toHaveAttribute("dir", "ltr");
    }
  }
  for (const width of [360, 390, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await noOverflow(page, `paused ${width}`);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByTestId("take-control").click();
  await reaches(page, "you");
  await noOverflow(page, "control");
  await axe(page, "control ar dark phone");
  await expect(page.getByTestId("give-back")).toBeInViewport();
  await expect(page.getByTestId("person-text")).toBeVisible();

  // Stop asks once, then really stops.
  await page.getByTestId("stop").click();
  await page.getByTestId("stop-yes").click();
  await expect(page.getByTestId("run-status")).toHaveAttribute("data-status", "cancelled", { timeout: 30_000 });
  await noOverflow(page, "cancelled result");
  await axe(page, "cancelled ar dark phone");
});

test("text typed on a phone reaches the site", async ({ page }) => {
  const id = await startRun(page);
  await page.goto(`/runs/${id}`);
  await reaches(page, "live");
  await expect.poll(async () => (await painted(page)).colours, { timeout: 30_000 }).toBeGreaterThan(5);
  await page.getByTestId("take-control").click();
  await reaches(page, "you");
  // The scan waits, so every request for /contact from here on is made by the person.
  const contacts = async () => ((await (await page.request.get(`${SHOP}/__fixture/hits`)).json()).hits as string[]).filter((p) => p === "/contact").length;
  const start = await contacts();
  const canvas = page.getByTestId("stage-canvas");
  const box = (await canvas.boundingBox())!;
  await page.mouse.click(box.x + box.width * (400 / 1280), box.y + box.height * (46 / 800));
  await expect.poll(contacts).toBe(start + 1);
  await page.waitForTimeout(1000);
  // Past the five links of the navigation to the name, then the message. Both are required: the browser sends the
  // form only if the text really arrived in both fields.
  for (let i = 0; i < 6; i++) await canvas.press("Tab");
  for (const text of ["زائر تجريبي", "Test message"]) {
    await page.getByTestId("person-text").fill(text);
    await page.getByTestId("person-text").press("Enter");
    await expect(page.getByTestId("person-text")).toHaveValue("");
    await canvas.press("Tab");
  }
  await canvas.press("Enter");
  await expect.poll(contacts).toBe(start + 2);
  await cancel(page, id);
});

test("a second person sees that control is taken", async ({ page, browser }) => {
  const id = await startRun(page);
  await page.goto(`/runs/${id}`);
  await reaches(page, "live");
  await page.getByTestId("take-control").click();
  await reaches(page, "you");
  // The same account in another tab holds nothing itself.
  const other = await browser.newContext({ storageState: await page.context().storageState() });
  const second = await other.newPage();
  await second.goto(`/runs/${id}`);
  await expect(center(second)).toHaveAttribute("data-state", "other", { timeout: 30_000 });
  await expect(second.getByTestId("person-tools")).toHaveCount(0);
  await other.close();
  await cancel(page, id);
});

test("without the feed the page says disconnected, never live, and it recovers by itself", async ({ page }) => {
  const id = await startRun(page);
  await page.route("**/api/runs/*/live", (r) => r.abort());
  await page.goto(`/runs/${id}`);
  await reaches(page, "lost");
  await expect(page.getByTestId("live-badge")).toHaveText("Disconnected");
  await expect(page.getByTestId("pause")).toBeDisabled();
  await page.unroute("**/api/runs/*/live");
  await expect.poll(async () => center(page).getAttribute("data-state").catch(() => "over"), { timeout: 20_000 }).not.toBe("lost");
  await cancel(page, id);
});

/**
 * CONTRACT TEST, NOT A REAL SCAN. The `agent` planner needs a model, which this suite does not have, so the page is fed
 * events and a run in the exact shape of docs/live-contract.md. It proves the page reads the contract, not that an agent works.
 */
test.describe("agent planner, scripted from the contract", () => {
  const missions = [
    { id: "m1", title: "Buy a mug as a guest", why: "Sales depend on it", status: "running", result: "", page: "/" },
    { id: "m2", title: "Find a product by search", why: "Customers search first", status: "pending", result: "", page: "/" },
  ];
  const site = { type: "store", purpose: "A small shop that sells mugs" };
  const suspect = { id: "s1", title: "Total ignores the second mug", expected: "25.00", observed: "12.50", status: "suspected", severity: "high", reason: "" };

  test("plan, thinking, suspicion and a stalled feed", async ({ page }) => {
    const id = await completedFixtureRun(page.request);
    const real = await detail(page, id);
    await page.addInitScript(() => {
      const real = window.fetch;
      const w = window as unknown as { push: (e: object) => void; ping?: number };
      let out: ReadableStreamDefaultController<Uint8Array> | null = null;
      let seq = 0;
      w.push = (e) => out!.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({ at: Date.now() / 1000, seq: ++seq, ...e })}\n\n`));
      window.fetch = async (input, init) => {
        if (!String(input).endsWith("/live")) return real(input, init);
        if (out) return new Response(null, { status: 503 });
        const body = new ReadableStream<Uint8Array>({ start: (c) => void (out = c) });
        w.ping = window.setInterval(() => w.push({ type: "ping", quiet_s: 1 }), 1000);
        setTimeout(() => w.push({ type: "hello", state: "running" }));
        return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
      };
    });
    await page.route(`**/api/runs/${id}`, (r) => r.fulfill({ json: { ...real, status: "running", finished_at: null, planner: "agent", recording: false, live: { state: "running" }, steps: [], findings: [] } }));
    await page.goto(`/runs/${id}`);
    await reaches(page, "live");
    const push = (e: object) => page.evaluate((x) => (window as unknown as { push: (e: object) => void }).push(x), e);
    await push({ type: "thinking", about: "understand", model: "test-model", phase: "start" });
    await expect(page.getByTestId("thinking")).toContainText("test-model");
    await push({ type: "action", step: 1, phase: "start", test: true, kind: "form", label: 'fill in and send the form "Add to cart" (Quantity) with good data' });
    await push({ type: "action", step: 1, phase: "start", kind: "type", label: "Quantity", value: "3" });
    await expect(page.getByTestId("now")).toContainText("Fill in and send the form “Add to cart”");
    await expect(page.getByTestId("now-doing")).toHaveText("Type in “Quantity”");
    await expect(page.getByTestId("thinking")).toContainText("test-model"); // the model thinks while the browser works
    await push({ type: "action", step: 1, phase: "done", test: true, kind: "form", label: 'fill in and send the form "Add to cart" (Quantity) with good data', ok: true, observed: "Data sent" });
    await push({ type: "thinking", about: "understand", model: "test-model", phase: "done", seconds: 2 });
    await expect(page.getByTestId("thinking")).toHaveCount(0);
    await push({ type: "plan", site, missions });
    await expect(page.getByTestId("missions")).toContainText("A small shop that sells mugs");
    await expect(page.getByTestId("missions").locator('[data-status="running"]')).toContainText("Buy a mug as a guest");
    await push({ type: "action", step: 1, phase: "start", kind: "click", label: "Add to cart", reason: "Start a purchase", expect: "The cart shows two mugs", mission: "m1" });
    await expect(page.getByTestId("now")).toContainText("The cart shows two mugs");
    await push({ type: "target", box: { x: 0.2, y: 0.2, w: 0.1, h: 0.05 } });
    await push({ type: "suspect", ...suspect });
    const problem = page.getByTestId("live-problems").locator("li").filter({ hasText: suspect.title });
    await expect(problem).toHaveAttribute("data-status", "suspected");
    await push({ type: "suspect", ...suspect, status: "checking" });
    await expect(problem).toHaveAttribute("data-status", "checking");
    await axe(page, "agent live");
    await push({ type: "suspect", ...suspect, status: "rejected", reason: "The second mug was removed" });
    await expect(problem).toHaveAttribute("data-status", "rejected");
    // A link opened a second tab. Only a person in control can change or close tabs.
    const tabs = page.getByTestId("live-tabs");
    await push({ type: "tabs", tabs: [{ title: "Little Shop", url: "http://127.0.0.1/" }], active: 0 });
    await expect(tabs).toHaveCount(0);
    await push({ type: "tabs", tabs: [{ title: "Little Shop", url: "http://127.0.0.1/" }, { title: "", url: "http://127.0.0.1/terms" }], active: 1 });
    await expect(tabs.locator("[data-active]")).toHaveText("/terms");
    await expect(tabs.getByRole("button")).toHaveCount(0);
    await axe(page, "two tabs");
    const inputs: { kind: string; tab?: number }[] = [];
    await page.route(`**/api/runs/${id}/control`, (r) => r.fulfill({ json: { wanted: "user_control", state: "user_control", mine: true } }));
    await page.route(`**/api/runs/${id}/input`, (r) => { inputs.push(r.request().postDataJSON()); return r.fulfill({ status: 202, json: { ok: true } }); });
    await page.getByTestId("take-control").click();
    await push({ type: "wanted", state: "user_control" });
    await push({ type: "state", state: "user_control" });
    await tabs.getByRole("button", { name: "Little Shop" }).click();
    await tabs.getByRole("button", { name: "Close tab 2" }).click();
    await expect.poll(() => inputs.filter((e) => e.tab !== undefined)).toEqual([{ kind: "tab", tab: 0 }, { kind: "close_tab", tab: 1 }]);
    await axe(page, "two tabs in control");
    await push({ type: "tabs", tabs: [{ title: "Little Shop", url: "http://127.0.0.1/" }], active: 0 });
    await page.route(`**/api/runs/${id}/control`, (r) => r.fulfill({ json: { wanted: "running", state: "running", mine: false } }));
    await page.getByTestId("give-back").click();
    await push({ type: "wanted", state: "running" });
    await push({ type: "state", state: "running" });
    await expect(tabs).toHaveCount(0);
    // A step towards a goal, the way out of it, and a goal of one's own.
    const wishes: object[] = [];
    await page.route(`**/api/runs/${id}/guide`, (r) => {
      wishes.push(r.request().postDataJSON());
      return r.fulfill({ status: wishes.length > 2 ? 429 : 202, json: wishes.length > 2 ? { detail: "At most 5 goals can be added to one scan." } : { ok: true } });
    });
    await push({ type: "mission", ...missions[0], goal: { reached: false, steps: 2 } });
    await push({ type: "action", step: 2, phase: "start", test: true, goal: true, kind: "type", label: 'type "2" into "Quantity"', reason: "Two mugs", mission: "m1" });
    await expect(page.getByTestId("now")).toContainText("Type in “Quantity”");
    await expect(page.getByTestId("skip-test")).toHaveCount(0); // the goal itself has the button
    await expect(page.getByTestId("missions")).toContainText("The AI is on its way, 2 steps so far");
    await page.getByTestId("skip-goal").click();
    await page.getByTestId("goal-text").fill("  Buy two mugs with the code SAVE10 ");
    await page.getByTestId("goal-add").click();
    await expect(page.getByTestId("goal-text")).toHaveValue("");
    expect(wishes).toEqual([{ skip: "goal" }, { goal: "Buy two mugs with the code SAVE10" }]);
    await push({ type: "mission", id: "m3", title: "Buy two mugs with the code SAVE10", why: "", status: "pending", result: "", by: "person" });
    await expect(page.getByTestId("missions").locator("li").last()).toContainText("Your goal");
    // What code found on the page when the model said that the goal was reached: the state, not only words.
    const checked = page.getByRole("list", { name: "Checked on the page" });
    await push({ type: "mission", ...missions[0], status: "blocked", goal: { reached: false, steps: 3, checks: [
      { name: "bag", ok: true, params: { count: "1" } }, { name: "quantity", ok: false, params: { wanted: "3", shown: "1" } }] } });
    await expect(checked.getByRole("listitem")).toHaveText(["Right: Something is in the bag", "Wrong: 3 wanted, 1 in the bag"]);
    await page.getByTestId("goal-text").fill("One more");
    await page.getByTestId("goal-add").click();
    await expect(page.getByTestId("missions").getByRole("alert")).toHaveText("This scan takes no more goals.");
    // What happens inside the page, and what the scan uses.
    const traffic = page.getByTestId("live-traffic");
    await expect(traffic).toContainText("No errors so far.");
    await push({ type: "net", method: "GET", url: `${SHOP}/cart`, status: 200, kind: "document", ms: 12 });
    await push({ type: "net", method: "POST", url: `${SHOP}/cart/add`, status: 500, kind: "fetch", ms: null });
    await push({ type: "console", text: "TypeError: total is undefined" });
    await push({ type: "use", calls: 4, tokens: 5120, cost_usd: 0, memory_mb: 640 });
    await expect(traffic).toContainText("1 failed");
    await expect(traffic.locator("li").first()).toContainText("POST/cart/add500");
    await expect(traffic).toContainText("TypeError: total is undefined");
    await expect(page.getByTestId("budget")).toContainText("4 answers, 5,120 tokens");
    await expect(page.getByTestId("budget")).toContainText("640 MB");
    await axe(page, "agent live with goals");
    await push({ type: "mission", ...missions[0], status: "passed", result: "The order was confirmed", goal: { reached: true, steps: 5 } });
    await expect(page.getByTestId("missions")).toContainText("Reached by the AI in 5 steps");
    await expect(page.getByTestId("missions").locator('[data-status="passed"]')).toContainText("The order was confirmed");

    // Nothing at all, ping included, for six seconds: the page stops saying live.
    await page.evaluate(() => clearInterval((window as unknown as { ping: number }).ping));
    await expect(center(page)).toHaveAttribute("data-state", "lost", { timeout: 9_000 });
  });

  test("site map, proof and unconfirmed suspicions", async ({ page }) => {
    const id = await completedFixtureRun(page.request);
    const real = await detail(page, id);
    const shot = real.steps.find((s: { screenshot: string | null }) => s.screenshot).screenshot;
    const paths = ["/", "/cart", "/checkout", "/about", "/contact", "/product/1", "/product/2"];
    const nodes = paths.map((p, i) => ({ id: `p${i}`, url: SHOP + p, title: p === "/" ? "Home" : p.slice(1), shot, visits: i + 1, tests: i % 2, problems: i === 1 ? 2 : 0 }));
    const edges = [1, 3, 4, 5, 6].map((i) => ({ from: "p0", to: `p${i}`, label: "" })).concat([{ from: "p1", to: "p2", label: "Checkout" }, { from: "p2", to: "p0", label: "Home" }]);
    const agent = { model: { provider: "test", name: "test-model" }, site, missions, map: { nodes, edges }, suspects: [{ ...suspect, status: "rejected", reason: "Could not be repeated" }] };
    real.findings[0].evidence.proof = "reproduced";
    await page.route(`**/api/runs/${id}`, (r) => r.fulfill({ json: { ...real, planner: "agent", agent } }));
    await page.goto(`/runs/${id}`);

    await expect(page.locator('[data-proof="reproduced"]').first()).toBeAttached();
    const doubts = page.getByTestId("unconfirmed");
    await expect(doubts.getByText("Could not be repeated")).toBeHidden();
    await doubts.locator("summary").click();
    await expect(doubts.getByText("Could not be repeated")).toBeVisible();
    await expect(page.getByTestId("findings")).not.toContainText(suspect.title);

    await page.getByTestId("ev-tab-map").click();
    const pages = page.getByTestId("map-node");
    await expect(pages).toHaveCount(nodes.length);
    // Arrow keys walk the map; Enter opens the details.
    await pages.first().focus();
    await page.keyboard.press("ArrowRight");
    await expect(pages.first()).not.toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("map-detail")).toBeVisible();
    await pages.filter({ hasText: "cart" }).click();
    await expect(page.getByTestId("map-detail")).toContainText("Has problems");
    await axe(page, "map");
    await page.getByRole("button", { name: "List" }).click();
    await expect(page.getByTestId("site-map").locator("tbody tr")).toHaveCount(nodes.length);
    // Phones start with the list; Arabic mirrors the map.
    await setPrefs(page, { lang: "ar", appearance: "dark" });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await page.getByTestId("ev-tab-map").click();
    await expect(page.getByTestId("site-map")).toHaveAttribute("data-mode", "list");
    await noOverflow(page, "map phone");
    await axe(page, "map ar dark phone");
  });

  test("the start form offers the agent first and sends goal and accounts once", async ({ page }) => {
    const config = await (await page.request.get("/api/config")).json();
    await page.route("**/api/config", (r) => r.fulfill({ json: { ...config, agent: { available: true, provider: "test", model: "test-model", local: true, reason: null, max_seconds: 900, modes: [
      { id: "local", available: true, model: "test-model", local: true, reason: null }, { id: "cloud", available: false, model: "big", local: false, reason: "no_key" },
      { id: "none", available: true, model: "without AI", local: true, reason: null }] } } }));
    await page.route("**/api/agent/check", (r) => r.fulfill({ json: { models: [{ model: "test-model", answers: true, reads_pictures: false, reason: null, seconds: 2, cost_usd: 0 }] } }));
    let sent: Record<string, unknown> | null = null;
    await page.route("**/api/runs", (r) => {
      if (r.request().method() !== "POST") return r.continue();
      sent = r.request().postDataJSON();
      return r.fulfill({ status: 422, json: { detail: "stopped by the test" } });
    });
    await page.goto("/runs/new");
    await expect(page.getByRole("radio", { name: /^AI agent/ })).toBeChecked();
    await page.getByLabel("Website URL").fill(`${SHOP}/`);
    await page.locator("#goal").fill("Checkout must work");
    await page.getByTestId("add-account").click();
    await page.locator("#acc-role-0").fill("Customer");
    await page.locator("#acc-user-0").fill("buyer@example.test");
    await page.locator("#acc-pass-0").fill("not-a-real-password");
    await expect(page.locator("#passwords-note")).toBeVisible();
    await axe(page, "agent form");
    // The person chooses which AI leads the scan. Without AI there is no goal to give; what cannot be used says why.
    const modes = page.getByTestId("agent-modes");
    await expect(modes.getByRole("radio", { name: /^On this computer/ })).toBeChecked();
    await expect(modes.getByRole("radio", { name: /^In the cloud/ })).toBeDisabled();
    await expect(modes).toContainText("no valid key");
    await modes.getByRole("radio", { name: /^No AI/ }).check();
    await expect(page.locator("#goal")).toHaveCount(0);
    await modes.getByRole("radio", { name: /^On this computer/ }).check();
    await page.getByTestId("try-model").click();
    await expect(page.getByTestId("trial")).toContainText("answered after 2 s. It cannot read pictures.");
    await page.getByLabel("I own this website or am authorized to test it.").check();
    await page.getByRole("button", { name: "Start scan" }).click();
    await expect(page.getByTestId("submit-error")).toContainText("stopped by the test");
    expect(sent).toMatchObject({ planner: "agent", mode: "local", lang: "en", goal: "Checkout must work", accounts: [{ role: "Customer", username: "buyer@example.test", password: "not-a-real-password" }] });
    expect(sent!.accounts).toEqual([{ role: "Customer", username: "buyer@example.test", password: "not-a-real-password" }]);
    // The password stays out of anything the browser keeps.
    expect(await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]))).not.toContain("not-a-real-password");
  });
});
