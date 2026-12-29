/**
 * 三大角色工作台访问控制
 *
 * 同时支持：
 * 1) 角色码白名单（登录人角色并集）
 * 2) 后台配置的功能权限码（workbench:*）
 * 3) 超级管理员全量可见
 */

export const WORKBENCH_PERMISSIONS = {
  pm: "workbench:pm",
  engineer: "workbench:engineer",
  executive: "workbench:executive",
};

export const WORKBENCH_PATHS = {
  pm: "/workbench/pm",
  engineer: "/workbench/engineer",
  executive: "/workbench/executive",
};

/** 老板 / 高管 / PMO */
export const EXECUTIVE_ROLE_CODES = [
  "chairman",
  "CHAIRMAN",
  "gm",
  "GM",
  "vp",
  "VP",
  "vice_chairman",
  "VICE_CHAIRMAN",
  "PMO_DIR",
  "PMO_DIRECTOR",
  "pmo_dir",
  "pmo_director",
  "project_dept_manager",
  "PROJECT_DEPT_MANAGER",
];

/** 项目经理 */
export const PM_ROLE_CODES = ["pm", "PM", "pmc", "PMC"];

/** 研发与工程技术 */
export const ENGINEER_ROLE_CODES = [
  "rd_engineer",
  "RD_ENGINEER",
  "me_engineer",
  "ME_ENGINEER",
  "ee_engineer",
  "EE_ENGINEER",
  "sw_engineer",
  "SW_ENGINEER",
  "te_engineer",
  "TE_ENGINEER",
  "me_leader",
  "ME_LEADER",
  "ee_leader",
  "EE_LEADER",
  "te_leader",
  "TE_LEADER",
  "tech_dev_manager",
  "TECH_DEV_MANAGER",
  "me_dept_manager",
  "ME_DEPT_MANAGER",
  "ee_dept_manager",
  "EE_DEPT_MANAGER",
  "te_dept_manager",
  "TE_DEPT_MANAGER",
  // 数据库短码
  "ME",
  "EE",
  "SW",
  "DEBUG",
  "ENGINEER",
];

/** 系统管理员 */
export const ADMIN_ROLE_CODES = [
  "admin",
  "ADMIN",
  "super_admin",
  "SUPER_ADMIN",
];

const ROLE_SET_BY_KEY = {
  pm: PM_ROLE_CODES,
  engineer: ENGINEER_ROLE_CODES,
  executive: EXECUTIVE_ROLE_CODES,
};

function normalizeRoleToken(value) {
  if (!value) return "";
  if (typeof value === "object") {
    return String(value.role_code || value.role_name || value.code || "").trim();
  }
  return String(value).trim();
}

/**
 * 从用户对象提取全部角色码（并集，含主角色）
 */
export function getUserRoleCodes(user) {
  if (!user) return [];
  const codes = new Set();
  if (user.role) codes.add(normalizeRoleToken(user.role));
  if (user.role_code) codes.add(normalizeRoleToken(user.role_code));
  const list = Array.isArray(user.roles) ? user.roles : [];
  list.forEach((item) => {
    const code = normalizeRoleToken(item);
    if (code) codes.add(code);
  });
  return [...codes].filter(Boolean);
}

export function isAdminUser(user) {
  if (!user) return false;
  if (user.is_superuser) return true;
  const codes = getUserRoleCodes(user).map((c) => c.toLowerCase());
  return codes.some((c) => c === "admin" || c === "super_admin");
}

function roleMatches(userRoleCodes, allowedRoles) {
  if (!userRoleCodes?.length || !allowedRoles?.length) return false;
  const allowed = new Set(allowedRoles.map((r) => String(r).toLowerCase()));
  return userRoleCodes.some((code) => allowed.has(String(code).toLowerCase()));
}

function hasPermissionCode(permissions, code) {
  if (!code) return false;
  if (!Array.isArray(permissions)) return false;
  return permissions.includes(code);
}

/**
 * 是否可访问指定工作台
 * @param {'pm'|'engineer'|'executive'} key
 */
export function canAccessWorkbench(user, permissions, key) {
  if (!key || !WORKBENCH_PATHS[key]) return false;
  if (isAdminUser(user)) return true;

  const roleCodes = getUserRoleCodes(user);
  if (roleMatches(roleCodes, ROLE_SET_BY_KEY[key] || [])) {
    return true;
  }

  return hasPermissionCode(permissions, WORKBENCH_PERMISSIONS[key]);
}

/**
 * 用户可访问的工作台 key 列表（角色/权限并集）
 */
export function listAccessibleWorkbenches(user, permissions) {
  return ["executive", "pm", "engineer"].filter((key) =>
    canAccessWorkbench(user, permissions, key),
  );
}

/**
 * 登录后主工作台路径
 * 优先级：executive > pm > engineer > 传入的 fallback
 */
export function getPrimaryWorkbenchPath(user, permissions, fallback = "/workstation/management") {
  if (isAdminUser(user)) {
    // 管理员默认进管理台，但仍可通过菜单访问三大工作台
    return fallback || "/workstation/management";
  }
  const accessible = listAccessibleWorkbenches(user, permissions);
  if (accessible.includes("executive")) return WORKBENCH_PATHS.executive;
  if (accessible.includes("pm")) return WORKBENCH_PATHS.pm;
  if (accessible.includes("engineer")) return WORKBENCH_PATHS.engineer;
  return fallback;
}

/**
 * 从 localStorage 读取当前用户（供路由守卫使用）
 */
export function readStoredUser() {
  try {
    const raw = localStorage.getItem("user");
    if (!raw) return null;
    return JSON.parse(raw);
  } catch {
    return null;
  }
}
