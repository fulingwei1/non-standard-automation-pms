import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  DEPLOY_MODE_FULL,
  DEPLOY_MODE_IPO_STANDALONE,
  IPO_STANDALONE_DEFAULT_ROUTE,
  IPO_STANDALONE_NAV_GROUPS,
  clearRuntimeConfigCache,
  filterNavGroupsForDeployMode,
  getDefaultRoute,
  getStaticRuntimeConfig,
  isIpoStandaloneAllowedPath,
  isIpoStandaloneMode,
  normalizeDeployMode,
} from "../deployMode";
import { getNavGroupsForRole } from "../../components/layout/sidebarUtils";

describe("deployMode helpers", () => {
  beforeEach(() => {
    clearRuntimeConfigCache();
    vi.stubEnv("VITE_DEPLOY_MODE", "");
  });

  afterEach(() => {
    clearRuntimeConfigCache();
    vi.unstubAllEnvs();
  });

  it("normalizes deploy mode", () => {
    expect(normalizeDeployMode("ipo_standalone")).toBe(DEPLOY_MODE_IPO_STANDALONE);
    expect(normalizeDeployMode("IPO_STANDALONE")).toBe(DEPLOY_MODE_IPO_STANDALONE);
    expect(normalizeDeployMode("full")).toBe(DEPLOY_MODE_FULL);
    expect(normalizeDeployMode("unknown")).toBe(DEPLOY_MODE_FULL);
  });

  it("uses VITE_DEPLOY_MODE as static fallback for ipo_standalone", () => {
    vi.stubEnv("VITE_DEPLOY_MODE", "ipo_standalone");
    const cfg = getStaticRuntimeConfig();
    expect(cfg.deploy_mode).toBe(DEPLOY_MODE_IPO_STANDALONE);
    expect(cfg.default_route).toBe(IPO_STANDALONE_DEFAULT_ROUTE);
    expect(isIpoStandaloneMode(cfg)).toBe(true);
    expect(getDefaultRoute(cfg)).toBe(IPO_STANDALONE_DEFAULT_ROUTE);
  });

  it("defaults to full when VITE_DEPLOY_MODE unset", () => {
    const cfg = getStaticRuntimeConfig();
    expect(cfg.deploy_mode).toBe(DEPLOY_MODE_FULL);
    expect(isIpoStandaloneMode(cfg)).toBe(false);
  });

  it("allows IPO paths and rejects non-standard PMS paths in standalone", () => {
    expect(isIpoStandaloneAllowedPath("/finance/ipo-workpaper-hub")).toBe(true);
    expect(isIpoStandaloneAllowedPath("/finance/erp-connector")).toBe(true);
    expect(isIpoStandaloneAllowedPath("/system/external-audit-access")).toBe(true);
    expect(isIpoStandaloneAllowedPath("/presales/opportunities")).toBe(false);
    expect(isIpoStandaloneAllowedPath("/bom")).toBe(false);
    expect(isIpoStandaloneAllowedPath("/production/work-orders")).toBe(false);
  });
});

describe("ipo_standalone menu filtering", () => {
  afterEach(() => {
    clearRuntimeConfigCache();
    vi.unstubAllEnvs();
  });

  it("hides non-standard PMS menus and keeps 8 IPO modules", () => {
    const standaloneConfig = {
      deploy_mode: DEPLOY_MODE_IPO_STANDALONE,
      brand_name: "序川科技 · AI IPO 合规与尽调平台",
      default_route: IPO_STANDALONE_DEFAULT_ROUTE,
      enabled_modules: [],
    };

    const groups = filterNavGroupsForDeployMode(
      getNavGroupsForRole("admin", true, { deploy_mode: DEPLOY_MODE_FULL }),
      standaloneConfig,
    );

    const paths = groups.flatMap((g) => (g.items || []).map((i) => i.path));
    expect(paths).toEqual(
      expect.arrayContaining([
        "/finance/erp-connector",
        "/finance/revenue-compliance",
        "/finance/margin-waterfall",
        "/finance/inventory-compliance",
        "/finance/timesheet-cost-rd-bridge",
        "/finance/ai-evidence",
        "/finance/voucher-evidence",
        "/finance/ipo-workpaper-hub",
        "/system/external-audit-access",
      ]),
    );
    expect(paths).not.toContain("/presales/opportunities");
    expect(paths).not.toContain("/workbench/pm");
    expect(paths).not.toContain("/bom");
    expect(paths.some((p) => String(p || "").includes("/production"))).toBe(false);

    const labels = groups.map((g) => g.label);
    expect(labels).toEqual(
      IPO_STANDALONE_NAV_GROUPS.map((g) => g.label),
    );
  });

  it("getNavGroupsForRole returns IPO menu when deployConfig is standalone", () => {
    const groups = getNavGroupsForRole("finance", false, {
      deploy_mode: DEPLOY_MODE_IPO_STANDALONE,
    });
    const paths = groups.flatMap((g) => (g.items || []).map((i) => i.path));
    expect(paths).toContain("/finance/ipo-workpaper-hub");
    expect(paths).not.toContain("/workstation/management");
  });

  it("full mode keeps original navigation unchanged", () => {
    const groups = getNavGroupsForRole("admin", true, {
      deploy_mode: DEPLOY_MODE_FULL,
    });
    const labels = groups.map((g) => g.label);
    expect(labels.length).toBeGreaterThan(2);
    expect(labels).toContain("财务分析");
  });
});
