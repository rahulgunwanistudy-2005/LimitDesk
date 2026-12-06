import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const root = resolve("..");
const python = process.env.LIMITDESK_PYTHON ?? "python3";

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  use: {
    ...devices["Desktop Chrome"],
    baseURL: "http://127.0.0.1:8765",
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    { command: `"${python}" -m scripts.browser_server --port 8765`, cwd: root, url: "http://127.0.0.1:8765/api/session" },
    { command: `"${python}" -m scripts.browser_server --port 8766 --read-only`, cwd: root, url: "http://127.0.0.1:8766/api/session" },
  ],
});
