/**
 * verify-pms: core business path smoke acceptance (real browser).
 * Evidence: screenshots (+ optional RECORD_VIDEO=1 webm) under artifacts/verify-pms/.
 *
 * Hard asserts (entire run):
 * - 0 uncaught pageerror
 * - 0 React ErrorBoundary / white screen
 * - 0 unexpected API 5xx or 422
 *
 * Coverage:
 * - 原有 13 条冒烟（登录 + 主导航 + 11 业务页）
 * - 新合入 IPO 合规页 + 外部审计只读授权签发/吊销闭环
 */
import { expect, test } from "playwright/test";
import { login } from "./helpers/test-helpers.js";
import { attachHardGuards, visitAndAssert } from "./helpers/verify-guards.js";
import fs from "node:fs";
import path from "node:path";

const ARTIFACTS =
  process.env.VERIFY_ARTIFACTS_DIR ||
  path.resolve(process.cwd(), "..", "artifacts", "verify-pms");

/** 原有核心业务看板（保持全绿） */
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

/** IPO 合规核心页（真后端 + 真前端） */
const IPO_PAGES = [
  {
    path: "/finance/erp-connector",
    shot: "erp-connector",
    expectText: /ERP 数据接口与清洗/,
  },
  {
    path: "/finance/revenue-compliance",
    shot: "revenue-compliance",
    expectText: /IPO 收入确认合规/,
  },
  {
    path: "/finance/inventory-compliance",
    shot: "inventory-compliance",
    expectText: /IPO 存货账实核查/,
  },
  {
    path: "/finance/voucher-evidence",
    shot: "voucher-evidence",
    expectText: /凭证外部证据勾稽/,
  },
  {
    path: "/finance/ai-evidence",
    shot: "ai-evidence",
    expectText: /AI 文档识别及证据关联/,
  },
  {
    path: "/finance/ipo-workpaper-hub",
    shot: "ipo-workpaper-hub",
    expectText: /发行人 IPO 合规总控台/,
  },
];

test.describe.configure({ mode: "serial" });

test.describe("verify-pms core flows", () => {
  test.beforeAll(() => {
    fs.mkdirSync(path.join(ARTIFACTS, "screenshots"), { recursive: true });
    fs.mkdirSync(path.join(ARTIFACTS, "reports"), { recursive: true });
  });

  test("login + main nav + core + IPO pages (hard guards)", async ({ page }) => {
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
    const nav = page.locator("nav, aside, [data-testid='sidebar'], .ant-layout-sider").first();
    await expect(nav).toBeVisible({ timeout: 30_000 });
    await page.screenshot({
      path: path.join(ARTIFACTS, "screenshots", "main-nav.png"),
      fullPage: true,
    });
    checklist.push({ step: "login_and_main_nav", ok: true });

    // 3) Legacy core business boards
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

    // 4) IPO compliance boards
    for (const pageDef of IPO_PAGES) {
      await visitAndAssert({
        page,
        state,
        expect,
        path: pageDef.path,
        shotName: pageDef.shot,
        artifactsDir: ARTIFACTS,
        expectText: pageDef.expectText,
      });
      checklist.push({ step: pageDef.shot, path: pageDef.path, ok: true });
    }

    // 5) External audit: issue one-time token + revoke lifecycle
    await issueAndRevokeExternalAuditGrant({ page, state, checklist });

    expect(state.pageErrors).toEqual([]);

    const report = {
      generated_at: new Date().toISOString(),
      mode: "full",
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

/**
 * 外部审计只读授权：真点击签发 → 断言明文令牌弹窗 → 吊销闭环
 */
async function issueAndRevokeExternalAuditGrant({ page, state, checklist }) {
  state.badResponses.length = 0;
  state.pageErrors.length = 0;

  await page.goto("/system/external-audit-access", { waitUntil: "domcontentloaded" });
  await page.waitForLoadState("load", { timeout: 30_000 }).catch(() => {});
  await page
    .getByText(/权限验证中|正在进入工作台|正在核对权限|^Loading\.\.\.$/)
    .first()
    .waitFor({ state: "hidden", timeout: 60_000 })
    .catch(() => {});
  const auditPage = page.getByTestId("external-audit-access-page");
  await expect(auditPage).toBeVisible({ timeout: 30_000 });
  await expect(
    auditPage.getByRole("heading", { name: "外部审计访问授权" })
  ).toBeVisible();
  await page.screenshot({
    path: path.join(ARTIFACTS, "screenshots", "external-audit-access.png"),
    fullPage: true,
  });

  const orgName = `E2E审计机构_${Date.now()}`;
  const visitorName = "E2E访客";
  const visitorEmail = `e2e.auditor.${Date.now()}@example.com`;

  await page.getByTestId("issue-grant-btn").click();
  const dialog = page.getByTestId("issue-grant-dialog");
  await expect(dialog).toBeVisible();

  await dialog.locator("label").filter({ hasText: "机构名称" }).locator("input").fill(orgName);
  await dialog.locator("label").filter({ hasText: "访客姓名" }).locator("input").fill(visitorName);
  await dialog.locator('input[type="email"]').fill(visitorEmail);
  await dialog.getByRole("button", { name: "签发" }).click();

  const tokenDialog = page.getByTestId("issued-token-dialog");
  await expect(tokenDialog).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("issued-token-warning")).toContainText(/仅展示一次|明文/);
  const tokenValue = (await page.getByTestId("issued-token-value").innerText()).trim();
  expect(tokenValue.length, "issued raw token should be non-empty").toBeGreaterThan(8);
  await expect(page.getByTestId("copy-issued-token-btn")).toBeVisible();
  await expect(page.getByTestId("copy-issued-token-btn")).toContainText("一键复制");

  await page.screenshot({
    path: path.join(ARTIFACTS, "screenshots", "external-audit-token-dialog.png"),
    fullPage: true,
  });

  await page.getByTestId("dismiss-issued-token-btn").click();
  await expect(tokenDialog).toHaveCount(0);

  const grantRow = auditPage.locator("table tbody tr").filter({ hasText: orgName }).first();
  await expect(grantRow).toBeVisible({ timeout: 15_000 });
  await expect(grantRow).toContainText("ACTIVE");

  await grantRow.getByRole("button", { name: "吊销" }).click();
  await expect(auditPage.getByText("授权已吊销")).toBeVisible({ timeout: 15_000 });
  await expect(grantRow).toContainText("REVOKED");

  await page.screenshot({
    path: path.join(ARTIFACTS, "screenshots", "external-audit-revoked.png"),
    fullPage: true,
  });

  expect(state.pageErrors, `pageerror: ${state.pageErrors.join(" | ")}`).toEqual([]);
  expect(
    state.badResponses,
    `API 5xx/422: ${JSON.stringify(state.badResponses)}`
  ).toEqual([]);

  checklist.push({
    step: "external-audit-access",
    path: "/system/external-audit-access",
    ok: true,
    token_len: tokenValue.length,
    revoked: true,
  });
}
