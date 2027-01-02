import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { AUTH_FILE } from "./e2e/helpers";

const backend = path.resolve(__dirname, "../backend");
const python = process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python");
/** Ports can be moved so that two checkouts can run the suite on one machine. */
const PORTS = {
  web: Number(process.env.SITEVERIQ_E2E_WEB_PORT ?? 3000),
  api: Number(process.env.SITEVERIQ_E2E_API_PORT ?? 8000),
  shop: Number(process.env.SITEVERIQ_E2E_SHOP_PORT ?? 8100),
  edge: Number(process.env.SITEVERIQ_E2E_EDGE_PORT ?? 8300),
};
const WEB = `http://127.0.0.1:${PORTS.web}`;
const API = `http://127.0.0.1:${PORTS.api}`;
const dataDir = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "test-results/siteveriq-data");

// SITEVERIQ_E2E_WEBKIT=1 runs the user-facing specs in WebKit (the engine behind Safari) instead of Chromium:
// desktop Safari for the flows, an iPhone profile (touch, mobile viewport, iOS user agent) for the phone layouts.
// This is WebKit on Linux, not Safari on a real iPhone; see docs/release-gates.md for what that does not cover.
// design.spec.ts stays Chromium-only: its pixel snapshots are per engine.
const webkit = process.env.SITEVERIQ_E2E_WEBKIT === "1";
const WEBKIT_SPECS = /(landing|reconcile|auth|run|accounts|billing|domains|monitoring|defense|load|ai|product|areas|server)\.spec\.ts/;
const PHONE_SPECS = /(landing|reconcile|monitoring|defense|load)\.spec\.ts/;
// Matched against the full title, which includes the project name, so not just "phone".
const PHONE_TESTS = /phones|Arabic and dark mode|360 px|signed-out visitors to \/|live demo/;

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 15_000 },
  workers: 1,
  // The JUnit file is uploaded by CI as per-test evidence.
  reporter: [["list"], ["junit", { outputFile: "test-results/junit.xml" }]],
  use: { baseURL: WEB, trace: "off", screenshot: "only-on-failure" },
  // Keep snapshot names independent of the project name.
  snapshotPathTemplate: "{testDir}/{testFilePath}-snapshots/{arg}-{platform}{ext}",
  projects: webkit
    ? [
        { name: "setup", testMatch: /auth\.setup\.ts/, use: { browserName: "webkit" } },
        {
          name: "webkit-desktop",
          testMatch: WEBKIT_SPECS,
          dependencies: ["setup"],
          use: { ...devices["Desktop Safari"], storageState: AUTH_FILE },
        },
        {
          name: "webkit-iphone",
          testMatch: PHONE_SPECS,
          grep: PHONE_TESTS,
          dependencies: ["setup"],
          use: { ...devices["iPhone 13"], storageState: AUTH_FILE },
        },
      ]
    : [
        { name: "setup", testMatch: /auth\.setup\.ts/ },
        {
          name: "chromium",
          testMatch: /.*\.spec\.ts/,
          dependencies: ["setup"],
          use: { storageState: AUTH_FILE },
        },
      ],
  webServer: [
    {
      command: `${python} -m uvicorn demo_shop.app:app --host 127.0.0.1 --port ${PORTS.shop} --log-level warning`,
      cwd: backend,
      url: `http://127.0.0.1:${PORTS.shop}/__fixture/defects`,
      reuseExistingServer: !process.env.CI,
    },
    {
      // A local stand-in for Cloudflare in front of the shop (labs/edge.py), as the hostname "localhost".
      command: `${python} -m labs.edge --origin http://127.0.0.1:${PORTS.shop} --port ${PORTS.edge} --zone localhost`,
      cwd: backend,
      url: `http://127.0.0.1:${PORTS.edge}/__fixture/defects`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `${python} -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port ${PORTS.api} --log-level warning`,
      cwd: backend,
      url: `${API}/api/health`,
      reuseExistingServer: !process.env.CI,
      env: {
        SITEVERIQ_DATA_DIR: dataDir,
        SITEVERIQ_ALLOWED_PRIVATE_TARGETS: `127.0.0.1:${PORTS.shop},localhost:${PORTS.edge}`,
        SITEVERIQ_CLOUDFLARE_API: `http://127.0.0.1:${PORTS.edge}/client/v4`,
        SITEVERIQ_AI_PROVIDER: "none",
        // Emails stay in the local outbox, readable by the tests. Never enable on a real deployment.
        SITEVERIQ_MAIL_BACKEND: "outbox",
        SITEVERIQ_DEV_OUTBOX: "true",
        SITEVERIQ_PUBLIC_URL: WEB,
        SITEVERIQ_CORS_ORIGINS: WEB,
        // The suite runs more fixture runs in one organization than a real trial allows.
        SITEVERIQ_TRIAL_RUNS: "200",
        // Lets the monitoring spec run consecutive manual checks (production default: 60 s).
        SITEVERIQ_MONITOR_COOLDOWN_S: "1",
        // The whole suite acts as one organization, much faster than people do (production default: 60 / 600).
        SITEVERIQ_API_RATE_PER_MINUTE: "100000",
        SITEVERIQ_API_RATE_PER_HOUR: "100000",
        SITEVERIQ_API_PROGRESS_PER_MINUTE: "100000",
        // The landing page's live demo; reconcile.spec.ts records a synthetic run for it and removes it again.
        SITEVERIQ_SHOWCASE: "true",
        SITEVERIQ_OPERATORS: "operator@e2e.test",
      },
    },
    {
      // The API address is baked into the rewrites by `next build`: build with the same SITEVERIQ_API_URL.
      command: `npx next start -p ${PORTS.web} -H 127.0.0.1`,
      env: { SITEVERIQ_API_URL: API },
      url: `${WEB}/`,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
