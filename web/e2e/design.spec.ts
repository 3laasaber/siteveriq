import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { AUTH_FILE, completedFixtureRun, resetPrefs, setPrefs } from "./helpers";

// Evidence (screenshots, videos, performance JSON) is written here.
const OUT =
  process.env.SITEVERIQ_EVIDENCE_DIR ??
  path.join(__dirname, "../test-results/evidence");
fs.mkdirSync(OUT, { recursive: true });

const PALETTES = ["owl", "ironeye", "forest", "standard", "enterprise"] as const;
const APPEARANCES = ["light", "dark", "oled"] as const;
const WIDTHS = [360, 390, 430] as const;

async function settled(page: Page) {
  // Entrance animations fade content in; measure contrast on the final frame.
  // Two frames first, so a style change made just before (e.g. an adopted accent) has started its transition.
  await page.evaluate(
    () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
  );
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.playState !== "running"),
  );
}

async function axe(page: Page, label: string) {
  await settled(page);
  const r = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    r.violations.map(
      (v) =>
        `${label} ${v.id}: ${v.nodes
          .map((n) => n.target.join(" "))
          .slice(0, 3)
          .join(" | ")}`,
    ),
  ).toEqual([]);
}

async function noHorizontalOverflow(page: Page, label = "") {
  // Report the innermost elements that cross the viewport edge, so a failure names its cause.
  const offenders = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const out: string[] = [];
    const bad = (el: Element) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && (r.right > vw + 0.5 || r.left < -0.5);
    };
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      if (!bad(el) || Array.from(el.children).some(bad)) continue;
      if (el.closest(".visually-hidden, .skip")) continue;
      const r = el.getBoundingClientRect();
      const cls = typeof el.className === "string" && el.className ? "." + el.className.split(" ").join(".") : "";
      out.push(`${el.tagName.toLowerCase()}${cls} [${Math.round(r.left)}..${Math.round(r.right)} of ${vw}]`);
    }
    const overflow = document.documentElement.scrollWidth - vw;
    return overflow > 0 ? [`overflow ${overflow}px`, ...out.slice(0, 8)] : [];
  });
  expect(offenders, label).toEqual([]);
}

/** Re-check layout with a wider fallback font (what Linux CI used before fonts were bundled). */
async function noOverflowWithWideFont(page: Page, label: string) {
  const handle = await page.addStyleTag({
    content: '*{font-family:"DejaVu Sans",sans-serif !important}',
  });
  await noHorizontalOverflow(page, `${label} (DejaVu Sans)`);
  await handle.evaluate((el) => (el as Element).remove());
}

let runId = "";

// The suite shares one account, and preferences live on it: start every test from the defaults.
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await resetPrefs(page);
});

test.beforeAll(async ({ request }) => {
  // Real data for the dashboard: one completed run on the synthetic fixture, in the signed-in workspace.
  runId = await completedFixtureRun(request);
});

test("every palette × appearance passes axe on overview, run evidence and settings", async ({
  page,
}) => {
  await page.goto("/");
  for (const palette of PALETTES) {
    for (const appearance of APPEARANCES) {
      await setPrefs(page, { palette, appearance });
      for (const url of ["/", `/runs/${runId}`, "/settings"]) {
        await page.goto(url);
        await expect(page.locator("html")).toHaveAttribute(
          "data-appearance",
          appearance,
        );
        await expect(page.locator("html")).toHaveAttribute(
          "data-palette",
          palette,
        );
        await expect(page.locator("h1")).toBeVisible();
        await axe(page, `${palette}/${appearance} ${url}`);
      }
    }
  }
});

test("theme choice persists across reloads and navigations; switch works by keyboard", async ({
  page,
}) => {
  await page.goto("/settings");
  await resetPrefs(page);
  await page.reload();
  await page.getByRole("radio", { name: "Enterprise" }).check();
  await page.getByTestId("appearance-oled").check();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute(
    "data-palette",
    "enterprise",
  );
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "oled");
  await page.getByTestId("nav-overview").click();
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "oled");

  const sw = page.getByTestId("daynight");
  await expect(sw).toHaveAttribute("role", "switch");
  await expect(sw).toHaveAttribute("aria-checked", "true");
  await sw.focus();
  await page.keyboard.press("Space");
  await expect(sw).toHaveAttribute("aria-checked", "false");
  await expect(page.locator("html")).toHaveAttribute(
    "data-appearance",
    "light",
  );
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-appearance", "dark");
  const saved = await page.evaluate(() =>
    JSON.parse(localStorage.getItem("sv-prefs-v1") ?? "{}"),
  );
  expect(saved).toMatchObject({ palette: "enterprise", appearance: "dark" });
});

