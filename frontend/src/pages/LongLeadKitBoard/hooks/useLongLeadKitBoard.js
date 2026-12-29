import { useEffect, useState } from "react";
import { longLeadKitApi } from "../../../services/api/longLeadKit";

const unwrap = (response) =>
  response?.formatted ?? response?.data?.data ?? response?.data ?? response;

export function useLongLeadKitBoard(initialFilters = {}) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [projects, setProjects] = useState([]);
  const [bottlenecks, setBottlenecks] = useState([]);
  const [filters, setFilters] = useState({
    traffic_light: "",
    project_id: "",
    buyer_id: "",
    min_delay_days: "",
    ...initialFilters,
  });

  const loadBoard = async (nextFilters = filters) => {
    try {
      setLoading(true);
      setError(null);
      const params = {};
      if (nextFilters.traffic_light) params.traffic_light = nextFilters.traffic_light;
      if (nextFilters.project_id) params.project_id = Number(nextFilters.project_id);
      if (nextFilters.buyer_id) params.buyer_id = Number(nextFilters.buyer_id);
      if (nextFilters.min_delay_days !== "" && nextFilters.min_delay_days != null) {
        params.min_delay_days = Number(nextFilters.min_delay_days);
      }
      // Persist snapshots so bottleneck rows carry IDs for expedite follow-up.
      const res = await longLeadKitApi.getBoard({ ...params, persist: true });
      const data = unwrap(res) || {};
      setSummary(data.summary || null);
      setProjects(data.projects || []);

      const bnRes = await longLeadKitApi.listBottlenecks(params);
      const bnData = unwrap(bnRes);
      setBottlenecks(Array.isArray(bnData) ? bnData : data.bottlenecks || []);
    } catch (err) {
      console.error("Failed to load long-lead kit board:", err);
      setError(err?.message || "Failed to load board");
      setSummary(null);
      setProjects([]);
      setBottlenecks([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBoard(filters);
  }, [
    filters.traffic_light,
    filters.project_id,
    filters.buyer_id,
    filters.min_delay_days,
  ]);

  return {
    loading,
    error,
    summary,
    projects,
    bottlenecks,
    filters,
    setFilters,
    reload: () => loadBoard(filters),
  };
}

export default useLongLeadKitBoard;
