import { api } from "./client.js";

const BASE = "/supplier-performance";

export const supplierPerformanceApi = {
  getWeights: () => api.get(`${BASE}/weights`),
  updateWeights: (payload) => api.put(`${BASE}/weights`, payload),
  listProfiles: (params) => api.get(`${BASE}/profiles`, { params }),
  updateProfile: (vendorId, payload) =>
    api.put(`${BASE}/profiles/${vendorId}`, payload),
  approveProfile: (vendorId, payload = {}) =>
    api.post(`${BASE}/profiles/${vendorId}/approve`, payload),
  freezeProfile: (vendorId, payload = {}) =>
    api.post(`${BASE}/profiles/${vendorId}/freeze`, payload),
  blacklistProfile: (vendorId, payload = {}) =>
    api.post(`${BASE}/profiles/${vendorId}/blacklist`, payload),
  getQualificationAlerts: () => api.get(`${BASE}/qualification-alerts`),
  evaluate: (payload) => api.post(`${BASE}/evaluate`, payload),
  getLeaderboard: (params) => api.get(`${BASE}/leaderboard`, { params }),
  getIpoConcentration: (params) =>
    api.get(`${BASE}/ipo/concentration`, { params }),
  getIpoRelatedParties: (params) =>
    api.get(`${BASE}/ipo/related-parties`, { params }),
  getIpoPriceAnomalies: (params) =>
    api.get(`${BASE}/ipo/price-anomalies`, { params }),
  exportIpoCsv: (params) =>
    api.get(`${BASE}/ipo/export-csv`, { params, responseType: "blob" }),
};
