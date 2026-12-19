import { defineConfig } from "@playwright/test";
import path from "node:path";
import { AUTH_FILE } from "./e2e/helpers";

const backend = path.resolve(__dirname, "../backend");
const python = process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python");
const dataDir = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "test-results/siteveriq-data");

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:3000", trace: "off", screenshot: "only-on-failure" },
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
      command: `${python} -m uvicorn demo_shop.app:app --host 127.0.0.1 --port 8100 --log-level warning`,
      cwd: backend,
      url: "http://127.0.0.1:8100/__fixture/defects",
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `${python} -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port 8000 --log-level warning`,
      cwd: backend,
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: !process.env.CI,
      env: {
        SITEVERIQ_DATA_DIR: dataDir,
        SITEVERIQ_ALLOWED_PRIVATE_TARGETS: "127.0.0.1:8100",
        SITEVERIQ_AI_PROVIDER: "none",
        // Emails stay in the local outbox, readable by the tests. Never enable on a real deployment.
        SITEVERIQ_MAIL_BACKEND: "outbox",
        SITEVERIQ_DEV_OUTBOX: "true",
        SITEVERIQ_PUBLIC_URL: "http://127.0.0.1:3000",
        // The suite runs more fixture runs in one organization than a real trial allows.
        SITEVERIQ_TRIAL_RUNS: "200",
        // Lets the monitoring spec run consecutive manual checks (production default: 60 s).
        SITEVERIQ_MONITOR_COOLDOWN_S: "1",
        // The landing page's live demo; reconcile.spec.ts records a synthetic run for it and removes it again.
        SITEVERIQ_SHOWCASE: "true",
      },
    },
    {
      command: "npx next start -p 3000 -H 127.0.0.1",
      url: "http://127.0.0.1:3000/",
      reuseExistingServer: !process.env.CI,
    },
  ],
});
