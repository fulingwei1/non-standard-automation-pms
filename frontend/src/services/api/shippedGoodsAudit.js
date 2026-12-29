import api from "./client";

const BASE = "/shipped-goods-audit";

export const shippedGoodsAuditApi = {
  summary: () => api.get(`${BASE}/summary`),
  listLedgers: (params) => api.get(`${BASE}/ledgers`, { params }),
  createLedger: (data) => api.post(`${BASE}/ledgers`, data),
  updateLedger: (id, data) => api.patch(`${BASE}/ledgers/${id}`, data),
  advanceLedger: (id, data) => api.post(`${BASE}/ledgers/${id}/advance`, data),
  writeOffLedger: (id, data) => api.post(`${BASE}/ledgers/${id}/write-off`, data),
  refreshOverdue: (params) => api.post(`${BASE}/ledgers/refresh-overdue`, null, { params }),
  listCampaigns: (params) => api.get(`${BASE}/campaigns`, { params }),
  createCampaign: (data) => api.post(`${BASE}/campaigns`, data),
  generateLetters: (id, params) =>
    api.post(`${BASE}/campaigns/${id}/generate-letters`, null, { params }),
  closeCampaign: (id) => api.post(`${BASE}/campaigns/${id}/close`),
  listLetters: (params) => api.get(`${BASE}/letters`, { params }),
  updateLetter: (id, data) => api.patch(`${BASE}/letters/${id}`, data),
  listCountTasks: (params) => api.get(`${BASE}/count-tasks`, { params }),
  createCountTask: (data) => api.post(`${BASE}/count-tasks`, data),
  listCountLines: (id) => api.get(`${BASE}/count-tasks/${id}/lines`),
  addCountLines: (id, lines) => api.post(`${BASE}/count-tasks/${id}/lines`, lines),
  submitVariance: (id) => api.post(`${BASE}/count-tasks/${id}/submit-variance`),
  listVariances: (params) => api.get(`${BASE}/variances`, { params }),
  warehouseApprove: (id, data) =>
    api.post(`${BASE}/variances/${id}/warehouse-approve`, data || {}),
  financeApprove: (id, data) =>
    api.post(`${BASE}/variances/${id}/finance-approve`, data || {}),
  rejectVariance: (id, data) => api.post(`${BASE}/variances/${id}/reject`, data),
  varianceLogs: (id) => api.get(`${BASE}/variances/${id}/logs`),
  exportWorkpaper: (fmt = "zip") =>
    api.get(`${BASE}/export/ipo-workpaper`, {
      params: { fmt },
      responseType: "blob",
    }),
};

export default shippedGoodsAuditApi;
