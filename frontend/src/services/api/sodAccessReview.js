import { api } from "./client.js";

export const sodAccessReviewApi = {
  listRules: (params) => api.get("/sod-access-review/rules", { params }),
  createRule: (data) => api.post("/sod-access-review/rules", data),
  updateRule: (id, data) => api.put(`/sod-access-review/rules/${id}`, data),
  toggleRule: (id) => api.post(`/sod-access-review/rules/${id}/toggle`),
  deleteRule: (id) => api.delete(`/sod-access-review/rules/${id}`),
  generateCampaign: (data) => api.post("/sod-access-review/campaigns/generate", data),
  listCampaigns: (params) => api.get("/sod-access-review/campaigns", { params }),
  listCampaignItems: (id, params) =>
    api.get(`/sod-access-review/campaigns/${id}/items`, { params }),
  confirmItem: (campaignId, itemId, data) =>
    api.post(`/sod-access-review/campaigns/${campaignId}/items/${itemId}/confirm`, data),
  revokeRedundant: (campaignId) =>
    api.post(`/sod-access-review/campaigns/${campaignId}/revoke-redundant`),
  exportMatrix: (format = "csv") =>
    api.get("/sod-access-review/export/matrix", {
      params: { format },
      responseType: "blob",
    }),
  exportAudit: (format = "csv") =>
    api.get("/sod-access-review/export/audit", {
      params: { format },
      responseType: "blob",
    }),
  getAdmin2faPolicy: () => api.get("/sod-access-review/security-policy/admin-2fa"),
  setAdmin2faPolicy: (enabled) =>
    api.put("/sod-access-review/security-policy/admin-2fa", null, {
      params: { enabled },
    }),
};

export default sodAccessReviewApi;
