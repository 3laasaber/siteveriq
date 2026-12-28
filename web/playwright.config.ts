import { defineConfig } from "@playwright/test";
import path from "node:path";
import { AUTH_FILE } from "./e2e/helpers";

const backend = path.resolve(__dirname, "../backend");
const python = process.env.SITEVERIQ_PYTHON ?? path.join(backend, ".venv/bin/python");
/** Ports can be moved so that two checkouts can run the suite on one machine. */
const PORTS = {
  web: Number(process.env.SITEVERIQ_E2E_WEB_PORT ?? 3000),
  api: Number(process.env.SITEVERIQ_E2E_API_PORT ?? 8000),
  shop: Number(process.env.SITEVERIQ_E2E_SHOP_PORT ?? 8100),
};
const WEB = `http://127.0.0.1:${PORTS.web}`;
const API = `http://127.0.0.1:${PORTS.api}`;
const dataDir = process.env.SITEVERIQ_E2E_DATA_DIR ?? path.join(__dirname, "test-results/siteveriq-data");

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: WEB, trace: "off", screenshot: "only-on-failure" },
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
      command: `${python} -m uvicorn demo_shop.app:app --host 127.0.0.1 --port ${PORTS.shop} --log-level warning`,
      cwd: backend,
      url: `http://127.0.0.1:${PORTS.shop}/__fixture/defects`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `${python} -m uvicorn siteveriq.api:app_factory --factory --host 127.0.0.1 --port ${PORTS.api} --log-level warning`,
      cwd: backend,
      url: `${API}/api/health`,
      reuseExistingServer: !process.env.CI,
      env: {
        SITEVERIQ_DATA_DIR: dataDir,
        SITEVERIQ_ALLOWED_PRIVATE_TARGETS: `127.0.0.1:${PORTS.shop}`,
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
