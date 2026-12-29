import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { completedFixtureRun, resetPrefs, setPrefs } from "./helpers";

/** Every problem shows where it is, and the piece of the scan's own recording that shows how it was found. */
let id: string;
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
  id = await completedFixtureRun(page.request);
});
const card = (page: Page, kind: string) => page.locator(`.finding[data-kind="${kind}"]`).first();
async function open(page: Page, kind: string) {
  const c = card(page, kind);
  if ((await c.locator("details").first().getAttribute("open")) === null) await c.locator("summary").first().click();
  return c;
}

test("the place is marked, the recording of the problem plays and ends on the place", async ({ page }) => {
  await page.goto(`/runs/${id}`);
  const c = await open(page, "form_required_not_enforced");
  const how = c.getByTestId("how-found");
  await expect(how).toHaveAttribute("data-mode", "place");
  await expect(c.getByTestId("how-where")).toHaveText("Marked on the page /checkout.");
  // The mark lies on the email field: the picture was taken before the form was sent and the page was gone.
  const f = (await (await page.request.get(`/api/runs/${id}`)).json()).findings.find((x: { kind: string }) => x.kind === "form_required_not_enforced");
  await page.goto("about:blank");
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto(`${new URL(f.url).origin}/checkout`);
  const field = (await page.locator('[name="email"]').boundingBox())!;
  expect(Math.abs(f.evidence.spot.x * 1280 - field.x)).toBeLessThan(3);
  expect(Math.abs(f.evidence.spot.w * 1280 - field.width)).toBeLessThan(3);

  await page.goto(`/runs/${id}`);
  await open(page, "form_required_not_enforced");
  await how.getByTestId("how-play").click();
  await expect(how).toHaveAttribute("data-mode", "play");
  await expect(how.getByTestId("how-mark")).toHaveCount(0);
  await expect(how.locator('[aria-current="step"]')).toContainText("Send the form on /checkout without “email”");
  await expect(how.getByTestId("stage-pointer")).toBeVisible();
  await expect.poll(() => how.getByTestId("stage-canvas").evaluate((el) => Number((el as HTMLCanvasElement).dataset.drawn ?? 0))).toBeGreaterThan(1);
  // Pause holds the picture; a step plays from there; the end is the marked place again.
  await how.getByTestId("how-play").click();
  await expect(how).toHaveAttribute("data-mode", "pause");
  const at = () => how.getByTestId("how-seek").evaluate((el: HTMLInputElement) => Number(el.value));
  const still = await at();
  await page.waitForTimeout(500);
  expect(await at()).toBe(still);
  await how.getByTestId("how-steps").getByRole("button").first().click();
  await expect(how).toHaveAttribute("data-mode", "play");
  await expect(how).toHaveAttribute("data-mode", "place", { timeout: 15_000 });
  await expect(how.getByTestId("how-mark")).toBeVisible();
});

test("a problem that is not on the page says so, and a missing recording is explained", async ({ page }) => {
  await page.goto(`/runs/${id}`);
  const header = await open(page, "missing_csp");
  await expect(header.getByTestId("how-where")).toHaveText("In the answer of /. It cannot be seen on the page itself.");
  await expect(header.getByTestId("how-found")).toHaveCount(0);
  await page.route("**/clip/*", (r) => r.fulfill({ status: 404, json: { detail: "No recording of this problem." } }));
  const c = await open(page, "js_error");
  await expect(c.getByTestId("how-where")).toContainText("as a whole");
  await c.getByTestId("how-play").click();
  await expect(c.getByRole("alert")).toContainText("could not be loaded");
  await page.unroute("**/clip/*");
  await c.getByTestId("how-play").click();
  await expect(c.getByTestId("how-found")).toHaveAttribute("data-mode", "play");
});

test("readable and usable in Arabic, in the dark, on a phone, and without motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 360, height: 740 });
  for (const [lang, appearance] of [["ar", "dark"], ["en", "light"]] as const) {
    await setPrefs(page, { lang, appearance });
    await page.goto(`/runs/${id}`);
    const how = (await open(page, "business_logic_subtotal")).getByTestId("how-found");
    await how.getByTestId("how-play").focus();
    await page.keyboard.press("Enter");
    await expect(how).toHaveAttribute("data-mode", "play");
    await expect(how.getByTestId("how-play")).toBeFocused();
    for (const mode of ["play", "place"]) {
      await expect(how).toHaveAttribute("data-mode", mode, { timeout: 15_000 });
      if (mode === "play") await page.keyboard.press("Enter"); // hold it while it is checked
      const r = await new AxeBuilder({ page }).include(".findings").withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
      expect(r.violations.map((v) => `${lang} ${mode} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
      if (mode === "play") await page.keyboard.press("Enter");
    }
  }
});
