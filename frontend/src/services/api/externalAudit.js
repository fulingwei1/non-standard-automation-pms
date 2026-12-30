import { api } from "./client.js";

export const externalAuditApi = {
  getDashboard: () => api.get("/system/external-audit/dashboard"),
  listScopes: () => api.get("/system/external-audit/scopes"),
  listGrants: (params) => api.get("/system/external-audit/grants", { params }),
  getGrant: (id) => api.get(`/system/external-audit/grants/${id}`),
  issueGrant: (data) => api.post("/system/external-audit/grants", data),
  extendGrant: (id, data) => api.post(`/system/external-audit/grants/${id}/extend`, data),
  revokeGrant: (id, data) => api.post(`/system/external-audit/grants/${id}/revoke`, data),
  updateGrant: (id, data) => api.patch(`/system/external-audit/grants/${id}`, data),
  listAccessLogs: (params) => api.get("/system/external-audit/access-logs", { params }),
  exportAccessLogs: (params) =>
    api.get("/system/external-audit/access-logs/export", {
      params,
      responseType: "blob",
    }),
};

export default externalAuditApi;
