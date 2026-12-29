import { api } from "./client.js";

const prefix = "/related-party-control";

export const relatedPartyControlApi = {
  getConfig: () => api.get(`${prefix}/config`),
  updateConfig: (data) => api.put(`${prefix}/config`, data),

  listParties: (params) => api.get(`${prefix}/parties`, { params }),
  getParty: (id) => api.get(`${prefix}/parties/${id}`),
  createParty: (data) => api.post(`${prefix}/parties`, data),
  updateParty: (id, data) => api.put(`${prefix}/parties/${id}`, data),

  listReviews: (params) => api.get(`${prefix}/reviews`, { params }),
  createReview: (data) => api.post(`${prefix}/reviews`, data),
  listAuditLogs: (params) => api.get(`${prefix}/audit-logs`, { params }),

  listTransactions: (params) => api.get(`${prefix}/transactions`, { params }),
  createTransaction: (data) => api.post(`${prefix}/transactions`, data),
  getTransaction: (id) => api.get(`${prefix}/transactions/${id}`),
  approveTransaction: (id, data) =>
    api.post(`${prefix}/transactions/${id}/approve`, data),
  settleTransaction: (id) => api.post(`${prefix}/transactions/${id}/settle`),
  disclosureSummary: (params) =>
    api.get(`${prefix}/disclosure-summary`, { params }),

  listFundLedgers: (params) => api.get(`${prefix}/fund-ledgers`, { params }),
  createFundLedger: (data) => api.post(`${prefix}/fund-ledgers`, data),
  settleFundLedger: (id, data) =>
    api.post(`${prefix}/fund-ledgers/${id}/settle`, data),
  listFundAlerts: (params) => api.get(`${prefix}/fund-alerts`, { params }),

  exportRelatedParties: (fmt = "json") =>
    api.get(`${prefix}/exports/related-parties`, {
      params: { fmt },
      responseType: "blob",
    }),
  exportFairness: (fmt = "json") =>
    api.get(`${prefix}/exports/fairness`, {
      params: { fmt },
      responseType: "blob",
    }),
  exportFundLedgers: (fmt = "json") =>
    api.get(`${prefix}/exports/fund-ledgers`, {
      params: { fmt },
      responseType: "blob",
    }),
};
