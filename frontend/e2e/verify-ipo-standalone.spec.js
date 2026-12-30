/**
 * verify-pms: ipo_standalone 轻模式真浏览器验收
 * 需以 APP_DEPLOY_MODE=ipo_standalone 启动后端（由 run_browser_verification.sh 编排）。
 *
 * 断言：
 * - /api/runtime-config 返回 ipo_standalone + 轻模式品牌名
 * - 登录后落到 /finance/ipo-workpaper-hub，并展示「3 步外挂接入引导」
 * - 侧边栏隐藏非标 PMS 专属菜单，仅展示 IPO / 最小系统入口
 * - 直接访问被隐藏路径时友好重定向回迎检总控台
 */
import { expect, test } from "playwright/test";
import { login } from "./helpers/test-helpers.js";
import { attachHardGuards, assertHardGuards } from "./helpers/verify-guards.js";
import fs from "node:fs";
import path from "node:path";

const ARTIFACTS =
  process.env.VERIFY_ARTIFACTS_DIR ||
  path.resolve(process.cwd(), "..", "artifacts", "verify-pms-ipo-standalone");

const HIDDEN_PMS_PATHS = [
  "/presales/workbench",
  "/presales/lifecycle",
  "/engineering/module-library",
  "/supply-chain/kit-readiness",
  "/resources/capacity-load",
];

const HIDDEN_MENU_LABELS = [/售前/, /商机/, /机加/, /装配/, /生产排程/, /方案设计/];
const IPO_MENU_LABELS = [
  /迎检总控台/,
  /ERP数据接口/,
  /收入真实性/,
  /存货账实/,
  /外部审计/,
];

test.describe.configure({ mode: "serial" });

test.describe("verify-pms ipo_standalone", () => {
  test.beforeAll(() => {
    fs.mkdirSync(path.join(ARTIFACTS, "screenshots"), { recursive: true });
    fs.mkdirSync(path.join(ARTIFACTS, "reports"), { recursive: true });
  });

  test("runtime-config + login hub + sidebar + hidden redirect", async ({
    page,
    request,
  }) => {
    const state = attachHardGuards(page);
    const checklist = [];

    // 1) runtime-config public API
    const cfgRes = await request.get("/api/runtime-config");
    expect(cfgRes.ok(), `runtime-config status ${cfgRes.status()}`).toBeTruthy();
    const cfg = await cfgRes.json();
    expect(cfg.deploy_mode).toBe("ipo_standalone");
    expect(String(cfg.brand_name || "")).toMatch(/IPO|序川|尽调/);
    expect(cfg.default_route).toBe("/finance/ipo-workpaper-hub");
    checklist.push({
      step: "runtime_config",
      ok: true,
      deploy_mode: cfg.deploy_mode,
      brand_name: cfg.brand_name,
    });

    // 2) Login page shows light-mode brand
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.getByPlaceholder("请输入用户名")).toBeVisible();
    await expect(page.getByText(/序川科技|IPO 合规|尽调平台/).first()).toBeVisible({
      timeout: 15_000,
    });
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "ipo-standalone-login.png"),
      fullPage: true,
    });
    checklist.push({ step: "login_brand", ok: true });

    // 3) Login lands on IPO hub with 3-step onboarding
    await login(page, "admin", "admin123", {
      postLoginUrl: /\/finance\/ipo-workpaper-hub/,
    });
    await expect(page).toHaveURL(/\/finance\/ipo-workpaper-hub/);
    await expect(page.getByText("发行人 IPO 合规总控台")).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("3 步外挂接入引导")).toBeVisible({ timeout: 15_000 });
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "ipo-standalone-hub.png"),
      fullPage: true,
    });
    checklist.push({ step: "login_to_hub_with_guide", ok: true });

    // 4) Sidebar: IPO menus visible, PMS-only menus hidden
    const sidebar = page.locator("nav, aside, [data-testid='sidebar']").first();
    await expect(sidebar).toBeVisible({ timeout: 15_000 });
    for (const label of IPO_MENU_LABELS) {
      await expect(sidebar.getByText(label).first()).toBeVisible();
    }
    for (const label of HIDDEN_MENU_LABELS) {
      await expect(sidebar.getByText(label)).toHaveCount(0);
    }
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "ipo-standalone-sidebar.png"),
      fullPage: true,
    });
    checklist.push({ step: "sidebar_ipo_only", ok: true });

    // 5) Hidden PMS paths redirect back to hub
    for (const hiddenPath of HIDDEN_PMS_PATHS) {
      state.badResponses.length = 0;
      state.pageErrors.length = 0;
      await page.goto(hiddenPath, { waitUntil: "domcontentloaded" });
      await page.waitForLoadState("load", { timeout: 30_000 }).catch(() => {});
      await expect(page).toHaveURL(/\/finance\/ipo-workpaper-hub/, {
        timeout: 30_000,
      });
      await expect(page.getByText("发行人 IPO 合规总控台")).toBeVisible({
        timeout: 30_000,
      });
      await assertHardGuards(page, state, expect);
      checklist.push({
        step: "hidden_path_redirect",
        from: hiddenPath,
        ok: true,
      });
    }

    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "ipo-standalone-redirect.png"),
      fullPage: true,
    });

    expect(state.pageErrors).toEqual([]);

    const report = {
      generated_at: new Date().toISOString(),
      mode: "ipo_standalone",
      record_video: process.env.RECORD_VIDEO === "1",
      artifacts_dir: ARTIFACTS,
      checklist,
      verdict: "PASS",
      criteria: {
        pageerror: 0,
        error_boundary: 0,
        api_5xx_or_422: 0,
        deploy_mode: "ipo_standalone",
      },
    };
    fs.writeFileSync(
      path.join(ARTIFACTS, "reports", "acceptance-report.json"),
      JSON.stringify(report, null, 2)
    );
  });
});
