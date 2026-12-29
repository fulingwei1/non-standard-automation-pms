import api from "./client.js";

export const longLeadKitApi = {
  getConfig: () => api.get("/long-lead-kit/config"),
  updateConfig: (data) => api.put("/long-lead-kit/config", data),
  markMaterial: (data) => api.post("/long-lead-kit/materials/mark", data),
  getBoard: (params) => api.get("/long-lead-kit/board", { params }),
  getProject: (projectId, params) =>
    api.get(`/long-lead-kit/projects/${projectId}`, { params }),
  listBottlenecks: (params) => api.get("/long-lead-kit/bottlenecks", { params }),
  createExpediteLog: (itemId, data) =>
    api.post(`/long-lead-kit/bottlenecks/${itemId}/expedite-logs`, data),
  listExpediteLogs: (itemId) =>
    api.get(`/long-lead-kit/bottlenecks/${itemId}/expedite-logs`),
  listPromiseHistories: (params) =>
    api.get("/long-lead-kit/promise-histories", { params }),
  createAlternative: (itemId, data) =>
    api.post(`/long-lead-kit/bottlenecks/${itemId}/alternatives`, data),
  exportUrl: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return `/api/v1/long-lead-kit/export${qs ? `?${qs}` : ""}`;
  },
};

export default longLeadKitApi;
