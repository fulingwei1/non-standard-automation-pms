import { useEffect, useState } from "react";
import { procurementPriceFairnessApi } from "../../../services/api/procurementPriceFairness";

const unwrap = (response) =>
  response?.formatted ?? response?.data?.data ?? response?.data ?? response;

export function useProcurementPriceFairness() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [config, setConfig] = useState(null);
  const [rfqs, setRfqs] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [history, setHistory] = useState([]);
  const [tab, setTab] = useState("rfqs");

  const reload = async () => {
    try {
      setLoading(true);
      setError(null);
      const [cfgRes, rfqRes, apprRes, alertRes, histRes] = await Promise.all([
        procurementPriceFairnessApi.getConfig(),
        procurementPriceFairnessApi.listRfqs(),
        procurementPriceFairnessApi.listApprovals({ status: "PENDING" }),
        procurementPriceFairnessApi.listAlerts(),
        procurementPriceFairnessApi.listHistory(),
      ]);
      setConfig(unwrap(cfgRes) || null);
      setRfqs(Array.isArray(unwrap(rfqRes)) ? unwrap(rfqRes) : []);
      setApprovals(Array.isArray(unwrap(apprRes)) ? unwrap(apprRes) : []);
      setAlerts(Array.isArray(unwrap(alertRes)) ? unwrap(alertRes) : []);
      setHistory(Array.isArray(unwrap(histRes)) ? unwrap(histRes) : []);
    } catch (err) {
      console.error("Failed to load procurement price fairness board:", err);
      setError(err?.message || "Failed to load board");
      setRfqs([]);
      setApprovals([]);
      setAlerts([]);
      setHistory([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  return {
    loading,
    error,
    config,
    rfqs,
    approvals,
    alerts,
    history,
    tab,
    setTab,
    reload,
  };
}

export default useProcurementPriceFairness;
