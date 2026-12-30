/**
 * 部署模式（full / ipo_standalone）
 * - 优先读取后端 GET /api/runtime-config
 * - 支持 VITE_DEPLOY_MODE 作为构建时 / 静态兜底
 */

export const DEPLOY_MODE_FULL = "full";
export const DEPLOY_MODE_IPO_STANDALONE = "ipo_standalone";

export const IPO_STANDALONE_DEFAULT_ROUTE = "/finance/ipo-workpaper-hub";
export const DEFAULT_BRAND_FULL = "非标自动化项目管理系统";
export const DEFAULT_BRAND_IPO_STANDALONE = "序川科技 · AI IPO 合规与尽调平台";

/** 轻模式侧边栏允许展示的路径（精确或前缀） */
export const IPO_STANDALONE_ALLOWED_PATHS = [
  "/finance/erp-connector",
  "/finance/revenue-compliance",
  "/finance/margin-waterfall",
  "/finance/inventory-compliance",
  "/finance/timesheet-cost-rd-bridge",
  "/rd-cost",
  "/rd-cost-isolation",
  "/rd-tax-ledger",
  "/rd-prototype-ledger",
  "/rd-scrap-disposal-ledger",
  "/integrations/feishu",
  "/finance/ai-evidence",
  "/finance/voucher-evidence",
  "/finance/ipo-workpaper-hub",
  "/system/external-audit-access",
  "/system/account-permission-center",
  "/system/organization-center",
  "/settings",
  "/personal/my-performance",
];

/** 轻模式菜单结构（8 大 IPO + 最小系统入口） */
export const IPO_STANDALONE_NAV_GROUPS = [
  {
    label: "IPO 合规与尽调",
    items: [
      {
        name: "迎检总控台",
        path: "/finance/ipo-workpaper-hub",
        icon: "Shield",
        permission: "finance:ipo_workpaper:read",
        permissionLabel: "发行人IPO合规总控台",
      },
      {
        name: "ERP数据接口与清洗",
        path: "/finance/erp-connector",
        icon: "Database",
        permission: "finance:erp_connector:read",
        permissionLabel: "ERP数据接口与清洗",
      },
      {
        name: "收入真实性核查",
        path: "/finance/revenue-compliance",
        icon: "FileCheck",
        permission: "finance:revenue_compliance:read",
        permissionLabel: "IPO收入确认合规",
      },
      {
        name: "项目成本与毛利核查",
        path: "/finance/margin-waterfall",
        icon: "TrendingDown",
        permission: "finance:margin_waterfall:read",
        permissionLabel: "毛利瀑布穿透与终验复盘",
      },
      {
        name: "存货账实核查",
        path: "/finance/inventory-compliance",
        icon: "PackageSearch",
        permission: "finance:inventory_compliance:read",
        permissionLabel: "IPO存货账实核查",
      },
      {
        name: "研发费用核查",
        path: "/finance/timesheet-cost-rd-bridge",
        icon: "Calculator",
        permission: "cost:manage",
        permissionLabel: "工时成本与研发归集联动",
      },
      {
        name: "飞书 RDM 对接",
        path: "/finance/erp-connector/feishu-rdm",
        icon: "Lightbulb",
        permission: "finance:erp_connector:read",
        permissionLabel: "飞书研发工作台数据接入",
      },
      {
        name: "飞书消息通知",
        path: "/integrations/feishu",
        icon: "Bell",
        permission: "feishu:config",
        permissionLabel: "飞书消息通知",
      },
      {
        name: "AI文档识别与证据关联",
        path: "/finance/ai-evidence",
        icon: "FileSearch",
        permission: "finance:ai_evidence:read",
        permissionLabel: "AI文档识别及证据关联",
      },
      {
        name: "凭证↔外部证据勾稽",
        path: "/finance/voucher-evidence",
        icon: "ShieldAlert",
        permission: "finance:voucher_evidence:read",
        permissionLabel: "凭证外部证据勾稽",
      },
    ],
  },
  {
    label: "系统",
    items: [
      {
        name: "外部审计只读授权",
        path: "/system/external-audit-access",
        icon: "ShieldCheck",
        permission: "system:external_audit:read",
        permissionLabel: "外部审计访问授权",
      },
      {
        name: "账号权限中心",
        path: "/system/account-permission-center",
        icon: "Users",
        permissionAny: ["USER_VIEW", "ROLE_VIEW"],
        permissionLabel: "账号权限中心",
      },
      {
        name: "组织架构中心",
        path: "/system/organization-center",
        icon: "Building2",
        permissionAny: ["system:org:manage", "system:position:manage"],
        permissionLabel: "组织架构中心",
      },
      { name: "个人设置", path: "/settings", icon: "Settings" },
    ],
  },
];

