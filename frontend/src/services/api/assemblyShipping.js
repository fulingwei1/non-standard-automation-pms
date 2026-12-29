import { api } from "./client.js";

const prefix = "/assembly-shipping";

export const assemblyShippingApi = {
  // —— 装配联调 ——
  listTasks: (params) => api.get(`${prefix}/assembly-tasks`, { params }),
  createTask: (data) => api.post(`${prefix}/assembly-tasks`, data),
  getTask: (id) => api.get(`${prefix}/assembly-tasks/${id}`),
  updateTask: (id, data) => api.patch(`${prefix}/assembly-tasks/${id}`, data),
  advanceTask: (id, data = {}) =>
    api.post(`${prefix}/assembly-tasks/${id}/advance`, data),
  reportBlocker: (id, data) =>
    api.post(`${prefix}/assembly-tasks/${id}/blockers`, data),
  resolveBlocker: (blockerId, data = {}) =>
    api.post(`${prefix}/assembly-tasks/blockers/${blockerId}/resolve`, data),
  assemblySummary: (params) =>
    api.get(`${prefix}/assembly-tasks/summary`, { params }),

  // —— 发运签收 ——
  listShipments: (params) => api.get(`${prefix}/shipments`, { params }),
  createShipment: (data) => api.post(`${prefix}/shipments`, data),
  getShipment: (id) => api.get(`${prefix}/shipments/${id}`),
  shipmentKpi: (params) => api.get(`${prefix}/shipments/kpi`, { params }),
  gatePreview: (projectId, params) =>
    api.get(`${prefix}/shipments/gate-preview/${projectId}`, { params }),
  passGate: (id) => api.post(`${prefix}/shipments/${id}/pass-gate`),
  markPacked: (id) => api.post(`${prefix}/shipments/${id}/pack`),
  ship: (id, data) => api.post(`${prefix}/shipments/${id}/ship`, data),
  arrive: (id, data = {}) => api.post(`${prefix}/shipments/${id}/arrive`, data),
  sign: (id, data) => api.post(`${prefix}/shipments/${id}/sign`, data),
  financeOverride: (id, data) =>
    api.post(`${prefix}/shipments/${id}/finance-override`, data),
  addPackingItem: (id, data) =>
    api.post(`${prefix}/shipments/${id}/packing-items`, data),
  exportPacking: (id, fmt = "markdown") =>
    api.get(`${prefix}/shipments/${id}/packing-export`, { params: { fmt } }),
};
