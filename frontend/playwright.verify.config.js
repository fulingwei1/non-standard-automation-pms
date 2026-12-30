import { defineConfig, devices } from "playwright/test";
import path from "node:path";

const baseURL = process.env.VERIFY_BASE_URL || "http://127.0.0.1:5173";
const artifactsDir =
  process.env.VERIFY_ARTIFACTS_DIR ||
  path.resolve(process.cwd(), "..", "artifacts", "verify-pms");
const recordVideo = process.env.RECORD_VIDEO === "1";

/**
 * Dedicated config for verify-pms acceptance.
 * Servers are managed by scripts/run_browser_verification.sh (temp SQLite + vite dev proxy).
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/verify-core-flows.spec.js",
  timeout: 600_000,
  expect: { timeout: 30_000 },
  retries: 0,
  workers: 1,
  fullyParallel: false,
  reporter: [
    ["list"],
    ["json", { outputFile: path.join(artifactsDir, "reports", "playwright-results.json") }],
    ["html", { outputFolder: path.join(artifactsDir, "reports", "html"), open: "never" }],
  ],
  outputDir: path.join(artifactsDir, "test-results"),
  use: {
    baseURL,
    ...devices["Desktop Chrome"],
    headless: true,
    viewport: { width: 1440, height: 900 },
    screenshot: "on",
    video: recordVideo ? "on" : "off",
    trace: "retain-on-failure",
    navigationTimeout: 120_000,
    actionTimeout: 30_000,
  },
  // webServer intentionally omitted — shell orchestrates backend + frontend lifecycle
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
