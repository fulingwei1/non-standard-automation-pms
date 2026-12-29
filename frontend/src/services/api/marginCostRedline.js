/**
 * 项目毛利动态预警与成本红线看板 API
 */
import api from "./client";

export const marginCostRedlineApi = {
  getDashboard: (params = {}) =>
    api.get("/margin-cost-redline/dashboard", { params }),

  getProjectDrilldown: (projectId) =>
    api.get(`/margin-cost-redline/projects/${projectId}`),

  getThresholds: (projectId) =>
    api.get("/margin-cost-redline/thresholds", {
      params: projectId ? { project_id: projectId } : {},
    }),

  updateThresholds: (payload) =>
    api.put("/margin-cost-redline/thresholds", payload),

  updateDisposition: (projectId, payload) =>
    api.put(`/margin-cost-redline/projects/${projectId}/disposition`, payload),

  exportWeeklyCsv: (params = {}) =>
    api.get("/margin-cost-redline/export/weekly-csv", {
      params,
      responseType: "blob",
    }),
};

export default marginCostRedlineApi;
