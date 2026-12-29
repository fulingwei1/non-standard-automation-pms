import { api } from "./client.js";

const prefix = "/period-closing";

export const periodClosingApi = {
  listPeriods: (params) => api.get(`${prefix}/periods`, { params }),
  createPeriod: (period) => api.post(`${prefix}/periods`, { period }),
  getPeriod: (period) => api.get(`${prefix}/periods/${period}`),
  runChecklist: (period) => api.post(`${prefix}/periods/${period}/checklist`),
  getChecklist: (period) => api.get(`${prefix}/periods/${period}/checklist`),
  close: (period, body) => api.post(`${prefix}/periods/${period}/close`, body),
  reopen: (period, body) => api.post(`${prefix}/periods/${period}/reopen`, body),
  guardCheck: (body) => api.post(`${prefix}/guard/check`, body),
  generateVouchers: (period) =>
    api.post(`${prefix}/periods/${period}/vouchers/generate`),
  previewVouchers: (period) => api.get(`${prefix}/periods/${period}/vouchers`),
  exportVouchers: (period, format = "kingdee") =>
    api.get(`${prefix}/periods/${period}/vouchers/export`, {
      params: { format },
      responseType: "blob",
    }),
  exportAuditWorkbook: (period) =>
    api.get(`${prefix}/periods/${period}/audit-workbook`, {
      responseType: "blob",
    }),
  listAuditLogs: (period, params) =>
    api.get(`${prefix}/periods/${period}/audit-logs`, { params }),
};
