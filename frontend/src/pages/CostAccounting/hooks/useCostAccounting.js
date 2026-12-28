import { useCallback, useEffect, useRef, useState } from "react";
import { costApi } from "../../../services/api/projects.js";

export function useCostAccounting() {
  const [result, setResult] = useState(null),
    [problem, setProblem] = useState(""),
    [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({
    project_id: "",
    range: "month",
    basis: "actual",
    page: 1,
    keyword: "",
    cost_type: "",
  });
  const seq = useRef(0);
  const loadCosts = useCallback(async () => {
    const n = ++seq.current;
    setLoading(true);
    setProblem("");
    setResult(null);
    try {
      const params = Object.fromEntries(
        Object.entries(filters).filter(([, v]) => v !== ""),
      );
      const { data } = await costApi.ledger(params);
      if (n !== seq.current) return;
      if (
        !Array.isArray(data.items) ||
        !data.summary ||
        !Number.isFinite(Number(data.summary.total))
      )
        throw Error();
      setResult(data);
    } catch (e) {
      if (n === seq.current)
        setProblem(
          e.response?.data?.message || "成本明细暂时无法读取，请重试。",
        );
    } finally {
      if (n === seq.current) setLoading(false);
    }
  }, [filters]);
  useEffect(() => {
    loadCosts();
    return () => {
      seq.current++;
    };
  }, [loadCosts]);
  return {
    costs: result?.items || [],
    result,
    filters,
    setFilters,
    loading,
    problem,
    loadCosts,
  };
}
