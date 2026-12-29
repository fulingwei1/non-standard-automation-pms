/**
 * 登录后默认首页：按角色/权限分流到主工作台
 */
import { Navigate } from "react-router-dom";
import { usePermission } from "../hooks/usePermission";
import { getWorkstationPath } from "../config/roleDashboardMap";
import {
  getPrimaryWorkbenchPath,
  getUserRoleCodes,
  readStoredUser,
} from "../lib/workbenchAccess";

export default function HomeRedirect() {
  const { permissions, isSuperuser, isLoading } = usePermission();
  const user = readStoredUser();

  if (isLoading) {
    return (
      <div className="flex h-[40vh] items-center justify-center text-slate-400">
        正在进入工作台...
      </div>
    );
  }

  const effectiveUser = user
    ? { ...user, is_superuser: user.is_superuser || isSuperuser }
    : null;

  const roleCodes = getUserRoleCodes(effectiveUser);
  const primaryRole = roleCodes[0] || effectiveUser?.role || "";
  const legacyHome = getWorkstationPath(primaryRole) || "/workstation/management";
  const target = getPrimaryWorkbenchPath(effectiveUser, permissions, legacyHome);

  return <Navigate to={target} replace />;
}
