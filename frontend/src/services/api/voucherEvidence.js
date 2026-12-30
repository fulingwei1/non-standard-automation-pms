import { api } from "./client.js";

const prefix = "/finance/voucher-evidence";

export const voucherEvidenceApi = {
  getDashboard: (params) => api.get(`${prefix}/dashboard`, { params }),
  listEvidences: (params) => api.get(`${prefix}/evidences`, { params }),
  createEvidence: (data) => api.post(`${prefix}/evidences`, data),
  importJson: (records) =>
    api.post(`${prefix}/evidences/import-json`, { records }),
  importCsv: (content) =>
    api.post(`${prefix}/evidences/import-csv`, { content }),
  extract: (period) =>
    api.post(`${prefix}/evidences/extract`, { period }),
  reconcile: (data) => api.post(`${prefix}/reconcile`, data || {}),
  listMatches: (params) => api.get(`${prefix}/matches`, { params }),
  linkEvidence: (matchId, evidenceId) =>
    api.post(`${prefix}/matches/${matchId}/link-evidence`, {
      evidence_id: evidenceId,
    }),
  resolve: (matchId, data) =>
    api.post(`${prefix}/matches/${matchId}/resolve`, data),
  exportRedFlags: (params) =>
    api.get(`${prefix}/export`, {
      params,
      responseType: "blob",
    }),
};
