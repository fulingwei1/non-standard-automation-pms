import { api } from "./client.js";

const emptyItemsResponse = () =>
  Promise.resolve({
    data: { items: [] },
    formatted: { items: [] },
  });


export const ecnApi = {
  list: (params) => api.get("/ecns", { params }),
  get: (id) => api.get(`/ecns/${id}`),
  getDetail: (id) => api.get(`/ecns/${id}`),
  create: (data) => api.post("/ecns", data),
  update: (id, data) => api.put(`/ecns/${id}`, data),
  submit: (id, data) => api.put(`/ecns/${id}/submit`, data || {}),
  cancel: (id) => api.put(`/ecns/${id}/cancel`),
  // Evaluations
  getEvaluations: (id) => api.get(`/ecns/${id}/evaluations`),
  createEvaluation: (id, data) => api.post(`/ecns/${id}/evaluations`, data),
  getEvaluation: (evalId) => api.get(`/ecn-evaluations/${evalId}`),
  submitEvaluation: (evalId) => api.put(`/ecn-evaluations/${evalId}/submit`),
  getEvaluationSummary: (id) => api.get(`/ecns/${id}/evaluation-summary`),
  // Approvals - using unified approval engine
  getApprovals: (id) => api.get(`/ecns/approval/status/${id}`),
  submitApproval: (data) => api.post("/ecns/approval/submit", data),
  getPendingApprovals: () => api.get("/ecns/approval/pending"),
  performApprovalAction: (data) => api.post("/ecns/approval/action", data),
  batchApprovalAction: (data) => api.post("/ecns/approval/batch-action", data),
  withdrawApproval: (data) => api.post("/ecns/approval/withdraw", data),
  getApprovalHistory: () => api.get("/ecns/approval/history"),
  // Tasks
  getTasks: (id) => api.get(`/ecns/${id}/tasks`),
  createTask: (id, data) => api.post(`/ecns/${id}/tasks`, data),
  getTask: (taskId) => api.get(`/ecn-tasks/${taskId}`),
  updateTaskProgress: (taskId, progress) =>
    api.put(`/ecn-tasks/${taskId}/progress`, null, { params: { progress } }),
  completeTask: (taskId) => api.put(`/ecn-tasks/${taskId}/complete`),
  // Affected materials
  getAffectedMaterials: (id) => api.get(`/ecns/${id}/affected-materials`),
  createAffectedMaterial: (id, data) =>
    api.post(`/ecns/${id}/affected-materials`, data),
  updateAffectedMaterial: (id, materialId, data) =>
    api.put(`/ecns/${id}/affected-materials/${materialId}`, data),
  deleteAffectedMaterial: (id, materialId) =>
    api.delete(`/ecns/${id}/affected-materials/${materialId}`),
  // Affected orders
  getAffectedOrders: (id) => api.get(`/ecns/${id}/affected-orders`),
  createAffectedOrder: (id, data) =>
    api.post(`/ecns/${id}/affected-orders`, data),
  updateAffectedOrder: (id, orderId, data) =>
    api.put(`/ecns/${id}/affected-orders/${orderId}`, data),
  deleteAffectedOrder: (id, orderId) =>
    api.delete(`/ecns/${id}/affected-orders/${orderId}`),
  // Execution
  startExecution: (id, data) =>
    api.put(`/ecns/${id}/start-execution`, data || {}),
  verify: (id, data) => api.put(`/ecns/${id}/verify`, data),
  close: (id, data) => api.put(`/ecns/${id}/close`, data || {}),
  // Cost/material impact tracking
  analyzeCostImpact: (id) => api.post(`/ecns/${id}/cost-impact-analysis`),
  getCostTracking: (id) => api.get(`/ecns/${id}/cost-tracking`),
  getCostRecords: (id, params) =>
    api.get(`/ecns/${id}/cost-records`, { params }),
  createCostRecord: (id, data) =>
    api.post(`/ecns/${id}/cost-records`, { ...data, ecn_id: Number(id) }),
  checkCostAlerts: (id, data) =>
    api.post(`/ecns/${id}/cost-alerts`, { ...data, ecn_id: Number(id) }),
  analyzeMaterialImpact: (id) =>
    api.post(`/ecns/${id}/material-impact-analysis`),
  getExecutionProgress: (id) => api.get(`/ecns/${id}/execution-progress`),
  getStakeholders: (id) => api.get(`/ecns/${id}/stakeholders`),
  notifyStakeholders: (id, data) =>
    api.post(`/ecns/${id}/notify-stakeholders`, data),
  // BOM Analysis
  analyzeBomImpact: (id, params) =>
    api.post(`/ecns/${id}/analyze-bom-impact`, null, { params }),
  getBomImpactSummary: (id) => api.get(`/ecns/${id}/bom-impact-summary`),
  checkObsoleteRisk: (id) => api.post(`/ecns/${id}/check-obsolete-risk`),
  getObsoleteAlerts: (id) => api.get(`/ecns/${id}/obsolete-material-alerts`),
  // Responsibility Allocation
  createResponsibilityAnalysis: (id, data) =>
    api.post(`/ecns/${id}/responsibility-analysis`, data),
  getResponsibilitySummary: (id) =>
    api.get(`/ecns/${id}/responsibility-summary`),
  // RCA Analysis
  updateRcaAnalysis: (id, data) => api.put(`/ecns/${id}/rca-analysis`, data),
  getRcaAnalysis: (id) => api.get(`/ecns/${id}/rca-analysis`),
  // Knowledge Base
  extractSolution: (id, autoExtract = true) =>
    api.post(`/ecns/${id}/extract-solution`, { auto_extract: autoExtract }),
  getSimilarEcns: (id, params) =>
    api.get(`/ecns/${id}/similar-ecns`, { params }),
  recommendSolutions: (id, params) =>
    api.get(`/ecns/${id}/recommend-solutions`, { params }),
  getKnowledge: (id, params) =>
    api.get(`/ecns/${id}/recommend-solutions`, { params: { top_n: 10, ...params } }),
  getIntegrations: () => emptyItemsResponse(),
  createSolutionTemplate: (id, data) =>
    api.post(`/ecns/${id}/create-solution-template`, data),
  applySolutionTemplate: (id, templateId) =>
    api.post(`/ecns/${id}/apply-solution-template`, {
      template_id: templateId,
    }),
  listSolutionTemplates: (params) =>
    api.get("/ecn-solution-templates", { params }),
  getSolutionTemplate: (templateId) =>
    api.get(`/ecn-solution-templates/${templateId}`),
  // ECN Types
  getEcnTypes: (params) => api.get("/ecn-types", { params }),
  getEcnType: (typeId) => api.get(`/ecn-types/${typeId}`),
  createEcnType: (data) => api.post("/ecn-types", data),
  updateEcnType: (typeId, data) => api.put(`/ecn-types/${typeId}`, data),
  deleteEcnType: (typeId) => api.delete(`/ecn-types/${typeId}`),
  // Overdue alerts
  getOverdueAlerts: () => api.get("/ecns/overdue-alerts"),
  batchProcessOverdueAlerts: (alerts) =>
    api.post("/ecns/batch-process-overdue-alerts", alerts),
  // Module integration
  syncToBom: (id) => api.post(`/ecns/${id}/sync-to-bom`),
  syncToProject: (id) => api.post(`/ecns/${id}/sync-to-project`),
  syncToPurchase: (id) => api.post(`/ecns/${id}/sync-to-purchase`),
  // Logs
  getLogs: (id) => api.get(`/ecns/${id}/logs`),
  // Statistics
  getStatistics: (params) => api.get("/ecns/statistics", { params }),
  // Batch operations
  batchSyncToBom: (ecnIds) => api.post("/ecns/batch-sync-to-bom", ecnIds),
  batchSyncToProject: (ecnIds) =>
    api.post("/ecns/batch-sync-to-project", ecnIds),
  batchSyncToPurchase: (ecnIds) =>
    api.post("/ecns/batch-sync-to-purchase", ecnIds),
  batchCreateTasks: (ecnId, tasks) =>
    api.post(`/ecns/${ecnId}/batch-create-tasks`, tasks),
  // Linked impact (cost / schedule / obsolete) + customer visa
  assessLinkedImpact: (id, data) =>
    api.post(`/ecns/${id}/linked-impact/assess`, data || {}),
  getLinkedImpact: (id) => api.get(`/ecns/${id}/linked-impact`),
  exportLinkedImpact: (id) => api.get(`/ecns/${id}/linked-impact/export`),
  syncLinkedImpactMilestones: (id, data) =>
    api.post(`/ecns/${id}/linked-impact/sync-milestones`, data || {}),
  listCustomerVisas: (id) => api.get(`/ecns/${id}/customer-visas`),
  createCustomerVisa: (id, data) =>
    api.post(`/ecns/${id}/customer-visas`, data || {}),
  updateCustomerVisa: (visaId, data) =>
    api.put(`/ecns/customer-visas/${visaId}`, data || {}),
  // F05: 客户追加费用单（VO）
  listVariationOrders: (id) => api.get(`/ecns/${id}/variation-orders`),
  createVariationOrder: (id, data) =>
    api.post(`/ecns/${id}/variation-orders`, data || {}),
  getVariationOrder: (voId) => api.get(`/ecns/variation-orders/${voId}`),
  transitionVariationOrder: (voId, data) =>
    api.post(`/ecns/variation-orders/${voId}/transition`, data || {}),
  listVoAuditLogs: (voId) =>
    api.get(`/ecns/variation-orders/${voId}/audit-logs`),
  // 供应商换图签收
  listSupplierNotices: (id) => api.get(`/ecns/${id}/supplier-notices`),
  listPendingSupplierNotices: (params) =>
    api.get("/ecns/supplier-notices/pending", { params }),
  createSupplierNotice: (id, data) =>
    api.post(`/ecns/${id}/supplier-notices`, data || {}),
  autoGenerateSupplierNotices: (id, params) =>
    api.post(`/ecns/${id}/supplier-notices/auto-generate`, null, { params }),
  sendSupplierNotice: (noticeId, data) =>
    api.post(`/ecns/supplier-notices/${noticeId}/send`, data || {}),
  acknowledgeSupplierNotice: (noticeId, data) =>
    api.post(`/ecns/supplier-notices/${noticeId}/acknowledge`, data || {}),
  // 旧料处置
  listMaterialDispositions: (id) =>
    api.get(`/ecns/${id}/material-dispositions`),
  updateMaterialDisposition: (id, materialId, data) =>
    api.put(`/ecns/${id}/material/${materialId}/disposition`, data || {}),
  // 共性缺陷横展
  markCommonDefect: (id, data) =>
    api.put(`/ecns/${id}/common-defect`, data || {}),
  findExpandCandidates: (id, params) =>
    api.get(`/ecns/${id}/horizontal-expand/candidates`, { params }),
  batchCreateExpandEcns: (id, data) =>
    api.post(`/ecns/${id}/horizontal-expand/batch-create`, data || {}),
  // 落地执行核销
  initExecutionChecklist: (id) =>
    api.post(`/ecns/${id}/execution-checklist/init`),
  getExecutionChecklist: (id) => api.get(`/ecns/${id}/execution-checklist`),
  updateChecklistItem: (itemId, data) =>
    api.put(`/ecns/execution-checklist/${itemId}`, data || {}),
  // 责任复盘看板
  getResponsibilityDashboard: (params) =>
    api.get("/ecns/responsibility-dashboard", { params }),
};
