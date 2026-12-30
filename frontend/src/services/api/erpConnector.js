import api from "./client";

const prefix = "/finance/erp-connector";
// 在线拉取与大批量清洗耗时较长
const slow = { timeout: 120000 };

export const erpConnectorApi = {
  getMeta: () => api.get(`${prefix}/meta`),
  getTemplate: (params) => api.get(`${prefix}/templates`, { params }),
  getDashboard: () => api.get(`${prefix}/dashboard`),

  listConnectors: () => api.get(`${prefix}/connectors`),
  createConnector: (body) => api.post(`${prefix}/connectors`, body),
  updateConnector: (id, body) => api.put(`${prefix}/connectors/${id}`, body),
  deleteConnector: (id) => api.delete(`${prefix}/connectors/${id}`),
  testConnector: (id) => api.post(`${prefix}/connectors/${id}/test`, null, slow),

  listMappings: (params) => api.get(`${prefix}/mappings`, { params }),
  unmappedSummary: () => api.get(`${prefix}/mappings/unmapped-summary`),
  importExistingMappings: () => api.post(`${prefix}/mappings/import-existing`),
  upsertMapping: (body) => api.post(`${prefix}/mappings`, body),
  updateMapping: (id, body) => api.put(`${prefix}/mappings/${id}`, body),
  deleteMapping: (id) => api.delete(`${prefix}/mappings/${id}`),

  syncImport: (body) => api.post(`${prefix}/sync/import`, body, slow),
  listBatches: (params) => api.get(`${prefix}/batches`, { params }),
  listBatchRecords: (id, params) =>
    api.get(`${prefix}/batches/${id}/records`, { params }),
  listBatchErrors: (id, params) =>
    api.get(`${prefix}/batches/${id}/errors`, { params }),
  exportBatchErrors: (id) =>
    api.get(`${prefix}/batches/${id}/errors/export`, { responseType: "blob" }),
  rerunBatch: (id, body = {}) => api.post(`${prefix}/batches/${id}/rerun`, body, slow),
  publishEvidence: (id) =>
    api.post(`${prefix}/batches/${id}/publish-evidence`, null, slow),

  getRdmOverview: () => api.get(`${prefix}/rdm/overview`),
  listRdmAlerts: (params) => api.get(`${prefix}/rdm/alerts`, { params }),
  simulateRdm: () => api.post(`${prefix}/rdm/simulate`, null, slow),
};

export default erpConnectorApi;
