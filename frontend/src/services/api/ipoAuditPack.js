import { api } from "./client.js";

/**
 * IPO 审计证据包 API（只读聚合）
 */
export const ipoAuditPackApi = {
  getOverview: (params = {}) =>
    api.get("/ipo-audit-pack/overview", { params }),

  getHealthcheck: (projectId, params = {}) =>
    api.get(`/ipo-audit-pack/projects/${projectId}/healthcheck`, { params }),

  batchHealthcheck: (body) =>
    api.post("/ipo-audit-pack/healthcheck/batch", body),

  getTimeline: (projectId, params = {}) =>
    api.get(`/ipo-audit-pack/projects/${projectId}/timeline`, { params }),

  exportProject: (projectId, params = {}) =>
    api.get(`/ipo-audit-pack/projects/${projectId}/export`, {
      params,
      responseType: "blob",
    }),

  exportBatch: (body) =>
    api.post("/ipo-audit-pack/export/batch", body, {
      responseType: "blob",
    }),
};

export default ipoAuditPackApi;
