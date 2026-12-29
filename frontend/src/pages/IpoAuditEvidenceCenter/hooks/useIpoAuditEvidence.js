import { useCallback, useEffect, useState } from "react";
import { ipoAuditPackApi } from "../../../services/api/ipoAuditPack";

function unwrap(res) {
  return res?.data?.data ?? res?.data ?? res;
}

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

/**
 * IPO 审计证据中心数据钩子
 */
export function useIpoAuditEvidence() {
  const [keyword, setKeyword] = useState("");
  const [period, setPeriod] = useState("");
  const [riskLevel, setRiskLevel] = useState("");
  const [overview, setOverview] = useState(null);
  const [selectedProjectId, setSelectedProjectId] = useState(null);
  const [healthcheck, setHealthcheck] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [loading, setLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = {};
      if (keyword) params.keyword = keyword;
      if (period) params.period = period;
      if (riskLevel) params.risk_level = riskLevel;
      const res = await ipoAuditPackApi.getOverview(params);
      setOverview(unwrap(res));
    } catch (err) {
      console.error("Failed to load IPO audit overview:", err);
      setError("Failed to load IPO audit overview");
      setOverview(null);
    } finally {
      setLoading(false);
    }
  }, [keyword, period, riskLevel]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const selectProject = useCallback(
    async (projectId) => {
      if (!projectId) {
        setSelectedProjectId(null);
        setHealthcheck(null);
        setTimeline(null);
        return;
      }
      setSelectedProjectId(projectId);
      setDetailLoading(true);
      setError(null);
      try {
        const params = period ? { period } : {};
        const [hcRes, tlRes] = await Promise.all([
          ipoAuditPackApi.getHealthcheck(projectId, {
            ...params,
            include_evidence: true,
          }),
          ipoAuditPackApi.getTimeline(projectId, params),
        ]);
        setHealthcheck(unwrap(hcRes));
        setTimeline(unwrap(tlRes));
      } catch (err) {
        console.error("Failed to load project IPO audit detail:", err);
        setError("Failed to load project detail");
        setHealthcheck(null);
        setTimeline(null);
      } finally {
        setDetailLoading(false);
      }
    },
    [period]
  );

  const exportProject = useCallback(
    async (projectId) => {
      if (!projectId) return;
      setExporting(true);
      setError(null);
      try {
        const params = period ? { period } : {};
        const res = await ipoAuditPackApi.exportProject(projectId, params);
        const blob = res?.data instanceof Blob ? res.data : new Blob([res]);
        downloadBlob(blob, `ipo_audit_pack_${projectId}.zip`);
      } catch (err) {
        console.error("Failed to export IPO audit pack:", err);
        setError("Failed to export evidence pack");
      } finally {
        setExporting(false);
      }
    },
    [period]
  );

  const exportBatch = useCallback(async () => {
    setExporting(true);
    setError(null);
    try {
      const body = {};
      if (period) body.period = period;
      const res = await ipoAuditPackApi.exportBatch(body);
      const blob = res?.data instanceof Blob ? res.data : new Blob([res]);
      downloadBlob(blob, "ipo_audit_pack_batch.zip");
    } catch (err) {
      console.error("Failed to batch export IPO audit pack:", err);
      setError("Failed to batch export evidence pack");
    } finally {
      setExporting(false);
    }
  }, [period]);

  return {
    keyword,
    setKeyword,
    period,
    setPeriod,
    riskLevel,
    setRiskLevel,
    overview,
    selectedProjectId,
    healthcheck,
    timeline,
    loading,
    detailLoading,
    exporting,
    error,
    loadOverview,
    selectProject,
    exportProject,
    exportBatch,
  };
}

export default useIpoAuditEvidence;
