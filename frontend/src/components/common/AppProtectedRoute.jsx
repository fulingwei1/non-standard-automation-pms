import { Navigate, useLocation } from "react-router-dom";
import { getWorkstationPath } from "../../config/roleDashboardMap";
import {
  getPrimaryWorkbenchPath,
  getUserRoleCodes,
  readStoredUser,
} from "../../lib/workbenchAccess";

/**
 * 角色未配置错误组件
 */
function RoleNotConfiguredError({ role }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-surface-50">
      <div className="max-w-md w-full mx-4">
        <div className="bg-white rounded-lg shadow-lg p-8 text-center">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <svg className="w-8 h-8 text-red-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
          </div>
          <h2 className="text-xl font-bold text-gray-900 mb-2">账号未配置工作台</h2>
          <p className="text-gray-600 mb-4">
            您的角色 <code className="bg-gray-100 px-2 py-1 rounded text-sm">{role}</code> 尚未配置对应的工作台页面。
          </p>
          <p className="text-sm text-gray-500">
            请联系系统管理员为您分配正确的角色权限。
          </p>
        </div>
      </div>
    </div>
  );
}

/**
 * 应用级别的受保护路由组件（带角色重定向）
 */
export function AppProtectedRoute({ children }) {
  const location = useLocation();
  const user = readStoredUser();

  // 强制改密：除登录与个人设置外，其余路由先引导去改密
  const mustChange =
    Boolean(user?.must_change_password) ||
    localStorage.getItem("must_change_password") === "1";
  const allowWhileMustChange =
    location.pathname === "/login" ||
    location.pathname.startsWith("/settings");
  if (user && mustChange && !allowWhileMustChange) {
    return (
      <Navigate
        to="/settings?section=security&forcePasswordChange=1"
        replace
        state={{ from: location, mustChangePassword: true }}
      />
    );
  }

  // 只在根路径时按角色/权限分流到主工作台
  if (location.pathname === "/" && user) {
    const roleCodes = getUserRoleCodes(user);
    const primaryRole = roleCodes[0] || user.role || "";
    if (!primaryRole && !user.is_superuser) {
      return <RoleNotConfiguredError role="(未设置)" />;
    }

    const legacyHome = primaryRole
      ? getWorkstationPath(primaryRole) || "/workstation/management"
      : "/workstation/management";
    const target = getPrimaryWorkbenchPath(
      user,
      user.permissions || [],
      legacyHome,
    );
    return <Navigate to={target} replace />;
  }

  if (location.pathname === "/" && !user) {
    const userStr = localStorage.getItem("user");
    if (userStr) {
      try {
        JSON.parse(userStr);
      } catch (e) {
        console.warn("Invalid user data in localStorage:", e);
        localStorage.removeItem("user");
        return <Navigate to="/login" replace />;
      }
    }
  }

  return children;
}
