import { api } from "./client";

const prefix = "/warranty-spare-parts";

export const warrantySparePartsApi = {
  listWarranties: (params) =>
    api.get(`${prefix}/equipment-warranties`, { params }),
  syncProjectWarranties: (projectId, data = {}) =>
    api.post(`${prefix}/projects/${projectId}/sync-warranties`, data),
  evaluateChargeBoundary: (data) =>
    api.post(`${prefix}/charge-boundary`, data),
  listQuotes: (params) => api.get(`${prefix}/quotes`, { params }),
  getQuote: (id) => api.get(`${prefix}/quotes/${id}`),
  createQuote: (data) => api.post(`${prefix}/quotes`, data),
  sendQuote: (id) => api.post(`${prefix}/quotes/${id}/send`),
  confirmQuote: (id) => api.post(`${prefix}/quotes/${id}/confirm`),
  fulfillQuote: (id) => api.post(`${prefix}/quotes/${id}/fulfill`),
  recordPayment: (id, data) =>
    api.post(`${prefix}/quotes/${id}/payments`, data),
  listWearParts: (params) => api.get(`${prefix}/wear-parts`, { params }),
  createWearPart: (data) => api.post(`${prefix}/wear-parts`, data),
  markWearReplaced: (id, params) =>
    api.post(`${prefix}/wear-parts/${id}/replaced`, null, { params }),
  generateReminders: (params) =>
    api.post(`${prefix}/wear-parts/reminders/generate`, null, { params }),
  listReminders: (params) =>
    api.get(`${prefix}/wear-parts/reminders`, { params }),
  followReminder: (id, data = {}) =>
    api.post(`${prefix}/wear-parts/reminders/${id}/follow`, data),
  convertReminder: (id, data) =>
    api.post(`${prefix}/wear-parts/reminders/${id}/convert`, data),
  dashboard: (params) => api.get(`${prefix}/dashboard`, { params }),
};
