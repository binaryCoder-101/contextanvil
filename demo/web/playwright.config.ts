import { defineConfig, devices } from "@playwright/test";

/** Other ports help if something else already runs on these. */
const port = (name: string, usual: number) => Number(process.env[name] || usual);
const API_PORT = port("API_PORT", 8000);
const SITE = `http://localhost:${port("SITE_PORT", 3000)}`;
const SERVER_SITE = `http://localhost:${port("SERVER_SITE_PORT", 3002)}`;

const desktop = { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } };

/**
 * Runs against the built site, twice: as visitors get it, with stored examples only
 * (`npm run build`), and with the demo API (`npm run build:server`) for what needs one. No keys.
 */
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
    { name: "desktop", use: desktop, grepInvert: /@server/ },
    { name: "phone", use: { ...devices["Pixel 7"] }, grep: /@phone/, grepInvert: /@server/ },
    { name: "server", use: { ...desktop, baseURL: SERVER_SITE }, grep: /@server/ },
    {
      name: "server phone",
      use: { ...devices["Pixel 7"], baseURL: SERVER_SITE },
      grep: /(?=.*@server)(?=.*@phone)/,
    },
  ],
  webServer: [
    {
      command: `uv run --group demo uvicorn demo.api.main:app --port ${API_PORT} --no-access-log`,
      cwd: "../..",
      url: `http://localhost:${API_PORT}/health`,
      env: { OPENAI_API_KEY: "", ALLOWED_ORIGINS: SERVER_SITE }, // no test may ever spend money
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: `npm run start -- --port ${new URL(SITE).port}`,
      url: SITE,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `npm run start -- --port ${new URL(SERVER_SITE).port}`,
      url: SERVER_SITE,
      env: { NEXT_DIST_DIR: ".next-server" },
      reuseExistingServer: !process.env.CI,
    },
  ],
});
