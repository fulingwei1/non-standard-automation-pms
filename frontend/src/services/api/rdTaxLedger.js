import api from "./client.js";

const BASE = "/rd-tax-ledger";

export const rdTaxLedgerApi = {
  getDashboard: (params = {}) => api.get(`${BASE}/dashboard`, { params }),
  getConfig: () => api.get(`${BASE}/config`),
  updateConfig: (data) => api.put(`${BASE}/config`, data),

  listProjects: (params = {}) => api.get(`${BASE}/projects`, { params }),
  getProject: (id) => api.get(`${BASE}/projects/${id}`),
  createProject: (data) => api.post(`${BASE}/projects`, data),
  updateProject: (id, data) => api.patch(`${BASE}/projects/${id}`, data),
  submitProject: (id) => api.post(`${BASE}/projects/${id}/submit`),
  approveProject: (id, data) => api.post(`${BASE}/projects/${id}/approve`, data),
  startProject: (id) => api.post(`${BASE}/projects/${id}/start`),
  closeProject: (id, data) => api.post(`${BASE}/projects/${id}/close`, data),
  listMilestones: (id) => api.get(`${BASE}/projects/${id}/milestones`),
  addMilestone: (id, data) => api.post(`${BASE}/projects/${id}/milestones`, data),

  listPersonnelHours: (params = {}) =>
    api.get(`${BASE}/personnel-hours`, { params }),
  upsertPersonnelHours: (data) => api.post(`${BASE}/personnel-hours`, data),

  listIpAssets: (params = {}) => api.get(`${BASE}/ip-assets`, { params }),
  createIpAsset: (data) => api.post(`${BASE}/ip-assets`, data),
  updateIpAsset: (id, data) => api.patch(`${BASE}/ip-assets/${id}`, data),
  coreTechRatio: (fiscal_year) =>
    api.get(`${BASE}/ip-assets/core-tech-ratio`, { params: { fiscal_year } }),

  listExpenses: (params = {}) => api.get(`${BASE}/expenses`, { params }),
  createExpense: (data) => api.post(`${BASE}/expenses`, data),
  previewLedger: (params) =>
    api.get(`${BASE}/auxiliary-ledger/preview`, { params }),
  exportLedger: (params = {}) =>
    api.get(`${BASE}/auxiliary-ledger/export`, {
      params,
      responseType: "blob",
    }),
};
