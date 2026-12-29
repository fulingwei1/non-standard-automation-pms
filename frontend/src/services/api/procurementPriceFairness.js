import api from "./client.js";

export const procurementPriceFairnessApi = {
  getConfig: () => api.get("/procurement-price-fairness/config"),
  updateConfig: (data) => api.put("/procurement-price-fairness/config", data),
  listRfqs: (params) => api.get("/procurement-price-fairness/rfqs", { params }),
  getRfq: (id) => api.get(`/procurement-price-fairness/rfqs/${id}`),
  createRfq: (data) => api.post("/procurement-price-fairness/rfqs", data),
  addQuote: (rfqId, data) =>
    api.post(`/procurement-price-fairness/rfqs/${rfqId}/quotes`, data),
  submitSingleSource: (rfqId, data) =>
    api.post(`/procurement-price-fairness/rfqs/${rfqId}/single-source`, data),
  award: (rfqId, data) =>
    api.post(`/procurement-price-fairness/rfqs/${rfqId}/award`, data),
  listApprovals: (params) =>
    api.get("/procurement-price-fairness/approvals", { params }),
  decideApproval: (id, data) =>
    api.post(`/procurement-price-fairness/approvals/${id}/decide`, data),
  listHistory: (params) =>
    api.get("/procurement-price-fairness/history-prices", { params }),
  rebuildHistory: () =>
    api.post("/procurement-price-fairness/history-prices/rebuild"),
  listAlerts: () => api.get("/procurement-price-fairness/alerts"),
  exportUrl: () => "/api/v1/procurement-price-fairness/export",
};

export default procurementPriceFairnessApi;
