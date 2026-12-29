import { api } from "./client.js";

const BASE = "/rd-prototype-ledger";

export const rdPrototypeApi = {
  list: (params) => api.get(`${BASE}/prototypes`, { params }),
  get: (id) => api.get(`${BASE}/prototypes/${id}`),
  create: (data) => api.post(`${BASE}/prototypes`, data),
  update: (id, data) => api.put(`${BASE}/prototypes/${id}`, data),
  changeStatus: (id, data) => api.post(`${BASE}/prototypes/${id}/status`, data),
  addMovement: (id, data) => api.post(`${BASE}/prototypes/${id}/movements`, data),
  exportCsv: (params) =>
    api.get(`${BASE}/prototypes/export/csv`, { params, responseType: "blob" }),
  exportExcel: (params) =>
    api.get(`${BASE}/prototypes/export/excel`, { params, responseType: "blob" }),
};

export const rdScrapApi = {
  list: (params) => api.get(`${BASE}/scraps`, { params }),
  get: (id) => api.get(`${BASE}/scraps/${id}`),
  create: (data) => api.post(`${BASE}/scraps`, data),
  update: (id, data) => api.put(`${BASE}/scraps/${id}`, data),
  submit: (id) => api.post(`${BASE}/scraps/${id}/submit`),
  approve: (id, data) => api.post(`${BASE}/scraps/${id}/approve`, data),
  dispose: (id, data) => api.post(`${BASE}/scraps/${id}/dispose`, data),
  exportCsv: (params) =>
    api.get(`${BASE}/scraps/export/csv`, { params, responseType: "blob" }),
  exportExcel: (params) =>
    api.get(`${BASE}/scraps/export/excel`, { params, responseType: "blob" }),
};

export const rdPrototypeSummaryApi = {
  get: (params) => api.get(`${BASE}/summary`, { params }),
  exportCsv: (params) =>
    api.get(`${BASE}/summary/export/csv`, { params, responseType: "blob" }),
  exportExcel: (params) =>
    api.get(`${BASE}/summary/export/excel`, { params, responseType: "blob" }),
};
