/**
 * 三大角色工作台路由守卫
 * 按角色码并集 + workbench:* 权限 + 超管放行
 */
import { Navigate } from "react-router-dom";
import { usePermission } from "../../hooks/usePermission";
import {
  canAccessWorkbench,
  readStoredUser,
  WORKBENCH_PATHS,
} from "../../lib/workbenchAccess";

function AccessDenied({ workbenchKey }) {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center text-center">
      <div className="mb-3 text-5xl">🔒</div>
      <h1 className="mb-2 text-xl font-semibold text-white">无权限访问该工作台</h1>
      <p className="max-w-md text-sm text-slate-400">
        当前账号不具备 {WORKBENCH_PATHS[workbenchKey] || workbenchKey} 对应的角色或功能权限。
        请联系管理员在「用户管理 / 角色权限」中调整。
      </p>
    </div>
  );
}

export function WorkbenchProtectedRoute({ workbenchKey, children }) {
  const { permissions, isSuperuser, isLoading } = usePermission();
  const user = readStoredUser();

  if (isLoading) {
    return (
      <div className="flex h-[40vh] items-center justify-center text-slate-400">
        权限验证中...
      </div>
    );
  }

  const effectiveUser = user
    ? { ...user, is_superuser: user.is_superuser || isSuperuser }
    : { is_superuser: isSuperuser };

  if (!canAccessWorkbench(effectiveUser, permissions, workbenchKey)) {
    // 未登录用户交由上层认证处理
    if (!localStorage.getItem("token")) {
      return <Navigate to="/login" replace />;
    }
    return <AccessDenied workbenchKey={workbenchKey} />;
  }

  return children;
}

export default WorkbenchProtectedRoute;
