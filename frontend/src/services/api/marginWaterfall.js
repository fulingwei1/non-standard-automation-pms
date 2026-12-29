import { api } from "./client";

const BASE = "/margin-waterfall";

export const marginWaterfallApi = {
  getProjectWaterfall: (projectId, params) =>
    api.get(`${BASE}/projects/${projectId}`, { params }),
  getRedlight: (params) => api.get(`${BASE}/redlight`, { params }),
  listPostMortems: (params) => api.get(`${BASE}/post-mortems`, { params }),
  getPostMortem: (id) => api.get(`${BASE}/post-mortems/${id}`),
  generatePostMortem: (data) => api.post(`${BASE}/post-mortems/generate`, data),
  updatePostMortem: (id, data) => api.patch(`${BASE}/post-mortems/${id}`, data),
  approvePostMortem: (id) => api.post(`${BASE}/post-mortems/${id}/approve`),
  exportPostMortemUrl: (id, fmt = "json") =>
    `${BASE}/post-mortems/${id}/export?fmt=${encodeURIComponent(fmt)}`,
};
