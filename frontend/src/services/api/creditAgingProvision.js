import { api } from "./client";

const prefix = "/credit-aging-provision";

export const creditAgingProvisionApi = {
  listProfiles: (params) => api.get(`${prefix}/profiles`, { params }),
  upsertProfile: (data) => api.put(`${prefix}/profiles`, data),
  creditCheck: (data) => api.post(`${prefix}/credit-check`, data),
  listOverrides: (params) => api.get(`${prefix}/overrides`, { params }),
  submitOverride: (data) => api.post(`${prefix}/overrides`, data),
  reviewOverride: (id, data) => api.post(`${prefix}/overrides/${id}/review`, data),
  agingProvision: (params) => api.get(`${prefix}/aging-provision`, { params }),
  getRates: () => api.get(`${prefix}/provision-rates`),
  updateRates: (data) => api.put(`${prefix}/provision-rates`, data),
  createIndividual: (data) => api.post(`${prefix}/individual-provisions`, data),
  createWorksheet: (data) => api.post(`${prefix}/worksheets`, data),
  finalizeWorksheet: (id) => api.post(`${prefix}/worksheets/${id}/finalize`),
  exportWorksheetCsv: (id) =>
    api.get(`${prefix}/worksheets/${id}/export.csv`, { responseType: "blob" }),
  listCollections: (params) => api.get(`${prefix}/collections`, { params }),
  createCollection: (data) => api.post(`${prefix}/collections`, data),
  exportCollectionsCsv: (params) =>
    api.get(`${prefix}/collections/export.csv`, { params, responseType: "blob" }),
};
