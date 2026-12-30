/**
 * verify-pms: core business path smoke acceptance (real browser).
 * Evidence: screenshots (+ optional RECORD_VIDEO=1 webm) under artifacts/verify-pms/.
 *
 * Hard asserts (entire run):
 * - 0 uncaught pageerror
 * - 0 React ErrorBoundary / white screen
 * - 0 unexpected API 5xx or 422
 */
import { expect, test } from "playwright/test";
import { login } from "./helpers/test-helpers.js";
import { attachHardGuards, visitAndAssert } from "./helpers/verify-guards.js";
import fs from "node:fs";
import path from "node:path";

const ARTIFACTS =
  process.env.VERIFY_ARTIFACTS_DIR ||
  path.resolve(process.cwd(), "..", "artifacts", "verify-pms");

const CORE_PAGES = [
  { path: "/presales/workbench", shot: "presales-workbench" },
  { path: "/presales/lifecycle", shot: "presales-lifecycle" },
  { path: "/presales/document-suite", shot: "document-suite" },
  { path: "/engineering/module-library", shot: "module-library" },
  { path: "/engineering/module-analytics", shot: "module-analytics" },
  { path: "/finance/cashflow-risk", shot: "cashflow-risk" },
  { path: "/finance/margin-waterfall", shot: "margin-waterfall" },
  { path: "/supply-chain/kit-readiness", shot: "kit-readiness" },
  { path: "/supply-chain/outsourcing-iqc", shot: "outsourcing-iqc" },
  { path: "/resources/capacity-load", shot: "capacity-load" },
  { path: "/service/warranty-spare-parts", shot: "warranty-spare-parts" },
];

test.describe.configure({ mode: "serial" });

test.describe("verify-pms core flows", () => {
  test.beforeAll(() => {
    fs.mkdirSync(path.join(ARTIFACTS, "screenshots"), { recursive: true });
    fs.mkdirSync(path.join(ARTIFACTS, "reports"), { recursive: true });
  });

  test("login + main nav + core pages (hard guards)", async ({ page }) => {
    const state = attachHardGuards(page);
    const checklist = [];

    // 1) Login page renders
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.getByPlaceholder("请输入用户名")).toBeVisible();
    await expect(page.getByPlaceholder("请输入密码")).toBeVisible();
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "login.png"),
      fullPage: true,
    });
    await expect(page.getByText(/页面出了点问题/)).toHaveCount(0);
    checklist.push({ step: "login_page", ok: true });

    // 2) Login + main nav / workstation / workbench
    await login(page, "admin", "admin123");
    await page.waitForLoadState("networkidle", { timeout: 60_000 }).catch(() => {});
    await expect(page).toHaveURL(/dashboard|workstation|workbench/);
    // Sidebar / main shell should be present
    const nav = page.locator("nav, aside, [data-testid='sidebar'], .ant-layout-sider").first();
    await expect(nav).toBeVisible({ timeout: 30_000 });
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "main-nav.png"),
      fullPage: true,
    });
    checklist.push({ step: "login_and_main_nav", ok: true });

    // 3–4) Core business boards
    for (const pageDef of CORE_PAGES) {
      await visitAndAssert({
        page,
        state,
        expect,
        path: pageDef.path,
        shotName: pageDef.shot,
        artifactsDir: ARTIFACTS,
      });
      checklist.push({ step: pageDef.shot, path: pageDef.path, ok: true });
    }

    // Final hard assert on cumulative pageerrors (badResponses already cleared per page)
    expect(state.pageErrors).toEqual([]);

    const report = {
      generated_at: new Date().toISOString(),
      record_video: process.env.RECORD_VIDEO === "1",
      artifacts_dir: ARTIFACTS,
      checklist,
      verdict: "PASS",
      criteria: {
        pageerror: 0,
        error_boundary: 0,
        api_5xx_or_422: 0,
      },
    };
    fs.writeFileSync(
      path.join(ARTIFACTS, "reports", "acceptance-report.json"),
      JSON.stringify(report, null, 2)
    );
  });
});
