import api from "./client";

const prefix = "/finance/revenue-compliance";

export const revenueComplianceApi = {
  dashboard: () => api.get(`${prefix}/dashboard`),
  listRules: (params) => api.get(`${prefix}/rules`, { params }),
  upsertRule: (payload) => api.post(`${prefix}/rules`, payload),
  checkPreconditions: (payload) =>
    api.post(`${prefix}/preconditions/check`, payload),
  listRecords: (params) => api.get(`${prefix}/records`, { params }),
  createRecognition: (payload) => api.post(`${prefix}/records`, payload),
  confirmRecognition: (id) => api.post(`${prefix}/records/${id}/confirm`),
  cutoffScan: (params) => api.get(`${prefix}/cutoff-scan`, { params }),
  listStocking: (params) =>
    api.get(`${prefix}/pre-contract-stocking`, { params }),
  createStocking: (payload) =>
    api.post(`${prefix}/pre-contract-stocking`, payload),
  approveStocking: (id, payload) =>
    api.post(`${prefix}/pre-contract-stocking/${id}/approve`, payload || {}),
  linkStockingContract: (id, payload) =>
    api.post(`${prefix}/pre-contract-stocking/${id}/link-contract`, payload),
  scanStocking: () => api.get(`${prefix}/pre-contract-stocking/scan`),
  walkthrough: (params) => api.get(`${prefix}/walkthrough`, { params }),
  exportPack: (params) =>
    api.get(`${prefix}/export`, { params, responseType: "blob" }),
};
