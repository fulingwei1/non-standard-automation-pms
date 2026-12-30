/**
 * Hard guards for verify-pms browser acceptance:
 * - 0 uncaught pageerror
 * - 0 React ErrorBoundary / white-screen markers
 * - 0 unexpected API 5xx / 422
 */

const ERROR_BOUNDARY_TEXT = /页面出了点问题|Something went wrong|Application Error/i;

/**
 * Attach page + response listeners. Call before navigation.
 * @param {import('playwright').Page} page
 */
export function attachHardGuards(page) {
  const state = {
    pageErrors: [],
    badResponses: [],
  };

  page.on("pageerror", (err) => {
    state.pageErrors.push(String(err && err.message ? err.message : err));
  });

  page.on("response", (response) => {
    const url = response.url();
    if (!url.includes("/api/")) {
      return;
    }
    const status = response.status();
    if (status >= 500 || status === 422) {
      state.badResponses.push({ status, url, method: response.request().method() });
    }
  });

  return state;
}

/**
 * Assert hard guards after a flow/page visit.
 * @param {import('playwright').Page} page
 * @param {ReturnType<typeof attachHardGuards>} state
 * @param {import('playwright').expect} expect
 */
export async function assertHardGuards(page, state, expect) {
  expect(state.pageErrors, `uncaught pageerror: ${state.pageErrors.join(" | ")}`).toEqual([]);
  expect(
    state.badResponses,
    `unexpected API 5xx/422: ${JSON.stringify(state.badResponses)}`
  ).toEqual([]);

  const boundary = page.getByText(ERROR_BOUNDARY_TEXT);
  await expect(boundary, "React ErrorBoundary / crash UI visible").toHaveCount(0);

  // White-screen heuristic: root should have meaningful content after login routes
  const bodyText = (await page.locator("body").innerText()).trim();
  expect(bodyText.length, "possible white screen (empty body)").toBeGreaterThan(20);
}

/**
 * Visit a path, wait for settle, screenshot, then assert guards.
 * @param {object} opts
 * @param {import('playwright').Page} opts.page
 * @param {ReturnType<typeof attachHardGuards>} opts.state
 * @param {import('playwright').expect} opts.expect
 * @param {string} opts.path
 * @param {string} opts.shotName
 * @param {string} [opts.artifactsDir]
 * @param {RegExp|string} [opts.expectText] optional landmark text that must be visible
 */
export async function visitAndAssert({
  page,
  state,
  expect,
  path,
  shotName,
  artifactsDir,
  expectText,
}) {
  // Reset per-page API errors so earlier pages do not poison later ones
  state.badResponses.length = 0;
  state.pageErrors.length = 0;

  await page.goto(path, { waitUntil: "domcontentloaded" });
  // Do NOT wait for networkidle: shell polls notifications/approvals forever.
  await page.waitForLoadState("load", { timeout: 30_000 }).catch(() => {});
  // Give React/lazy route a beat to paint / throw / finish first API wave
  await page.waitForTimeout(800);
  // Route guards / first data wave: wait out transient placeholders before screenshot.
  await page
    .getByText(/权限验证中|正在进入工作台|正在核对权限|^Loading\.\.\.$/)
    .first()
    .waitFor({ state: "hidden", timeout: 60_000 })
    .catch(() => {});
  await page.waitForTimeout(800);

  if (expectText) {
    await expect(page.getByText(expectText).first()).toBeVisible({ timeout: 30_000 });
  }

  if (artifactsDir) {
    await page.screenshot({
      path: `${artifactsDir}/screenshots/${shotName}.png`,
      fullPage: true,
    });
  }

  await assertHardGuards(page, state, expect);
}
