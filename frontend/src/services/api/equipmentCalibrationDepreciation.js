import { api } from "./client";

const prefix = "/equipment-calibration-depreciation";

export const equipmentCalibrationApi = {
  listAssets: (params) => api.get(`${prefix}/assets`, { params }),
  createAsset: (data) => api.post(`${prefix}/assets`, data),
  updateAsset: (id, data) => api.patch(`${prefix}/assets/${id}`, data),
  getAsset: (id) => api.get(`${prefix}/assets/${id}`),
  preUseCheck: (id, data = {}) =>
    api.post(`${prefix}/assets/${id}/pre-use-check`, data),
  uploadCertificate: (id, data) =>
    api.post(`${prefix}/assets/${id}/certificates`, data),
  listAuditLogs: (id) => api.get(`${prefix}/assets/${id}/audit-logs`),
  listMachineHours: (params) => api.get(`${prefix}/machine-hours`, { params }),
  createMachineHour: (data) => api.post(`${prefix}/machine-hours`, data),
  generateDepreciation: (data) =>
    api.post(`${prefix}/depreciation/generate`, data),
  listDepreciation: (period) => api.get(`${prefix}/depreciation/${period}`),
  exportDepreciationCsv: (period) =>
    api.get(`${prefix}/depreciation/${period}/export.csv`, {
      responseType: "blob",
    }),
};