const FALLBACK_FULL = {
  deploy_mode: DEPLOY_MODE_FULL,
  brand_name: DEFAULT_BRAND_FULL,
  default_route: "/",
  enabled_modules: [],
  app_name: DEFAULT_BRAND_FULL,
  app_version: "1.0.0",
};

const FALLBACK_IPO = {
  deploy_mode: DEPLOY_MODE_IPO_STANDALONE,
  brand_name: DEFAULT_BRAND_IPO_STANDALONE,
  default_route: IPO_STANDALONE_DEFAULT_ROUTE,
  enabled_modules: IPO_STANDALONE_NAV_GROUPS.flatMap((g) =>
    (g.items || []).map((item) => ({
      key: item.path,
      path: item.path,
      name: item.name,
    })),
  ),
  app_name: DEFAULT_BRAND_FULL,
  app_version: "1.0.0",
};

let cachedConfig = null;
let inflight = null;

export function normalizeDeployMode(value) {
  const mode = String(value || "").trim().toLowerCase();
  if (mode === DEPLOY_MODE_IPO_STANDALONE) return DEPLOY_MODE_IPO_STANDALONE;
  return DEPLOY_MODE_FULL;
}

export function getViteDeployModeFallback() {
  const raw =
    typeof import.meta !== "undefined" && import.meta.env
      ? import.meta.env.VITE_DEPLOY_MODE
      : undefined;
  return normalizeDeployMode(raw || DEPLOY_MODE_FULL);
}

export function getStaticRuntimeConfig() {
  const mode = getViteDeployModeFallback();
  return mode === DEPLOY_MODE_IPO_STANDALONE
    ? { ...FALLBACK_IPO }
    : { ...FALLBACK_FULL };
}

export function isIpoStandaloneMode(config = cachedConfig) {
  const mode = config?.deploy_mode || getViteDeployModeFallback();
  return normalizeDeployMode(mode) === DEPLOY_MODE_IPO_STANDALONE;
}

export function getBrandName(config = cachedConfig) {
  if (config?.brand_name) return config.brand_name;
  return isIpoStandaloneMode(config)
    ? DEFAULT_BRAND_IPO_STANDALONE
    : DEFAULT_BRAND_FULL;
}

export function getDefaultRoute(config = cachedConfig) {
  if (config?.default_route) return config.default_route;
  return isIpoStandaloneMode(config) ? IPO_STANDALONE_DEFAULT_ROUTE : "/";
}

export function isIpoStandaloneAllowedPath(pathname) {
  if (!pathname) return false;
  if (pathname === "/" || pathname === "/login") return true;
  return IPO_STANDALONE_ALLOWED_PATHS.some(
    (allowed) => pathname === allowed || pathname.startsWith(`${allowed}/`),
  );
}

/**
 * 轻模式菜单：仅保留 IPO 导航；full 模式原样返回
 */
export function filterNavGroupsForDeployMode(navGroups, config = cachedConfig) {
  if (!isIpoStandaloneMode(config)) {
    return navGroups;
  }
  return IPO_STANDALONE_NAV_GROUPS.map((group) => ({
    ...group,
    items: [...(group.items || [])],
  }));
}

export function getCachedRuntimeConfig() {
  return cachedConfig || getStaticRuntimeConfig();
}

export function clearRuntimeConfigCache() {
  cachedConfig = null;
  inflight = null;
}

/**
 * 拉取后端运行时配置；失败时回退到 VITE_DEPLOY_MODE / full
 */
export async function fetchRuntimeConfig({ force = false } = {}) {
  if (!force && cachedConfig) return cachedConfig;
  if (!force && inflight) return inflight;

  inflight = (async () => {
    const fallback = getStaticRuntimeConfig();
    try {
      const resp = await fetch("/api/runtime-config", {
        method: "GET",
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!resp.ok) {
        cachedConfig = fallback;
        return cachedConfig;
      }
      const data = await resp.json();
      cachedConfig = {
        deploy_mode: normalizeDeployMode(data?.deploy_mode),
        brand_name:
          (data?.brand_name && String(data.brand_name).trim()) ||
          fallback.brand_name,
        default_route:
          data?.default_route ||
          (normalizeDeployMode(data?.deploy_mode) === DEPLOY_MODE_IPO_STANDALONE
            ? IPO_STANDALONE_DEFAULT_ROUTE
            : "/"),
        enabled_modules: Array.isArray(data?.enabled_modules)
          ? data.enabled_modules
          : fallback.enabled_modules,
        app_name: data?.app_name || fallback.app_name,
        app_version: data?.app_version || fallback.app_version,
      };
      return cachedConfig;
    } catch {
      cachedConfig = fallback;
      return cachedConfig;
    } finally {
      inflight = null;
    }
  })();

  return inflight;
}
