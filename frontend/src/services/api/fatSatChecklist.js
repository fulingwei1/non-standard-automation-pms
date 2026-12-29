import { api } from "./client";

const prefix = "/fat-sat-checklist";

export const fatSatChecklistApi = {
  listGroups: () => api.get(`${prefix}/groups`),
  listTemplates: (params) => api.get(`${prefix}/templates`, { params }),
  getTemplate: (id) => api.get(`${prefix}/templates/${id}`),
  createTemplate: (data) => api.post(`${prefix}/templates`, data),
  updateTemplate: (id, data) => api.put(`${prefix}/templates/${id}`, data),
  addTemplateItem: (templateId, data) =>
    api.post(`${prefix}/templates/${templateId}/items`, data),
  updateTemplateItem: (itemId, data) =>
    api.put(`${prefix}/template-items/${itemId}`, data),
  deleteTemplateItem: (itemId) => api.delete(`${prefix}/template-items/${itemId}`),

  listRuns: (params) => api.get(`${prefix}/runs`, { params }),
  getRun: (id) => api.get(`${prefix}/runs/${id}`),
  createRun: (data) => api.post(`${prefix}/runs`, data),
  startRun: (id) => api.post(`${prefix}/runs/${id}/start`),
  updateResult: (resultId, data) => api.put(`${prefix}/results/${resultId}`, data),
  exportRun: (id) => api.get(`${prefix}/runs/${id}/export`),

  listDefects: (params) => api.get(`${prefix}/defects`, { params }),
  getDefect: (id) => api.get(`${prefix}/defects/${id}`),
  updateDefect: (id, data) => api.put(`${prefix}/defects/${id}`, data),
  closeDefect: (id, data) => api.post(`${prefix}/defects/${id}/close`, data),

  signInternal: (runId, data) =>
    api.post(`${prefix}/runs/${runId}/sign/internal`, data),
  signCustomer: (runId, data) =>
    api.post(`${prefix}/runs/${runId}/sign/customer`, data),
  getRelease: (id) => api.get(`${prefix}/releases/${id}`),

  shipmentGate: (projectId) => api.get(`${prefix}/gate/shipment/${projectId}`),
  finalGate: (projectId) => api.get(`${prefix}/gate/final/${projectId}`),
};

export default fatSatChecklistApi;
