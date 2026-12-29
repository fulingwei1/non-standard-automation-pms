import { supplierPerformanceApi } from "../../services/api/supplierPerformance";
import { downloadBlob, unwrapApiData } from "./helpers";
import {
  TAB_CONCENTRATION,
  TAB_LEADERBOARD,
  TAB_QUALIFICATION,
} from "./tabIds";

export function periodParams(periodType, periodKey) {
  return { period_type: periodType, period_key: periodKey };
}

export async function fetchTabData(tab, periodType, periodKey) {
  const params = periodParams(periodType, periodKey);
  if (tab === TAB_LEADERBOARD) {
    const res = await supplierPerformanceApi.getLeaderboard(params);
    return { leaderboard: unwrapApiData(res) };
  }
  if (tab === TAB_QUALIFICATION) {
    const res = await supplierPerformanceApi.getQualificationAlerts();
    return { alerts: unwrapApiData(res) };
  }
  if (tab === TAB_CONCENTRATION) {
    const res = await supplierPerformanceApi.getIpoConcentration({
      ...params,
      top_n: 10,
    });
    return { concentration: unwrapApiData(res) };
  }
  const [relatedRes, anomalyRes] = await Promise.all([
    supplierPerformanceApi.getIpoRelatedParties(params),
    supplierPerformanceApi.getIpoPriceAnomalies(params),
  ]);
  return {
    related: unwrapApiData(relatedRes),
    anomalies: unwrapApiData(anomalyRes),
  };
}

export function applyTabData(setters, payload) {
  if (payload.leaderboard !== undefined) setters.setLeaderboard(payload.leaderboard);
  if (payload.alerts !== undefined) setters.setAlerts(payload.alerts);
  if (payload.concentration !== undefined) {
    setters.setConcentration(payload.concentration);
  }
  if (payload.related !== undefined) setters.setRelated(payload.related);
  if (payload.anomalies !== undefined) setters.setAnomalies(payload.anomalies);
}

export async function runEvaluate(periodType, periodKey, setLeaderboard) {
  await supplierPerformanceApi.evaluate(periodParams(periodType, periodKey));
  const res = await supplierPerformanceApi.getLeaderboard(
    periodParams(periodType, periodKey),
  );
  setLeaderboard(unwrapApiData(res));
}

export async function runExport(periodType, periodKey) {
  const res = await supplierPerformanceApi.exportIpoCsv({
    ...periodParams(periodType, periodKey),
    top_n: 10,
  });
  const blob = res?.data instanceof Blob ? res.data : new Blob([res?.data]);
  downloadBlob(blob, `supplier_ipo_due_diligence_${periodKey}.csv`);
}
