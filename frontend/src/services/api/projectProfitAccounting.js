import { api } from "./client";

const BASE = "/project-profit-accounting";

export const projectProfitAccountingApi = {
  getProjectProfit: (projectId, params) =>
    api.get(`${BASE}/projects/${projectId}/profit`, { params }),
  companySummary: (params) => api.get(`${BASE}/company/summary`, { params }),
  warrantyLedger: (projectId) =>
    api.get(`${BASE}/projects/${projectId}/warranty-ledger`),
  accrueProvision: (data) => api.post(`${BASE}/warranty-provision/accrue`, data),
  reverseProvision: (data) => api.post(`${BASE}/warranty-provision/reverse`, data),
  getProvisionRate: (params) =>
    api.get(`${BASE}/warranty-provision/rate`, { params }),
  putProvisionRate: (data) => api.put(`${BASE}/warranty-provision/rate`, data),
  createAllocation: (data) => api.post(`${BASE}/allocations`, data),
  createPostAcceptanceExpense: (data) =>
    api.post(`${BASE}/post-acceptance-expenses`, data),
  createSnapshot: (projectId) =>
    api.post(`${BASE}/projects/${projectId}/snapshot`),
  ipoExportUrl: (projectId) => `${BASE}/projects/${projectId}/ipo-export`,
  getAllocationScheme: (params) =>
    api.get(`${BASE}/allocation-scheme`, { params }),
  putAllocationScheme: (data) => api.put(`${BASE}/allocation-scheme`, data),
  listSchemeAudits: (params) =>
    api.get(`${BASE}/allocation-scheme/audits`, { params }),
  upsertCommonPool: (data) => api.put(`${BASE}/common-pools`, data),
  allocationComparison: (params) =>
    api.get(`${BASE}/allocation-comparison`, { params }),
  allocationComparisonExportUrl: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return `${BASE}/allocation-comparison/export${qs ? `?${qs}` : ""}`;
  },
};
