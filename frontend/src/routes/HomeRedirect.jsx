/**
 * 登录后默认首页：按角色/权限分流到主工作台
 * ipo_standalone 轻模式下固定进入迎检总控台
 */
import { Navigate } from "react-router-dom";
import { usePermission } from "../hooks/usePermission";
import { useDeployMode } from "../hooks/useDeployMode";
import { getWorkstationPath } from "../config/roleDashboardMap";
import {
  getPrimaryWorkbenchPath,
  getUserRoleCodes,
  readStoredUser,
} from "../lib/workbenchAccess";
import { IPO_STANDALONE_DEFAULT_ROUTE } from "../lib/deployMode";

export default function HomeRedirect() {
  const { permissions, isSuperuser, isLoading } = usePermission();
  const { isIpoStandalone, defaultRoute, loading: deployLoading } = useDeployMode();
  const user = readStoredUser();

  if (isLoading || deployLoading) {
    return (
      <div className="flex h-[40vh] items-center justify-center text-slate-400">
        正在进入工作台...
      </div>
    );
  }

  if (isIpoStandalone) {
    return (
      <Navigate to={defaultRoute || IPO_STANDALONE_DEFAULT_ROUTE} replace />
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
