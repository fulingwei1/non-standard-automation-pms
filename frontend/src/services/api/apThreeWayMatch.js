import { api } from "./client.js";

const prefix = "/ap-three-way-match";

export const apThreeWayMatchApi = {
  getDashboard: () => api.get(`${prefix}/dashboard`),
  getConfig: () => api.get(`${prefix}/config`),
  updateConfig: (data) => api.put(`${prefix}/config`, data),
  listInvoices: (params) => api.get(`${prefix}/invoices`, { params }),
  createInvoice: (data) => api.post(`${prefix}/invoices`, data),
  runMatch: (data) => api.post(`${prefix}/matches/run`, data),
  listMatches: (params) => api.get(`${prefix}/matches`, { params }),
  postPayable: (matchId) => api.post(`${prefix}/matches/${matchId}/post-payable`),
  listExceptions: (params) => api.get(`${prefix}/exceptions`, { params }),
  createException: (data) => api.post(`${prefix}/exceptions`, data),
  decideException: (id, data) => api.post(`${prefix}/exceptions/${id}/decide`, data),
  listPayables: (params) => api.get(`${prefix}/payables`, { params }),
  getAging: () => api.get(`${prefix}/aging`),
  listPayments: (params) => api.get(`${prefix}/payments`, { params }),
  createPayment: (data) => api.post(`${prefix}/payments`, data),
  submitPayment: (id) => api.post(`${prefix}/payments/${id}/submit`),
  decidePayment: (id, data) => api.post(`${prefix}/payments/${id}/decide`, data),
  executePayment: (id) => api.post(`${prefix}/payments/${id}/execute`),
  exportAudit: (format = "csv") =>
    api.get(`${prefix}/audit-export`, {
      params: { format },
      responseType: "blob",
    }),
};