test("custom accents are applied only when they meet WCAG AA", async ({
  page,
}) => {
  await page.goto("/settings");
  await setPrefs(page, { palette: "forest", appearance: "light" });
  await page.reload();
  const input = page.getByTestId("accentLight-input");
  await input.fill("#ffe066"); // pale yellow on off-white: fails
  await expect(page.getByTestId("accentLight-status")).toHaveAttribute(
    "data-ok",
    "false",
  );
  expect(
    await page.evaluate(() =>
      document.documentElement.style.getPropertyValue("--accent"),
    ),
  ).toBe("");
  await input.fill("#7a1f5c"); // deep plum: passes
  await expect(page.getByTestId("accentLight-status")).toHaveAttribute(
    "data-ok",
    "true",
  );
  expect(
    await page.evaluate(() =>
      document.documentElement.style.getPropertyValue("--accent"),
    ),
  ).toBe("#7a1f5c");
  await page.reload({ waitUntil: "commit" }); // before the app starts: the accent must not appear late
  await page.waitForSelector("body", { state: "attached" });
  expect(
    await page.evaluate(() =>
      document.documentElement.style.getPropertyValue("--accent"),
    ),
  ).toBe("#7a1f5c");
  await axe(page, "custom accent");
  await resetPrefs(page);
});

test("reduced motion: system setting and in-app override disable animation", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const anim = () =>
    page
      .locator(".page-enter")
      .first()
      .evaluate((el) => getComputedStyle(el).animationName);
  expect(await anim()).toBe("none");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await setPrefs(page, { motion: "reduce" });
  await page.reload();
  expect(await anim()).toBe("none");
  const sw = page.getByTestId("daynight");
  expect(
    await sw.evaluate((el) => getComputedStyle(el).transitionDuration),
  ).toMatch(/^0s/);
  await setPrefs(page, {});
  await page.reload();
  expect(await anim()).toBe("rise");
});

for (const width of WIDTHS) {
  test(`mobile ${width}px: no overflow, bottom navigation reachable, EN and AR screenshots`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    for (const lang of ["en", "ar"] as const) {
      for (const appearance of ["light", "dark"] as const) {
        await page.goto("/");
        await setPrefs(page, { lang, palette: "forest", appearance });
        for (const [name, url, ready] of [
          ["overview", "/", "[data-testid=overview]"],
          ["run", `/runs/${runId}`, "li.finding"],
          ["settings", "/settings", "[data-testid=daynight-preview]"],
          ["domains", "/domains", "[data-testid=add-domain]"],
          ["billing", "/billing", "[data-testid=plan-name]"],
          ["monitoring", "/monitoring", "[data-testid=passive-note]"],
        ] as const) {
          await page.goto(url);
          // Check layout only once the page's data-driven content has rendered.
          await expect(page.locator(ready).first()).toBeVisible();
          await expect(page.locator("html")).toHaveAttribute(
            "dir",
            lang === "ar" ? "rtl" : "ltr",
          );
          await expect(page.getByTestId("nav-runs")).toBeVisible();
          await settled(page);
          await noHorizontalOverflow(page, `${width} ${lang} ${appearance} ${name}`);
          await noOverflowWithWideFont(page, `${width} ${lang} ${appearance} ${name}`);
          if (appearance === "light" || name === "overview") {
            await settled(page);
            await page.screenshot({
              path: path.join(
                OUT,
                `m2-${width}-${lang}-${appearance}-${name}.png`,
              ),
            });
          }
        }
      }
    }
    await axe(page, `mobile ${width}`);
    await resetPrefs(page);
  });
}

test("desktop screenshots in every palette, EN and AR", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/");
  for (const palette of PALETTES) {
    for (const appearance of APPEARANCES) {
      await setPrefs(page, { palette, appearance });
      await page.goto("/");
      await expect(page.getByTestId("overview")).toBeVisible();
      await noHorizontalOverflow(page);
      await settled(page);
      await page.screenshot({
        path: path.join(
          OUT,
          `m2-desktop-en-${palette}-${appearance}-overview.png`,
        ),
      });
    }
  }
  await setPrefs(page, { lang: "ar", palette: "forest", appearance: "light" });
  for (const [name, url] of [
    ["overview", "/"],
    ["run", `/runs/${runId}`],
    ["settings", "/settings"],
  ] as const) {
    await page.goto(url);
    await settled(page);
    await page.screenshot({
      path: path.join(OUT, `m2-desktop-ar-forest-light-${name}.png`),
    });
  }
  await resetPrefs(page);
});

