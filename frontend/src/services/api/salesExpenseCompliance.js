import { api } from "./client.js";

const BASE = "/sales-expense-compliance";

export const salesExpenseComplianceApi = {
  listClaims: (params) => api.get(`${BASE}/claims`, { params }),
  getClaim: (id) => api.get(`${BASE}/claims/${id}`),
  createClaim: (data) => api.post(`${BASE}/claims`, data),
  updateClaim: (id, data) => api.patch(`${BASE}/claims/${id}`, data),
  submitClaim: (id, data) => api.post(`${BASE}/claims/${id}/submit`, data || {}),
  approveClaim: (id, data) => api.post(`${BASE}/claims/${id}/approve`, data),
  getSummary: (params) => api.get(`${BASE}/summary`, { params }),
  getRedlineQueue: (params) => api.get(`${BASE}/redline-queue`, { params }),
  exportIpoCsv: (params) =>
    api.get(`${BASE}/export/ipo-csv`, {
      params,
      responseType: "blob",
    }),
  ensureDefaultRules: () => api.post(`${BASE}/rules/ensure-defaults`),
};
