import { useMemo, useState, useEffect } from "react";
import { useLocation } from "react-router-dom";
import { roleApi } from "../../services/api";
// 直接从模块导入，不走 services/api.js 的 barrel：那边 `export * from
// "./api/approvalCenter.js"` 和 `export { default as approvalApi } from
// "./api/approval.js"` 撞名，JS 的具名导出会覆盖掉通配符导出，从 barrel
// 拿到的 approvalApi 其实是 approval.js 的默认导出，没有 getCounts 方法
// （实测复现：TypeError: approvalApi.getCounts is not a function）。
import { approvalApi } from "../../services/api/approvalCenter";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "../../lib/utils";
import { useDebounce } from "../../hooks/useDebounce";
import { usePermission } from "../../hooks/usePermission";
import NavGroup from "./NavGroup";
import NavItem from "./NavItem";
import { getRoleInfo } from "../../lib/roleConfig";
import {
  Box,
  ChevronLeft,
  LogOut,
  User,
  Search,
  X
} from "lucide-react";

// Import from extracted modules
import { iconMap } from "./sidebarIcons";
import { filterNavItemsByRole, getNavGroupsForRole } from "./sidebarUtils";
import { useDeployMode } from "../../hooks/useDeployMode";
import { filterNavGroupsForDeployMode } from "../../lib/deployMode";

