import { api } from "./client.js";

/**
 * 验收止损闭环 API 客户端
 */
export const acceptanceLossApi = {
  getConfig: () => api.get("/acceptance-loss/config"),
  updateConfig: (data) => api.put("/acceptance-loss/config", data),
  getProjectTerms: (projectId) =>
    api.get(`/acceptance-loss/projects/${projectId}/terms`),
  upsertProjectTerms: (projectId, data) =>
    api.put(`/acceptance-loss/projects/${projectId}/terms`, data),

  listStandbys: (params) => api.get("/acceptance-loss/standbys", { params }),
  createStandby: (data) => api.post("/acceptance-loss/standbys", data),
  confirmStandby: (id, data) =>
    api.post(`/acceptance-loss/standbys/${id}/confirm`, data),
  voidStandby: (id) => api.post(`/acceptance-loss/standbys/${id}/void`),
  costStrip: (projectId) =>
    api.get(`/acceptance-loss/projects/${projectId}/cost-strip`),
  overagePreview: (projectId) =>
    api.get(`/acceptance-loss/projects/${projectId}/overage-preview`),
  generateOverageVo: (data) => api.post("/acceptance-loss/overage-vos", data),

  burnDashboard: (params) =>
    api.get("/acceptance-loss/burn/dashboard", { params }),
  evaluateBurn: (projectId) =>
    api.get(`/acceptance-loss/burn/projects/${projectId}`),
  handleBurnAlert: (alertId, data) =>
    api.post(`/acceptance-loss/burn/alerts/${alertId}/handle`, data),

  listTechMetrics: (params) =>
    api.get("/acceptance-loss/tech-metrics", { params }),
  createTechMetric: (data) => api.post("/acceptance-loss/tech-metrics", data),

  checkFatGate: (projectId) =>
    api.get(`/acceptance-loss/fat-gate/projects/${projectId}`),
  createFatOverride: (data) =>
    api.post("/acceptance-loss/fat-gate/overrides", data),

  overdueLedger: (params) =>
    api.get("/acceptance-loss/overdue-ledger", { params }),
  listReminders: (params) => api.get("/acceptance-loss/reminders", { params }),
  createReminder: (data) => api.post("/acceptance-loss/reminders", data),
  projectOverdueStatus: (projectId) =>
    api.get(`/acceptance-loss/projects/${projectId}/overdue-status`),
};
