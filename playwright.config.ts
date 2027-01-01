import { defineConfig, devices } from "@playwright/test";

const PORT = 3100;
export const E2E_BASE_URL = `http://127.0.0.1:${PORT}`;
const API_PORT = 8100;
export const ADMIN_PORT = 5174;
export const E2E_REVALIDATE_SECRET = "e2e-revalidate-secret-0123456789";
const E2E_SESSION_SECRET = "e2e-only-secret-e2e-only-secret-0123456789";
export const TEST_DATABASE_URL =
  process.env.TEST_DATABASE_URL ?? "postgres://127.0.0.1:5432/hsp_giftos_test";

// Fail fast instead of silently letting an E2E run reset or write to a production/development database.
const TEST_DB_NAME = new URL(TEST_DATABASE_URL).pathname.replace(/^\//, "");
if (!/^(?:hsp_giftos_test(?:_ci(?:_[0-9]{1,6})?|_local(?:_[a-f0-9]{1,12})?)?|hsp_mart_release_verify_20261229)$/.test(TEST_DB_NAME)) {
  throw new Error(`Refusing E2E run against non-disposable database '${TEST_DB_NAME}'. Set TEST_DATABASE_URL to an approved disposable test database.`);
}

export const E2E_WEBHOOK_SECRET = "e2e-razorpay-webhook-secret";
export const E2E_CRON_SECRET = "e2e-cron-secret-value";

// E2E_BROWSERS=chromium,firefox,webkit selects browsers (default chromium only, to keep the serial suite fast).
// Several browsers in ONE run share the test database (reset once), so one browser's data leaks into the next;
// `npm run test:e2e:all-browsers` runs each browser as its own pass instead.
const BROWSERS = (process.env.E2E_BROWSERS ?? "chromium").split(",").map((b) => b.trim());
const ALL_PROJECTS = [
  { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  { name: "firefox", use: { ...devices["Desktop Firefox"] } },
  { name: "webkit", use: { ...devices["Desktop Safari"] } },
];
// E2E_PROD=1 runs the storefront from a production build (next build + next start) instead of the dev server,
// which compiles each page on first visit and can exceed test timeouts on a loaded machine.
const NEXT_COMMAND = process.env.E2E_PROD === "1"
  ? `npx next build && npx next start --port ${PORT}`
  : `npx next dev --port ${PORT}`;

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: ALL_PROJECTS.filter((p) => BROWSERS.includes(p.name)),
  // FastAPI owns all data and business rules; Next.js renders the UI and forwards /api/* to it.
  webServer: [
    {
      command: process.env.E2E_API_COMMAND ?? `uv run --project backend uvicorn app.main:app --app-dir backend --port ${API_PORT} --timeout-keep-alive 75`,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      reuseExistingServer: process.env.E2E_REUSE_SERVER === "1",
      timeout: 120_000,
      env: {
        DATABASE_URL: TEST_DATABASE_URL,
        SESSION_SECRET: E2E_SESSION_SECRET,
        AUTH_DEV_OTP: "1",
        RAZORPAY_WEBHOOK_SECRET: E2E_WEBHOOK_SECRET,
        RETURN_WINDOW_DAYS: "0",
        CRON_SECRET: E2E_CRON_SECRET,
        RESELLER_INVOICE_DEMO_MODE: "1",
        UPLOAD_DIR: "../.uploads-e2e",
        NEXT_REVALIDATE_URL: `http://127.0.0.1:${PORT}/revalidate`,
        REVALIDATE_SECRET: E2E_REVALIDATE_SECRET,
      },
    },
    {
      // React admin portal (Vite), proxying /api to the same FastAPI instance.
      command: `node node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${ADMIN_PORT} --strictPort`,
      cwd: "admin",
      url: `http://127.0.0.1:${ADMIN_PORT}`,
      reuseExistingServer: process.env.E2E_REUSE_SERVER === "1",
      timeout: 120_000,
      env: { API_URL: `http://127.0.0.1:${API_PORT}`, STOREFRONT_URL: `http://127.0.0.1:${PORT}` },
    },
    {
      command: NEXT_COMMAND,
      url: `http://127.0.0.1:${PORT}/images/hsp-mart-logo.png`,
      reuseExistingServer: process.env.E2E_REUSE_SERVER === "1",
      timeout: process.env.E2E_PROD === "1" ? 600_000 : 180_000,
      env: {
        BACKEND_URL: `http://127.0.0.1:${API_PORT}`,
        ADMIN_APP_URL: `http://localhost:${ADMIN_PORT}`,
        SESSION_SECRET: E2E_SESSION_SECRET,
        REVALIDATE_SECRET: E2E_REVALIDATE_SECRET,
      },
    },
  ],
});
