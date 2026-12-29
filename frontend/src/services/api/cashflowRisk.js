import { api } from "./client";

const prefix = "/cashflow-risk";

export const cashflowRiskApi = {
  getConfig: () => api.get(`${prefix}/config`),
  updateConfig: (data) => api.put(`${prefix}/config`, data),
  calculateOccupation: (data) => api.post(`${prefix}/occupation/calculate`, data),
  compareSchemes: (data) => api.post(`${prefix}/occupation/compare`, data),
  listSnapshots: (params) => api.get(`${prefix}/occupation/snapshots`, { params }),
  shipCheck: (deliveryId) => api.get(`${prefix}/ship-check/${deliveryId}`),
  requestSpecialShip: (data) => api.post(`${prefix}/special-ship/request`, data),
  reviewSpecialShip: (id, data) =>
    api.post(`${prefix}/special-ship/${id}/review`, data),
  listSpecialShips: (params) => api.get(`${prefix}/special-ship`, { params }),
  agingOverdue: (params) => api.get(`${prefix}/aging/overdue`, { params }),
  createCollection: (data) => api.post(`${prefix}/collections`, data),
  listCollections: (params) => api.get(`${prefix}/collections`, { params }),
  warrantyUpcoming: (params) => api.get(`${prefix}/warranty/upcoming`, { params }),
  forecast: (params) => api.get(`${prefix}/forecast`, { params }),
  dashboard: (params) => api.get(`${prefix}/dashboard`, { params }),
};
