import { defineConfig } from "@playwright/test";
import path from "node:path";
import { AUTH_FILE } from "./e2e/helpers";

const backend = path.resolve(__dirname, "../backend");
const python = process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python");
// The API port can be moved when 8000 is taken on a developer machine; the web build must use the same
// address (SITEVERIQ_API_URL is read by next.config.ts at build time).
const apiPort = process.env.SITEVERIQ_E2E_API_PORT ?? "8000";
const webPort = process.env.SITEVERIQ_E2E_WEB_PORT ?? "3000";
const shopPort = process.env.SITEVERIQ_E2E_SHOP_PORT ?? "8100";
const dataDir = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "test-results/siteveriq-data");

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${webPort}`, trace: "off", screenshot: "only-on-failure" },
  // Keep snapshot names independent of the project name.
  snapshotPathTemplate: "{testDir}/{testFilePath}-snapshots/{arg}-{platform}{ext}",
  projects: [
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
      command: `${python} -m uvicorn demo_shop.app:app --host 127.0.0.1 --port ${shopPort} --log-level warning`,
      cwd: backend,
      url: `http://127.0.0.1:${shopPort}/__fixture/defects`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `${python} -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port ${apiPort} --log-level warning`,
      cwd: backend,
      url: `http://127.0.0.1:${apiPort}/api/health`,
      reuseExistingServer: !process.env.CI,
      env: {
        SITEVERIQ_DATA_DIR: dataDir,
        SITEVERIQ_ALLOWED_PRIVATE_TARGETS: `127.0.0.1:${shopPort}`,
        SITEVERIQ_AI_PROVIDER: "none",
        // Emails stay in the local outbox, readable by the tests. Never enable on a real deployment.
        SITEVERIQ_MAIL_BACKEND: "outbox",
        SITEVERIQ_DEV_OUTBOX: "true",
        SITEVERIQ_PUBLIC_URL: `http://127.0.0.1:${webPort}`,
        SITEVERIQ_CORS_ORIGINS: `http://127.0.0.1:${webPort},http://localhost:${webPort}`,
        // The suite runs more fixture runs in one organization than a real trial allows.
        SITEVERIQ_TRIAL_RUNS: "200",
        // Lets the monitoring spec run consecutive manual checks (production default: 60 s).
        SITEVERIQ_MONITOR_COOLDOWN_S: "1",
        // The landing page's live demo; ironeye.spec.ts records which fixture run it shows.
        SITEVERIQ_SHOWCASE: "true",
      },
    },
    {
      command: `npx next start -p ${webPort} -H 127.0.0.1`,
      url: `http://127.0.0.1:${webPort}/`,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
