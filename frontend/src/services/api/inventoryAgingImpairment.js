import { api } from "./client";

const prefix = "/inventory-aging-impairment";

export const inventoryAgingImpairmentApi = {
  meta: () => api.get(`${prefix}/meta`),
  summary: (asOfDate) =>
    api.get(`${prefix}/summary`, {
      params: asOfDate ? { as_of_date: asOfDate } : {},
    }),
  policies: () => api.get(`${prefix}/policies`),
  upsertPolicy: (body) => api.put(`${prefix}/policies`, body),
  listWorksheets: (params) => api.get(`${prefix}/worksheets`, { params }),
  createWorksheet: (body) => api.post(`${prefix}/worksheets`, body),
  getWorksheet: (id) => api.get(`${prefix}/worksheets/${id}`),
  confirmWorksheet: (id, body = {}) =>
    api.post(`${prefix}/worksheets/${id}/confirm`, body),
  exportCsvUrl: (id) => `${prefix}/worksheets/${id}/export.csv`,
  listStaleItems: (params) => api.get(`${prefix}/stale-items`, { params }),
  updateStaleItem: (id, body) => api.patch(`${prefix}/stale-items/${id}`, body),
  auditLogs: (params) => api.get(`${prefix}/audit-logs`, { params }),
  matchSlowMoving: (body) =>
    api.post(`${prefix}/slow-moving/match-candidates`, body),
  reserveReuse: (body) =>
    api.post(`${prefix}/slow-moving/reserve-reuse`, body),
  skipJustification: (body) =>
    api.post(`${prefix}/slow-moving/skip-justification`, body),
  reuseDashboard: () => api.get(`${prefix}/slow-moving/reuse-dashboard`),
};
