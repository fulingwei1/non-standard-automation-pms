import { useCallback, useEffect } from "react";
import { applyTabData, fetchTabData } from "./boardApi";

export function useBoardLoader({
  tab,
  periodType,
  periodKey,
  setLoading,
  setError,
  setLeaderboard,
  setAlerts,
  setConcentration,
  setRelated,
  setAnomalies,
}) {
  const loadTab = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const payload = await fetchTabData(tab, periodType, periodKey);
      applyTabData(
        { setLeaderboard, setAlerts, setConcentration, setRelated, setAnomalies },
        payload,
      );
    } catch (loadError) {
      console.error("加载供应商绩效数据失败:", loadError);
      setError("供应商绩效数据加载失败，请稍后重试。");
    } finally {
      setLoading(false);
    }
  }, [
    tab, periodType, periodKey, setLoading, setError, setLeaderboard,
    setAlerts, setConcentration, setRelated, setAnomalies,
  ]);

  useEffect(() => {
    loadTab();
  }, [loadTab]);

  return loadTab;
}
