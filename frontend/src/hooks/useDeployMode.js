import { useEffect, useState } from "react";
import {
  fetchRuntimeConfig,
  getBrandName,
  getCachedRuntimeConfig,
  getDefaultRoute,
  isIpoStandaloneMode,
} from "../lib/deployMode";

/**
 * 读取部署模式（后端优先，VITE_DEPLOY_MODE 兜底）
 */
export function useDeployMode() {
  const [config, setConfig] = useState(() => getCachedRuntimeConfig());
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetchRuntimeConfig()
      .then((data) => {
        if (active) {
          setConfig(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return {
    config,
    loading,
    deployMode: config?.deploy_mode,
    brandName: getBrandName(config),
    defaultRoute: getDefaultRoute(config),
    isIpoStandalone: isIpoStandaloneMode(config),
    enabledModules: config?.enabled_modules || [],
  };
}