test("recording + measured performance: navigation and theme change", async ({
  browser,
}) => {
  const ctx = await browser.newContext({
    storageState: AUTH_FILE,
    viewport: { width: 1280, height: 800 },
    recordVideo: { dir: OUT, size: { width: 1280, height: 800 } },
  });
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    const w = window as unknown as {
      __perf: { lcp: number; cls: number; longTasks: number };
    };
    w.__perf = { lcp: 0, cls: 0, longTasks: 0 };
    new PerformanceObserver((l) =>
      l.getEntries().forEach((e) => (w.__perf.lcp = e.startTime)),
    ).observe({ type: "largest-contentful-paint", buffered: true });
    new PerformanceObserver((l) =>
      l.getEntries().forEach((e) => {
        const s = e as PerformanceEntry & {
          value: number;
          hadRecentInput: boolean;
        };
        if (!s.hadRecentInput) w.__perf.cls += s.value;
      }),
    ).observe({ type: "layout-shift", buffered: true });
    new PerformanceObserver(
      (l) => (w.__perf.longTasks += l.getEntries().length),
    ).observe({ type: "longtask", buffered: true });
  });
  await page.goto("/");
  await expect(page.getByTestId("overview")).toBeVisible();
  const nav = await page.evaluate(() => {
    const n = performance.getEntriesByType(
      "navigation",
    )[0] as PerformanceNavigationTiming;
    return {
      ttfb_ms: n.responseStart,
      dom_content_loaded_ms: n.domContentLoadedEventEnd,
      load_ms: n.loadEventEnd,
    };
  });
  const transitions: Record<string, number> = {};
  for (const [key, testid, heading] of [
    ["overview_to_runs", "nav-runs", "[data-testid=scan-list]"],
    ["runs_to_settings", "nav-settings", "[data-testid=daynight-preview]"],
    ["settings_to_overview", "nav-overview", "[data-testid=overview]"],
  ] as const) {
    const t0 = Date.now();
    await page.getByTestId(testid).click();
    // Navigation is complete when the new page's own data-driven content is visible.
    await expect(page.locator(heading)).toBeVisible();
    transitions[key] = Date.now() - t0;
  }
  const themeTimes: number[] = [];
  for (let i = 0; i < 4; i++) {
    const before = await page.locator("html").getAttribute("data-appearance");
    const t0 = Date.now();
    await page.getByTestId("daynight").click();
    await expect(page.locator("html")).not.toHaveAttribute(
      "data-appearance",
      before ?? "",
    );
    themeTimes.push(Date.now() - t0);
    await page.waitForTimeout(500); // let the switch animation be visible in the recording
  }
  await page.getByTestId("lang-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.waitForTimeout(600);
  const perf = await page.evaluate(
    () => (window as unknown as { __perf: unknown }).__perf,
  );
  const report = {
    measured_at: new Date().toISOString(),
    environment:
      "next start (production build), headless Chromium, local API + fixture, 1280x800",
    initial_load: nav,
    web_vitals: perf,
    client_navigation_ms: transitions,
    theme_toggle_ms: themeTimes,
  };
  fs.writeFileSync(
    path.join(OUT, "m2-performance.json"),
    JSON.stringify(report, null, 2),
  );
  expect((perf as { cls: number }).cls).toBeLessThan(0.1);
  const video = page.video();
  await ctx.close();
  if (video)
    fs.renameSync(
      await video.path(),
      path.join(OUT, "m2-navigation-and-theme.webm"),
    );
});

// Visual regression for the signature switch: SVG + CSS only (no text), so
// baselines are stable across Linux hosts. Baselines live in
// e2e/design.spec.ts-snapshots/; refresh with `npx playwright test --update-snapshots`.
test("visual regression: glass day/night switch in light, dark and RTL dark", async ({
  page,
}) => {
  const states = [
    { name: "light-en", lang: "en", appearance: "light" },
    { name: "dark-en", lang: "en", appearance: "dark" },
    { name: "dark-ar", lang: "ar", appearance: "dark" },
  ];
  await page.goto("/settings");
  for (const s of states) {
    await setPrefs(page, {
      lang: s.lang,
      palette: "forest",
      appearance: s.appearance,
      motion: "reduce",
    });
    await page.reload();
    await settled(page);
    await expect(page.getByTestId("daynight")).toHaveScreenshot(
      `daynight-${s.name}.png`,
      { animations: "disabled", maxDiffPixelRatio: 0.01 },
    );
    await expect(page.getByTestId("daynight-preview")).toHaveScreenshot(
      `daynight-preview-${s.name}.png`,
      { animations: "disabled", maxDiffPixelRatio: 0.01 },
    );
  }
});