export function Sidebar({ collapsed = false, onToggle, onLogout, user }) {
  const location = useLocation();
  const shouldUseBackendNav = import.meta.env.VITE_ENABLE_BACKEND_NAV === "true";
  const { brandName, isIpoStandalone, config: deployConfig } = useDeployMode();

  // 获取权限检查函数与权限列表（用于工作台菜单隔离）
  const { hasPermission, permissions, isSuperuser: permissionIsSuperuser } = usePermission();

  // State for dynamic menu from backend
  const [dynamicNavGroups, setDynamicNavGroups] = useState(null);
  const [_menuLoading, setMenuLoading] = useState(false);

  // "审批中心"左侧菜单角标——原来是 sidebarConfig 里写死的固定值 "2"，不管
  // 实际有没有待办都一直显示，处理完也不会消失。这里接上真实数据：待我
  // 审批 + 未读抄送（跟审批中心页面自己统计的口径一致），全部处理完自动
  // 变 0 隐藏。轮询兜底，避免用户在审批中心操作后角标不及时更新。
  const [approvalBadgeCount, setApprovalBadgeCount] = useState(null);

  useEffect(() => {
    let active = true;

    const refreshApprovalBadge = () => {
      approvalApi.getCounts()
        .then((response) => {
          if (!active) {return;}
          const data = response.data?.data ?? response.data ?? {};
          const count = (data.pending || 0) + (data.unread_cc || 0);
          setApprovalBadgeCount(count);
        })
        .catch(() => {
          if (active) {setApprovalBadgeCount(null);}
        });
    };

    refreshApprovalBadge();
    const interval = setInterval(refreshApprovalBadge, 30000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  // Menu search state with debounce
  const [searchQuery, setSearchQuery] = useState("");
  const debouncedSearchQuery = useDebounce(searchQuery, 300);

  // Module collapse state (stored in localStorage)
  // Default: all groups expanded (false means not collapsed, i.e., expanded)
  const [collapsedGroups, setCollapsedGroups] = useState(() => {
    try {
      const saved = localStorage.getItem("sidebar_collapsed_groups");
      return saved ? JSON.parse(saved) : {};
    } catch {
      return {};
    }
  });

  // Favorite menu items (stored in localStorage)
  const [favorites, setFavorites] = useState(() => {
    try {
      const saved = localStorage.getItem("sidebar_favorites");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  // Get user role from localStorage if not provided - memoized
  const currentUser = useMemo(() => {
    try {
      return user || JSON.parse(localStorage.getItem("user") || "{}");
    } catch (e) {
      console.warn("Failed to parse user from localStorage:", e);
      return {};
    }
  }, [user]);

  const role = useMemo(() => {
    const hasUser =
      currentUser?.id ||
      currentUser?.username ||
      currentUser?.real_name ||
      currentUser?.name;
    if (!hasUser) {
      return "unknown";
    }
    if (currentUser?.role) {
      return currentUser.role;
    }
    if (currentUser?.role_code || currentUser?.role_name) {
      return currentUser.role_code || currentUser.role_name;
    }
    const roles = currentUser?.roles;
    if (Array.isArray(roles) && roles.length > 0) {
      const firstRole = roles[0];
      if (typeof firstRole === "string") {
        return firstRole;
      }
      return firstRole?.role_code || firstRole?.role_name || firstRole?.name;
    }
    return "unknown";
  }, [currentUser]);
  const isSuperuser = useMemo(
    () =>
      currentUser?.is_superuser === true ||
      currentUser?.isSuperuser === true ||
      permissionIsSuperuser === true,
    [currentUser, permissionIsSuperuser]
  );
  const roleInfo = useMemo(() => getRoleInfo(role), [role]);

  // Fetch dynamic menu from backend
  useEffect(() => {
    const fetchDynamicMenu = async () => {
      if (!shouldUseBackendNav) {
        return;
      }

      // Skip if no token (not logged in)
      const token = localStorage.getItem("token");
      if (!token) {
        return;
      }

      // 如果是演示账号，不调用真实API，直接使用默认菜单
      if (token.startsWith("demo_token_")) {
        console.log("[Sidebar] 演示账号，使用默认菜单");
        setMenuLoading(false);
        return;
      }

      setMenuLoading(true);
      try {
        const response = await roleApi.getMyNavGroups();
        // 使用统一响应格式处理
        const data = response.formatted || response.data;
        // Only use dynamic menu if it has content
        if (data?.nav_groups && data.nav_groups?.length > 0) {
          setDynamicNavGroups(data.nav_groups);
        }
      } catch (error) {
        // Silently fail and use default menu
        console.warn("Failed to fetch dynamic menu, using default:", error);
      } finally {
        setMenuLoading(false);
      }
    };

    fetchDynamicMenu();
  }, [currentUser, shouldUseBackendNav]);

  // Get navigation groups based on role - memoized
  // Priority: dynamic menu from backend > 专属角色菜单 > 默认权限菜单
  // 三大工作台按角色/权限并集隔离（无权限则隐藏）
  // ipo_standalone：强制收敛为 8 大 IPO 菜单（忽略后端动态菜单）
  const navGroups = useMemo(() => {
    if (isIpoStandalone) {
      const groups = getNavGroupsForRole(role, isSuperuser, deployConfig);
      return filterNavItemsByRole(groups, role, isSuperuser, {
        user: currentUser,
        permissions,
      });
    }
    if (shouldUseBackendNav && dynamicNavGroups && dynamicNavGroups.length > 0) {
      return filterNavItemsByRole(
        filterNavGroupsForDeployMode(dynamicNavGroups, deployConfig),
        role,
        isSuperuser,
        {
          user: currentUser,
          permissions,
        },
      );
    }
    const groups = getNavGroupsForRole(role, isSuperuser, deployConfig);
    return filterNavItemsByRole(groups, role, isSuperuser, {
      user: currentUser,
      permissions,
    });
  }, [
    role,
    isSuperuser,
    dynamicNavGroups,
    shouldUseBackendNav,
    currentUser,
    permissions,
    isIpoStandalone,
    deployConfig,
  ]);

  // 用真实待办数覆盖"审批中心"菜单项配置里写死的角标
  const navGroupsWithBadges = useMemo(() => {
    if (approvalBadgeCount === null) {return navGroups;}
    return navGroups.map((group) => ({
      ...group,
      items: (group.items || []).map((item) =>
        item.path === "/approvals"
          ? { ...item, badge: approvalBadgeCount > 0 ? String(approvalBadgeCount) : null }
          : item
      ),
    }));
  }, [navGroups, approvalBadgeCount]);

  // Toggle group collapse
  const toggleGroupCollapse = (groupLabel) => {
    setCollapsedGroups((prev) => {
      const newState = { ...prev, [groupLabel]: !prev[groupLabel] };
      localStorage.setItem(
        "sidebar_collapsed_groups",
        JSON.stringify(newState)
      );
      return newState;
    });
  };

  // Toggle favorite
  const toggleFavorite = (itemPath, itemName, itemIcon) => {
    setFavorites((prev) => {
      const isFavorite = (prev || []).some((fav) => fav.path === itemPath);
      let newFavorites;
      if (isFavorite) {
        newFavorites = (prev || []).filter((fav) => fav.path !== itemPath);
      } else {
        newFavorites = [
          ...prev,
          { path: itemPath, name: itemName, icon: itemIcon }
        ];
      }
      localStorage.setItem("sidebar_favorites", JSON.stringify(newFavorites));
      return newFavorites;
    });
  };

  // Filter menu items based on search query (using debounced value)
  const filteredNavGroups = useMemo(() => {
    if (!debouncedSearchQuery.trim()) {
      return navGroupsWithBadges;
    }

    const query = debouncedSearchQuery.toLowerCase();
    return navGroupsWithBadges
      .map((group) => {
        const filteredItems = (group.items || [])
          .map((item) => {
            if (Array.isArray(item.children) && item.children.length > 0) {
              const matchedChildren = item.children.filter(
                (child) =>
                  child.name?.toLowerCase().includes(query) ||
                  child.path?.toLowerCase().includes(query) ||
                  item.name?.toLowerCase().includes(query) ||
                  group.label.toLowerCase().includes(query)
              );
              if (matchedChildren.length === 0) {
                return null;
              }
              return { ...item, children: matchedChildren };
            }
            const matched =
              item.name?.toLowerCase().includes(query) ||
              item.path?.toLowerCase().includes(query) ||
              group.label.toLowerCase().includes(query);
            return matched ? item : null;
          })
          .filter(Boolean);
        return {
          ...group,
          items: filteredItems
        };
      })
      .filter((group) => group.items?.length > 0);
  }, [navGroupsWithBadges, debouncedSearchQuery]);

  // Get favorite items as a group
  const favoriteGroup = useMemo(() => {
    if (favorites.length === 0) {
      return null;
    }
    return {
      label: "我的收藏",
      items: (favorites || []).map((fav) => ({
        name: fav.name,
        path: fav.path,
        icon: fav.icon
      }))
    };
  }, [favorites]);

  return (
    <aside
      className={cn(
        "fixed left-0 top-0 h-screen z-40",
        "flex flex-col",
        "bg-sidebar backdrop-blur-xl",
        "border-r border-border",
        "transition-all duration-300 ease-out",
        collapsed ? "w-[72px]" : "w-80"
      )}
    >
      {/* Logo */}
      <div
        className={cn("flex items-center h-16 px-4", "border-b border-border")}
      >
        <div
          className={cn(
            "flex items-center justify-center shrink-0",
            "w-10 h-10 rounded-xl",
            "bg-primary",
            "shadow-md shadow-primary/20"
          )}
        >
          <Box className="h-5 w-5 text-primary-foreground" />
        </div>
        <AnimatePresence>
          {!collapsed && (
            <motion.span
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="ml-3 text-sm font-semibold text-foreground leading-snug break-words"
              title={brandName}
            >
              {isIpoStandalone ? "序川 · IPO 合规平台" : "PMS 系统"}
            </motion.span>
          )}
        </AnimatePresence>
      </div>

      {/* Role indicator */}
      {!collapsed && (
        <div className="px-4 py-3 border-b border-border">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center">
              <User className="w-4 h-4 text-primary" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-foreground truncate">
                {currentUser?.name || "用户"}
              </p>
              <p className="text-xs text-muted-foreground truncate">{roleInfo.name}</p>
            </div>
          </div>
        </div>
      )}

      {/* Search box */}
      {!collapsed && (
        <div className="px-3 py-3 border-b border-border">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              placeholder="搜索菜单..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className={cn(
                "w-full pl-9 pr-8 py-2 rounded-lg",
                "bg-surface-200/80 dark:bg-surface-200 border border-border",
                "text-sm text-foreground placeholder:text-muted-foreground",
                "focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary/50",
                "transition-all duration-200"
              )}
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded hover:bg-surface-300/70 dark:hover:bg-white/10 transition-colors"
              >
                <X className="h-4 w-4 text-muted-foreground" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto custom-scrollbar py-4 px-3">
        {/* Favorite items section */}
        {!collapsed && favoriteGroup && (
          <div className="mb-6">
            <div className="flex items-center justify-between px-3 mb-2">
              <motion.p
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="text-xs font-medium text-muted-foreground uppercase tracking-wider"
              >
                {favoriteGroup.label}
              </motion.p>
            </div>
            <div className="space-y-1">
              {(favoriteGroup.items || []).map((item) => (
                <NavItem
                  key={item.path}
                  item={item}
                  iconMap={iconMap}
                  collapsed={collapsed}
                  isFavorite
                  onToggleFavorite={toggleFavorite}
                  activePath={location.pathname}
                />
              ))}
            </div>
          </div>
        )}

        {/* Regular menu groups */}
        {(filteredNavGroups || []).map((group, gi) => {
          // Default to expanded (false means not collapsed)
          const isGroupCollapsed = collapsedGroups[group.label] === true;
          return (
            <NavGroup
              key={gi}
              group={group}
              iconMap={iconMap}
              collapsed={collapsed}
              isGroupCollapsed={isGroupCollapsed}
              favorites={favorites}
              onToggleFavorite={toggleFavorite}
              onToggleCollapse={toggleGroupCollapse}
              activePath={location.pathname}
              checkPermission={hasPermission}
            />
          );
        })}

        {/* No results message */}
        {!collapsed &&
          debouncedSearchQuery &&
          filteredNavGroups.length === 0 && (
            <div className="px-3 py-8 text-center">
              <p className="text-sm text-muted-foreground">未找到匹配的菜单项</p>
            </div>
          )}
      </nav>

      {/* Footer */}
      <div className="p-3 border-t border-border space-y-1">
        {onLogout && (
          <button
            type="button"
            onClick={onLogout}
            className={cn(
              "w-full flex items-center gap-3 px-3 py-2.5 rounded-xl",
              "text-sm font-medium text-red-600 dark:text-red-400",
              "hover:text-red-700 dark:hover:text-red-300 hover:bg-red-500/10",
              "transition-all duration-200",
              collapsed && "justify-center"
            )}
          >
            <LogOut className="h-5 w-5" />
            {!collapsed && <span>退出登录</span>}
          </button>
        )}

        {onToggle && (
          <button
            type="button"
            onClick={onToggle}
            className={cn(
              "w-full flex items-center gap-3 px-3 py-2.5 rounded-xl",
              "text-sm font-medium text-muted-foreground",
              "hover:text-foreground hover:bg-surface-200/80 dark:hover:bg-white/[0.04]",
              "transition-all duration-200",
              collapsed && "justify-center"
            )}
          >
            <ChevronLeft
              className={cn(
                "h-5 w-5 transition-transform duration-300",
                collapsed && "rotate-180"
              )}
            />
            {!collapsed && <span>收起侧边栏</span>}
          </button>
        )}
      </div>
    </aside>
  );
}

export default Sidebar;
