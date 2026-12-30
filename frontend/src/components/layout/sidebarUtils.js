/**
 * Sidebar工具函数
 *
 * 默认：统一菜单结构 + 权限控制
 * 若角色在 navigation.js 有专属配置，优先使用专属菜单，避免落入杂乱默认菜单
 */

import { defaultNavGroups } from "./sidebarConfig";
import { getNavForRole, hasDedicatedNav } from "../../lib/roleConfig/navigation";
import { canAccessWorkbench } from "../../lib/workbenchAccess";
import {
  filterNavGroupsForDeployMode,
  getCachedRuntimeConfig,
} from "../../lib/deployMode";

/**
 * 过滤导航组（组级 roles + 工作台 hideWhenDenied）
 */
export function filterNavItemsByRole(
  navGroups,
  role,
  isSuperuser = false,
  { user = null, permissions = [] } = {},
) {
  if (isSuperuser) {
    return navGroups;
  }

  const effectiveUser = user || { role, roles: role ? [role] : [] };

  return navGroups
    .map((group) => {
      if (group.roles && group.roles.length > 0 && !group.permission) {
        const roleMatches = group.roles.some(
          (r) => String(r).toLowerCase() === String(role || "").toLowerCase(),
        );
        if (!roleMatches) {
          return null;
        }
      }

      if (!group.items || group.items.length === 0) {
        return null;
      }

      const items = group.items
        .map((item) => filterNavItem(item, effectiveUser, permissions))
        .filter(Boolean);

      if (items.length === 0) {
        return null;
      }

      return { ...group, items };
    })
    .filter((group) => group !== null);
}

function filterNavItem(item, user, permissions) {
  if (!item) return null;

  if (item.hideWhenDenied || item.workbenchKey) {
    const key =
      item.workbenchKey ||
      (item.path === "/workbench/pm"
        ? "pm"
        : item.path === "/workbench/engineer"
          ? "engineer"
          : item.path === "/workbench/executive"
            ? "executive"
            : null);
    if (key && !canAccessWorkbench(user, permissions, key)) {
      return null;
    }
  }

  if (Array.isArray(item.children) && item.children.length > 0) {
    const children = item.children
      .map((child) => filterNavItem(child, user, permissions))
      .filter(Boolean);
    if (children.length === 0 && item.hideWhenDenied) {
      return null;
    }
    return { ...item, children };
  }

  return item;
}

/**
 * 获取导航组：专属角色菜单优先，否则默认权限菜单
 * 在 ipo_standalone 部署模式下强制收敛为 8 大 IPO + 最小系统入口
 */
export function getNavGroupsForRole(role, isSuperuser = false, deployConfig) {
  const config = deployConfig || getCachedRuntimeConfig();
  const filtered = filterNavGroupsForDeployMode(
    (() => {
      if (isSuperuser) {
        return defaultNavGroups;
      }
      const normalized = String(role || "").trim();
      if (hasDedicatedNav(normalized)) {
        return getNavForRole(normalized);
      }
      return defaultNavGroups;
    })(),
    config,
  );
  return filtered;
}
