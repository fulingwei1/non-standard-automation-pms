import { useState } from "react";
import { currentPeriodKey } from "./helpers";
import { TAB_LEADERBOARD } from "./tabIds";
import { useBoardLoader } from "./useBoardLoader";
import { useBoardMutations } from "./useBoardMutations";

export {
  TAB_CONCENTRATION,
  TAB_LEADERBOARD,
  TAB_QUALIFICATION,
  TAB_RELATED,
} from "./tabIds";

function useBoardFields() {
  const [tab, setTab] = useState(TAB_LEADERBOARD);
  const [periodType, setPeriodType] = useState("MONTH");
  const [periodKey, setPeriodKey] = useState(() => currentPeriodKey("MONTH"));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [evaluating, setEvaluating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [leaderboard, setLeaderboard] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [concentration, setConcentration] = useState(null);
  const [related, setRelated] = useState(null);
  const [anomalies, setAnomalies] = useState(null);
  return {
    tab, setTab, periodType, setPeriodType, periodKey, setPeriodKey,
    loading, setLoading, error, setError, evaluating, setEvaluating,
    exporting, setExporting, leaderboard, setLeaderboard, alerts, setAlerts,
    concentration, setConcentration, related, setRelated, anomalies, setAnomalies,
  };
}

export function useSupplierPerformanceBoard() {
  const fields = useBoardFields();
  const loadTab = useBoardLoader(fields);
  const { handleEvaluate, handleExport } = useBoardMutations(fields);

  const handlePeriodTypeChange = (nextType) => {
    fields.setPeriodType(nextType);
    fields.setPeriodKey(currentPeriodKey(nextType));
  };

  return {
    ...fields,
    loadTab,
    handlePeriodTypeChange,
    handleEvaluate,
    handleExport,
  };
}
