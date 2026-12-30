/**
 * 双主题实拍：ipo_standalone 下截取浅色 / 深色关键页全屏 PNG
 * 输出目录优先 VERIFY_THEME_ARTIFACTS_DIR，默认 /opt/cursor/artifacts
 */
import { expect, test } from "playwright/test";
import { login } from "./helpers/test-helpers.js";
import { attachHardGuards, assertHardGuards } from "./helpers/verify-guards.js";
import fs from "node:fs";
import path from "node:path";

const ARTIFACTS =
  process.env.VERIFY_THEME_ARTIFACTS_DIR ||
  process.env.VERIFY_ARTIFACTS_DIR ||
  "/opt/cursor/artifacts";

async function ensureLightTheme(page) {
  await page.evaluate(() => {
    localStorage.setItem("pms-theme", "light");
    document.documentElement.classList.remove("dark");
    document.documentElement.dataset.theme = "light";
  });
}

async function ensureDarkTheme(page) {
  await page.evaluate(() => {
    localStorage.setItem("pms-theme", "dark");
    document.documentElement.classList.add("dark");
    document.documentElement.dataset.theme = "dark";
  });
}

test.describe.configure({ mode: "serial" });

test.describe("dual theme screenshots (ipo_standalone)", () => {
  test.beforeAll(() => {
    fs.mkdirSync(ARTIFACTS, { recursive: true });
  });

  test("capture hub / erp-rdm / audit-access light+dark", async ({ page }) => {
    const state = attachHardGuards(page);

    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await ensureLightTheme(page);
    await login(page, "admin", "admin123", {
      postLoginUrl: /ipo-workpaper-hub/,
    });

    await expect(page.getByText("3 步外挂接入引导")).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText("四大循环合规健康度总览")).toBeVisible();
    await expect(page.getByText("AI 证据识别关联")).toBeVisible();
    await page.screenshot({
      path: path.join(ARTIFACTS, "ipo_hub_light.png"),
      fullPage: true,
    });

    const toggle = page.getByTestId("theme-toggle");
    await expect(toggle).toBeVisible();
    await toggle.click();
    await expect
      .poll(async () =>
        page.evaluate(() => document.documentElement.classList.contains("dark")),
      )
      .toBe(true);
    await ensureDarkTheme(page);
    await page.waitForTimeout(500);
    await page.screenshot({
      path: path.join(ARTIFACTS, "ipo_hub_dark.png"),
      fullPage: true,
    });

    await ensureLightTheme(page);
    await page.goto("/finance/erp-connector/feishu-rdm", {
      waitUntil: "networkidle",
    });
    await ensureLightTheme(page);
    await expect(
      page.getByText(/飞书|RDM|研发工作台|ERP/).first(),
    ).toBeVisible({ timeout: 45_000 });
    await page.waitForTimeout(800);

    // 防回归：浅色模式下激活 Tab 不可白底白字；select/textarea 不可纯黑底
    const activeTab = page.getByRole("tab", { name: "飞书研发工作台" });
    await expect(activeTab).toHaveAttribute("aria-selected", "true");
    const tabColor = await activeTab.evaluate((el) => {
      const s = getComputedStyle(el);
      return { color: s.color, bg: s.backgroundColor, className: el.className };
    });
    const parseRgb = (v) => {
      const m = String(v).match(/rgba?\((\d+)[,\s]+(\d+)[,\s]+(\d+)/i);
      if (m) return [Number(m[1]), Number(m[2]), Number(m[3])];
      const nums = String(v).match(/(\d+(?:\.\d+)?)/g);
      return nums ? nums.slice(0, 3).map(Number) : [0, 0, 0];
    };
    const luminance = ([r, g, b]) => (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    const textLum = luminance(parseRgb(tabColor.color));
    const bgLum = luminance(parseRgb(tabColor.bg));
    expect(
      bgLum - textLum,
      `active tab contrast too low: color=${tabColor.color} bg=${tabColor.bg} class=${tabColor.className}`,
    ).toBeGreaterThan(0.35);
    expect(bgLum).toBeGreaterThan(0.85);

    const controls = page.locator("main select, main textarea");
    const controlCount = await controls.count();
    expect(controlCount).toBeGreaterThan(0);
    for (let i = 0; i < Math.min(controlCount, 8); i += 1) {
      const bg = await controls.nth(i).evaluate((el) => getComputedStyle(el).backgroundColor);
      expect(
        luminance(parseRgb(bg)),
        `light-mode control#${i} should not be near-black (got ${bg})`,
      ).toBeGreaterThan(0.7);
    }

    await page.screenshot({
      path: path.join(ARTIFACTS, "ipo_erp_rdm_light.png"),
      fullPage: true,
    });

    await page.goto("/system/external-audit-access", {
      waitUntil: "networkidle",
    });
    await ensureLightTheme(page);
    await expect(page.getByText(/外部审计|只读授权|签发/).first()).toBeVisible({
      timeout: 45_000,
    });
    await page.waitForTimeout(800);
    await page.screenshot({
      path: path.join(ARTIFACTS, "ipo_audit_access_light.png"),
      fullPage: true,
    });

    await assertHardGuards(page, state, expect);
  });
});
