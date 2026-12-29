import api from "./client";

const BASE = "/fixed-asset-lifecycle";

export const fixedAssetLifecycleApi = {
  summary: () => api.get(`${BASE}/summary`),
  auditScan: () => api.get(`${BASE}/audit/scan`),
  auditExport: (fmt = "json") =>
    api.get(`${BASE}/audit/export`, {
      params: { fmt },
      responseType: "blob",
    }),
  listPolicies: (params) => api.get(`${BASE}/policies`, { params }),
  createPolicy: (data) => api.post(`${BASE}/policies`, data),
  updatePolicy: (id, data) => api.patch(`${BASE}/policies/${id}`, data),
  listAssets: (params) => api.get(`${BASE}/assets`, { params }),
  createAsset: (data) => api.post(`${BASE}/assets`, data),
  updateAsset: (id, data) => api.patch(`${BASE}/assets/${id}`, data),
  approveDeviation: (id, data) =>
    api.post(`${BASE}/assets/${id}/approve-deviation`, data || { approved: true }),
  listDepreciationRuns: (params) =>
    api.get(`${BASE}/depreciation-runs`, { params }),
  createDepreciationRun: (data) => api.post(`${BASE}/depreciation-runs`, data),
  getDepreciationRun: (id) => api.get(`${BASE}/depreciation-runs/${id}`),
  postDepreciationRun: (id) => api.post(`${BASE}/depreciation-runs/${id}/post`),
  listInventories: (params) => api.get(`${BASE}/inventories`, { params }),
  createInventory: (data) => api.post(`${BASE}/inventories`, data),
  addInventoryLines: (id, lines) =>
    api.post(`${BASE}/inventories/${id}/lines`, lines),
  submitInventory: (id) => api.post(`${BASE}/inventories/${id}/submit`),
  listDisposals: (params) => api.get(`${BASE}/disposals`, { params }),
  createDisposal: (data) => api.post(`${BASE}/disposals`, data),
  decideDisposal: (id, data) =>
    api.post(`${BASE}/disposals/${id}/decide`, data || { approved: true }),
  postDisposal: (id) => api.post(`${BASE}/disposals/${id}/post`),
  listConversions: (params) => api.get(`${BASE}/conversions`, { params }),
  createConversion: (data) => api.post(`${BASE}/conversions`, data),
  decideConversion: (id, data) =>
    api.post(`${BASE}/conversions/${id}/decide`, data || { approved: true }),
  postConversion: (id) => api.post(`${BASE}/conversions/${id}/post`),
};

export default fixedAssetLifecycleApi;
