import { defineConfig, devices } from "@playwright/test";

const API = "http://localhost:8000";
const SITE = "http://localhost:3000";

/** Runs against the built site (`npm run build` first) and the real demo API, without any key. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  // Several tests watch how smoothly something moves. Too many browsers at once make that unfair.
  workers: process.env.CI ? undefined : "25%",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: { baseURL: SITE, trace: "retain-on-failure" },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    { name: "phone", use: { ...devices["Pixel 7"] }, grep: /@phone/ },
  ],
  webServer: [
    {
      command: "uv run --group demo uvicorn demo.api.main:app --port 8000 --no-access-log",
      cwd: "../..",
      url: `${API}/health`,
      env: { OPENAI_API_KEY: "" }, // no test may ever spend money
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: "npm run start",
      url: SITE,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
