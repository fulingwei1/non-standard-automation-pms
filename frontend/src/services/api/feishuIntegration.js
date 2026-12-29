import api from "./client";

const prefix = "/integrations/feishu";

export const feishuIntegrationApi = {
  getSettings: () => api.get(`${prefix}/settings`),
  updateSettings: (payload) => api.put(`${prefix}/settings`, payload),
  listScenarios: () => api.get(`${prefix}/scenarios`),
  previewCard: (payload) => api.post(`${prefix}/preview-card`, payload),
  testSend: (payload) => api.post(`${prefix}/test-send`, payload),
  listLogs: (params) => api.get(`${prefix}/logs`, { params }),
};
