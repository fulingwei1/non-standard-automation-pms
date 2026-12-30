import api from "./client";

const prefix = "/finance/erp-connector";

export const erpConnectorApi = {
  getMeta: () => api.get(`${prefix}/meta`),
  getDashboard: () => api.get(`${prefix}/dashboard`),

  listConnectors: () => api.get(`${prefix}/connectors`),
  createConnector: (body) => api.post(`${prefix}/connectors`, body),
  updateConnector: (id, body) => api.put(`${prefix}/connectors/${id}`, body),
  deleteConnector: (id) => api.delete(`${prefix}/connectors/${id}`),
  testConnector: (id) => api.post(`${prefix}/connectors/${id}/test`),

  listMappings: (params) => api.get(`${prefix}/mappings`, { params }),
  unmappedSummary: () => api.get(`${prefix}/mappings/unmapped-summary`),
  upsertMapping: (body) => api.post(`${prefix}/mappings`, body),
  deleteMapping: (id) => api.delete(`${prefix}/mappings/${id}`),

  syncImport: (body) => api.post(`${prefix}/sync/import`, body),
  listBatches: (params) => api.get(`${prefix}/batches`, { params }),
  getBatch: (id) => api.get(`${prefix}/batches/${id}`),
  listBatchErrors: (id, params) =>
    api.get(`${prefix}/batches/${id}/errors`, { params }),
  exportBatchErrors: (id) =>
    api.get(`${prefix}/batches/${id}/errors/export`, { responseType: "blob" }),
  rerunBatch: (id) => api.post(`${prefix}/batches/${id}/rerun`),
};

export default erpConnectorApi;
