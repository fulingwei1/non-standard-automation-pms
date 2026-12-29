import { api } from "./client.js";

/**
 * 现场调试移动端 / 闭环 API 客户端
 */
export const fieldCommissioningApi = {
  // —— 兼容旧 /field/* ——
  list: (params) => api.get("/field/tasks", { params }),
  detail: (id) => api.get(`/field/tasks/${id}`),
  checkin: (id, data) => api.post(`/field/tasks/${id}/checkin`, data),
  updateProgress: (id, data) => api.post(`/field/tasks/${id}/progress`, data),
  reportIssue: (id, data) => api.post(`/field/tasks/${id}/issue`, data),
  complete: (id, data) => api.post(`/field/tasks/${id}/complete`, data),
  dashboard: () => api.get("/field/dashboard"),

  // —— F13 闭环 /field-commissioning/* ——
  loop: {
    listTasks: (params) => api.get("/field-commissioning/tasks", { params }),
    createTask: (data) => api.post("/field-commissioning/tasks", data),
    getTask: (id) => api.get(`/field-commissioning/tasks/${id}`),
    updateTask: (id, data) => api.patch(`/field-commissioning/tasks/${id}`, data),
    updateChecklistItem: (itemId, data) =>
      api.put(`/field-commissioning/checklist-items/${itemId}`, data),
    dashboard: () => api.get("/field-commissioning/dashboard"),
    reportIssue: (taskId, data) =>
      api.post(`/field-commissioning/tasks/${taskId}/issues`, data),
    escalateEcn: (issueId, data) =>
      api.post(`/field-commissioning/issues/${issueId}/ecn`, data),
    closeIssue: (issueId, data) =>
      api.post(`/field-commissioning/issues/${issueId}/close`, data),
    searchKnowledge: (params) =>
      api.get("/field-commissioning/knowledge", { params }),
    createExpense: (taskId, data) =>
      api.post(`/field-commissioning/tasks/${taskId}/expenses`, data),
    submitConfirmation: (taskId, data) =>
      api.post(`/field-commissioning/tasks/${taskId}/confirmations`, data),
  },
};
