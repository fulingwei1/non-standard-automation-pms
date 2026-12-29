import { api } from "./client.js";

const BASE = "/enterprise-budget";

export const enterpriseBudgetApi = {
  listPlans: (params) => api.get(`${BASE}/plans`, { params }),
  getPlan: (id) => api.get(`${BASE}/plans/${id}`),
  createPlan: (data) => api.post(`${BASE}/plans`, data),
  updatePlanLines: (id, data) => api.put(`${BASE}/plans/${id}/lines`, data),
  submitPlan: (id) => api.post(`${BASE}/plans/${id}/submit`),
  approvePlan: (id, data) => api.post(`${BASE}/plans/${id}/approve`, data),
  createVersion: (id, data) => api.post(`${BASE}/plans/${id}/versions`, data),

  getThreshold: () => api.get(`${BASE}/thresholds`),
  updateThreshold: (data) => api.put(`${BASE}/thresholds`, data),
  checkAvailability: (data) => api.post(`${BASE}/availability/check`, data),

  reserve: (data) => api.post(`${BASE}/reservations`, data),
  postReservation: (id) => api.post(`${BASE}/reservations/${id}/post`),
  releaseReservation: (id) => api.post(`${BASE}/reservations/${id}/release`),

  listAdjustments: (params) => api.get(`${BASE}/adjustments`, { params }),
  createAdjustment: (data) => api.post(`${BASE}/adjustments`, data),
  submitAdjustment: (id) => api.post(`${BASE}/adjustments/${id}/submit`),
  approveAdjustment: (id, data) => api.post(`${BASE}/adjustments/${id}/approve`, data),

  getBoard: (params) => api.get(`${BASE}/board`, { params }),
  getForecast: (params) => api.get(`${BASE}/forecast`, { params }),
  exportExecutionCsv: (params) =>
    api.get(`${BASE}/export/execution.csv`, { params, responseType: "text" }),
  getAccountPools: () => api.get(`${BASE}/meta/account-pools`),
};
