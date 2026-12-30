import api from "./client";

const BASE = "/finance/inventory-compliance";

export const ipoInventoryComplianceApi = {
  summary: (params = {}) => api.get(`${BASE}/summary`, { params }),
  runSnapshot: (body = {}) => api.post(`${BASE}/snapshots/run`, body),
  listSnapshots: (params = {}) => api.get(`${BASE}/snapshots`, { params }),
  getSnapshot: (id) => api.get(`${BASE}/snapshots/${id}`),
  listShippedGoods: (params = {}) => api.get(`${BASE}/shipped-goods`, { params }),
  listStaleAging: (params = {}) => api.get(`${BASE}/stale-aging`, { params }),
  listConsumptionAlerts: (params = {}) =>
    api.get(`${BASE}/consumption-alerts`, { params }),
  listStocktakeVariances: (params = {}) =>
    api.get(`${BASE}/stocktake-variances`, { params }),
  createStocktakeVariance: (body) =>
    api.post(`${BASE}/stocktake-variances`, body),
  updateStocktakeVariance: (id, body) =>
    api.patch(`${BASE}/stocktake-variances/${id}`, body),
  exportWorkpaper: (params = {}) =>
    api.get(`${BASE}/export`, {
      params,
      responseType: "blob",
    }),
};
