/**
 * 轻模式下拦截非 IPO / 非必要系统路径，友好引导回迎检总控台
 */
import { Navigate, useLocation } from "react-router-dom";
import { useDeployMode } from "../../hooks/useDeployMode";
import {
  IPO_STANDALONE_DEFAULT_ROUTE,
  isIpoStandaloneAllowedPath,
} from "../../lib/deployMode";

export default function IpoStandaloneRouteGuard({ children }) {
  const location = useLocation();
  const { isIpoStandalone, loading, defaultRoute } = useDeployMode();

  if (loading || !isIpoStandalone) {
    return children;
  }

  if (isIpoStandaloneAllowedPath(location.pathname)) {
    return children;
  }

  return (
    <Navigate
      to={defaultRoute || IPO_STANDALONE_DEFAULT_ROUTE}
      replace
      state={{
        fromHiddenPath: location.pathname,
        reason: "ipo_standalone_redirect",
      }}
    />
  );
}
