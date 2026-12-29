import { api } from "./client.js";

const pickFirstDefined = (...values) => values.find((value) => value !== undefined && value !== null && value !== "");

// ============ 生产异常兼容层 ============
const PRODUCTION_EXCEPTION_STATUS_MAP = {
  REPORTED: "OPEN",
  IN_PROGRESS: "IN_PROGRESS",
  RESOLVED: "RESOLVED",
  CLOSED: "CLOSED",
};

const unwrapProductionResponse = (response) => response?.data?.data ?? response?.data ?? response;

const withUnwrappedData = (request) =>
  request.then((response) => ({
    ...response,
    data: unwrapProductionResponse(response),
  }));

const toIntegerOrNull = (value) => {
  if (value === undefined || value === null || value === "") {
    return null;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

const buildAssignPayload = (data = {}) => {
  const workerId = toIntegerOrNull(
    pickFirstDefined(data.worker_id, data.assigned_to, data.assigned_worker_id, data.workerId, data.assignedTo),
  );
  const workstationId = toIntegerOrNull(
    pickFirstDefined(data.workstation_id, data.workstationId),
  );

  return {
    ...(workerId !== null ? { worker_id: workerId, assigned_to: workerId } : {}),
    ...(workstationId !== null ? { workstation_id: workstationId } : {}),
    ...(data.remark ? { remark: data.remark } : {}),
  };
};

const buildReportPayload = (data = {}) => {
  const workerId = toIntegerOrNull(
    pickFirstDefined(data.worker_id, data.assigned_to, data.assigned_worker_id, data.workerId, data.assignedTo, 0),
  );

  return {
    ...data,
    worker_id: workerId ?? 0,
  };
};

export const shortageApi = {
  // 缺料上报 - /shortage/handling/reports
  reports: {
    list: (params) => api.get("/shortage/handling/reports", { params }),
    get: (id) => api.get(`/shortage/handling/reports/${id}`),
    create: (data) => api.post("/shortage/handling/reports", data),
    confirm: (id) => api.put(`/shortage/handling/reports/${id}/confirm`),
    handle: (id, data) => api.put(`/shortage/handling/reports/${id}/handle`, data),
    resolve: (id) => api.put(`/shortage/handling/reports/${id}/resolve`),
    reject: (id, reason) => api.put(`/shortage/handling/reports/${id}/reject`, { reason }),
  },
  // 到货跟踪 - /shortage/handling/arrivals
  arrivals: {
    list: (params) => api.get("/shortage/handling/arrivals", { params }),
    get: (id) => api.get(`/shortage/handling/arrivals/${id}`),
    create: (data) => api.post("/shortage/handling/arrivals", data),
    updateStatus: (id, status) =>
      api.put(`/shortage/handling/arrivals/${id}/status`, { status }),
    createFollowUp: (id, data) =>
      api.post(`/shortage/handling/arrivals/${id}/follow-up`, data),
    getFollowUps: (id, params) =>
      api.get(`/shortage/handling/arrivals/${id}/follow-ups`, { params }),
    receive: (id, receivedQty) =>
      api.post(`/shortage/handling/arrivals/${id}/receive`, {
        received_qty: receivedQty,
      }),
    getDelayed: (params) => api.get("/shortage/handling/arrivals/delayed", { params }),
  },
  // 物料替代 - /shortage/handling/substitutions
  substitutions: {
    list: (params) => api.get("/shortage/handling/substitutions", { params }),
    get: (id) => api.get(`/shortage/handling/substitutions/${id}`),
    create: (data) => api.post("/shortage/handling/substitutions", data),
    techApprove: (id, approved, note) =>
      api.put(`/shortage/handling/substitutions/${id}/tech-approve`, {
        approved,
        approval_note: note,
      }),
    prodApprove: (id, approved, note) =>
      api.put(`/shortage/handling/substitutions/${id}/prod-approve`, {
        approved,
        approval_note: note,
      }),
    execute: (id, note) =>
      api.put(`/shortage/handling/substitutions/${id}/execute`, {
        execution_note: note,
      }),
  },
  // 物料调拨 - /shortage/handling/transfers
  transfers: {
    list: (params) => api.get("/shortage/handling/transfers", { params }),
    get: (id) => api.get(`/shortage/handling/transfers/${id}`),
    create: (data) => api.post("/shortage/handling/transfers", data),
    approve: (id, approved, note) =>
      api.put(`/shortage/handling/transfers/${id}/approve`, {
        approved,
        approval_note: note,
      }),
    execute: (id, actualQty, note) =>
      api.put(`/shortage/handling/transfers/${id}/execute`, {
        actual_qty: actualQty,
        execution_note: note,
      }),
  },
  // 统计分析 - /shortage/analytics/...
  statistics: {
    dashboard: (params) => api.get("/shortage/analytics/dashboard", { params }),
    overview: (params) => api.get("/shortage/analytics/overview", { params }),
    causeAnalysis: (params) =>
      api.get("/shortage/analytics/cause-analysis", { params }),
    kitRate: (params) =>
      api.get("/shortage/analytics/kit-rate", { params }),
    supplierDelivery: (params) =>
      api.get("/shortage/analytics/supplier-delivery", { params }),
    dailyReport: (date) =>
      api.get("/shortage/analytics/daily-report", { params: { report_date: date } }),
    latestDailyReport: () => api.get("/shortage/analytics/daily-report/latest"),
    dailyReportByDate: (date) =>
      api.get("/shortage/analytics/daily-report/by-date", {
        params: { report_date: date },
      }),
    trends: (params) =>
      api.get("/shortage/analytics/trends", { params }),
  },
};

export const productionApi = {
  dashboard: () => api.get("/production/dashboard"),
  dailyReports: {
    daily: (params) => api.get("/production-daily-reports", { params }),
    latestDaily: () => api.get("/production-daily-reports/latest"),
  },
  workshops: {
    list: (params) => api.get("/production/workshops", { params }),
    get: (id) => api.get(`/production/workshops/${id}`),
    create: (data) => api.post("/production/workshops", data),
    update: (id, data) => api.put(`/production/workshops/${id}`, data),
    getWorkstations: (id) =>
      api.get(`/production/workshops/${id}/workstations`),
    addWorkstation: (id, data) =>
      api.post(`/production/workshops/${id}/workstations`, data),
  },
  workstations: {
    list: (workshopId) =>
      api.get(`/production/workshops/${workshopId}/workstations`),
    getStatus: (id) => api.get(`/production/workstations/${id}/status`),
  },
  productionPlans: {
    list: (params) => api.get("/production/production-plans", { params }),
    get: (id) => api.get(`/production/production-plans/${id}`),
    create: (data) => api.post("/production/production-plans", data),
    update: (id, data) => api.put(`/production/production-plans/${id}`, data),
    submit: (id) => api.put(`/production/production-plans/${id}/submit`),
    approve: (id, params = {}) =>
      api.put(`/production/production-plans/${id}/approve`, null, {
        params: { approved: true, ...params },
      }),
    publish: (id) => api.put(`/production/production-plans/${id}/publish`),
  },
  workOrders: {
    list: (params) => api.get("/production/work-orders", { params }),
    get: (id) => api.get(`/production/work-orders/${id}`),
    create: (data) => api.post("/production/work-orders", data),
    update: (id, data) => api.put(`/production/work-orders/${id}`, data),
    assign: (id, data) =>
      api.put(`/production/work-orders/${id}/assign`, buildAssignPayload(data)),
    start: (id) => api.put(`/production/work-orders/${id}/start`),
    pause: (id) => api.put(`/production/work-orders/${id}/pause`),
    resume: (id) => api.put(`/production/work-orders/${id}/resume`),
    complete: (id, data) => api.put(`/production/work-orders/${id}/complete`, data),
    getProgress: (id) => api.get(`/production/work-orders/${id}/progress`),
    getReports: (id) =>
      api.get("/production/work-reports", {
        params: { work_order_id: id, page_size: 1000 },
      }),
  },
  workers: {
    list: (params) => api.get("/production/workers", { params }),
    get: (id) => api.get(`/production/workers/${id}`),
    create: (data) => api.post("/production/workers", data),
    update: (id, data) => api.put(`/production/workers/${id}`, data),
  },
  workReports: {
    list: (params) => api.get("/production/work-reports", { params }),
    get: (id) => api.get(`/production/work-reports/${id}`),
    create: (data) => api.post("/production/work-reports", data),
    start: (data) => api.post("/production/work-reports/start", buildReportPayload(data)),
    progress: (data) => api.post("/production/work-reports/progress", buildReportPayload(data)),
    complete: (data) => api.post("/production/work-reports/complete", buildReportPayload(data)),
    approve: (id, params = {}) =>
      api.put(`/production/work-reports/${id}/approve`, null, {
        params: { approved: true, ...params },
      }),
    my: (params) => api.get("/production/work-reports/my", { params }),
  },
  materialRequisitions: {
    list: (params) => api.get("/production/material-requisitions", { params }),
    get: (id) => api.get(`/production/material-requisitions/${id}`),
    create: (data) => api.post("/production/material-requisitions", data),
    approve: (id, data) =>
      api.put(`/production/material-requisitions/${id}/approve`, data),
    issue: (id, data) => api.put(`/production/material-requisitions/${id}/issue`, data),
  },
  exceptions: {
    list: (params) => api.get("/production/exceptions", { params }),
    get: (id) => api.get(`/production/exceptions/${id}`),
    create: (data) => api.post("/production/exceptions", data),
    handle: (id, data) => api.put(`/production/exceptions/${id}/handle`, data),
    close: (id) => api.put(`/production/exceptions/${id}/close`),
  },
  taskBoard: (workshopId) => api.get(`/production/workshops/${workshopId}/task-board`),
  reports: {
    workerPerformance: (params) =>
      api.get("/production/reports/worker-performance", { params }),
    workerRanking: (params) =>
      api.get("/production/reports/worker-ranking", { params }),
  },
  capacity: {
    oee: (params) => api.get("/production/capacity/oee", { params }),
    bottlenecks: (params) => api.get("/production/capacity/bottlenecks", { params }),
    trend: (params) => api.get("/production/capacity/trend", { params }),
    forecast: (params) => api.get("/production/capacity/forecast", { params }),
  },
};

export const materialApi = {
  list: (params) => api.get("/materials/", { params }),
  get: (id) => api.get(`/materials/${id}`),
  create: (data) => api.post("/materials/", data),
  update: (id, data) => api.put(`/materials/${id}`, data),
  search: (params) => api.get("/materials/search", { params }),
  warehouse: {
    statistics: () => api.get("/materials/warehouse/statistics"),
  },
  categories: {
    list: (params) => api.get("/materials/categories/", { params }),
  },
};

export const materialDemandApi = {
  list: (params) => api.get("/material-demands/", { params }),
  getVsStock: (materialId, params) =>
    api.get(`/material-demands/vs-stock`, {
      params: { material_id: materialId, ...params },
    }),
  getSchedule: (params) => api.get("/material-demands/schedule", { params }),
  generatePR: (params) =>
    api.post("/material-demands/generate-pr", null, { params }),
};

export const shortageAlertApi = {
  // 缺料预警检测 - /shortage/detection/alerts
  list: (params) => api.get("/shortage/detection/alerts", { params }),
  getSummary: () => api.get("/shortage/detection/alerts/summary"),
  get: (id) => api.get(`/shortage/detection/alerts/${id}`),
  acknowledge: (id) => api.put(`/shortage/detection/alerts/${id}/acknowledge`),
  update: (id, data) => api.patch(`/shortage/detection/alerts/${id}`, data),
  resolve: (id, data) => api.post(`/shortage/detection/alerts/${id}/resolve`, data),
  getFollowUps: (id) => api.get(`/shortage/detection/alerts/${id}/follow-ups`),
  addFollowUp: (id, data) => api.post(`/shortage/detection/alerts/${id}/follow-ups`, data),
  // 库存预警监控
  inventoryWarnings: (params) => api.get("/shortage/detection/inventory-warnings", { params }),
  checkInventory: (data) => api.post("/shortage/detection/inventory-warnings/check", data),
};

export const bomApi = {
  getByMachine: (machineId) =>
    api.get(`/bom/machines/${machineId}/`).then((res) => {
      // Get the latest BOM from the list
      const bomList = res.data || res || [];
      if (bomList.length > 0) {
        // Find the latest BOM (is_latest = true or most recent)
        const latestBom = bomList.find((bom) => bom.is_latest) || bomList[0];
        return { data: latestBom };
      }
      return { data: null };
    }),
  list: (params) => api.get("/bom/", { params }),
  get: (id) => api.get(`/bom/${id}`),
  create: (machineId, data) => api.post(`/bom/machines/${machineId}/`, data),
  update: (id, data) => api.put(`/bom/${id}`, data),
  // BOM Items
  getItems: (bomId) => api.get(`/bom/${bomId}/items`),
  addItem: (bomId, data) => api.post(`/bom/${bomId}/items`, data),
  updateItem: (itemId, data) => api.put(`/bom/items/${itemId}`, data),
  deleteItem: (itemId) => api.delete(`/bom/items/${itemId}`),
  // BOM Versions
  getVersions: (bomId) => api.get(`/bom/${bomId}/versions`),
  compareVersions: (bomId, version1Id, version2Id) =>
    api.get(`/bom/${bomId}/versions/compare`, {
      params: { version1_id: version1Id, version2_id: version2Id },
    }),
  // BOM Operations
  release: (bomId, changeNote) =>
    api.post(`/bom/${bomId}/release`, null, {
      params: { change_note: changeNote },
    }),
  // BOM Import/Export
  import: (bomId, file) => {
    const formData = new FormData();
    formData.append("file", file);
    return api.post(`/bom/${bomId}/import`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  export: (bomId) => api.get(`/bom/${bomId}/export`, { responseType: "blob" }),
  // Generate Purchase Requirements
  generatePR: (bomId, params) =>
    api.post(`/bom/${bomId}/generate-pr`, null, { params }),
  // F06: BOM 换版影响在途采购清单
  getPurchaseImpacts: (bomId, params) =>
    api.get(`/bom/${bomId}/purchase-impacts`, { params }),
};

export const kitCheckApi = {
  // 2026-07-03 去重：原 /kit-checks CRUD 方法后端从不存在（断链），已移除；
  // 齐套检查真实接口为 /kit-check/work-orders*（真DB实现，演示compat已下线）
  workOrders: {
    list: (params) => api.get("/kit-check/work-orders", { params }),
    get: (id) => api.get(`/kit-check/work-orders/${id}`),
    check: (id) => api.post(`/kit-check/work-orders/${id}/check`),
    confirm: (id, data) => api.post(`/kit-check/work-orders/${id}/confirm`, data),
  },
};

export const assemblyKitApi = {
  // 2026-07-03 去重：原 listKits(/assembly/projects/readiness)、analyzeKit(/assembly/analysis)
  // 指向从不存在的路径（断链）已移除；齐套分析真实路径为 /assembly-kit/analysis*
  // 基于时间的齐套率预警
  getTimeBasedKitRate: (projectId, params) => api.get(`/kit-rate/project/${projectId}/time-based-kit-rate`, { params }),
  // 看板数据
  dashboard: (params) =>
    withUnwrappedData(api.get("/assembly-kit/dashboard", { params })),

  // 装配阶段
  getStages: (params) =>
    withUnwrappedData(api.get("/assembly-kit/stages", { params })),
  updateStage: (stageCode, data) =>
    api.put(`/assembly-kit/stages/${stageCode}`, data),

  // 物料分类映射
  getCategoryMappings: (params) =>
    withUnwrappedData(
      api.get("/assembly-kit/material-mapping/category-mappings", { params }),
    ),
  createCategoryMapping: (data) =>
    api.post("/assembly-kit/material-mapping/category-mappings", data),
  updateCategoryMapping: (id, data) =>
    api.put(`/assembly-kit/material-mapping/category-mappings/${id}`, data),
  deleteCategoryMapping: (id) =>
    api.delete(`/assembly-kit/material-mapping/category-mappings/${id}`),

  // BOM装配属性
  getBomAssemblyAttrs: (bomId, params) =>
    withUnwrappedData(
      api.get(`/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs`, {
        params,
      }),
    ),
  batchSetAssemblyAttrs: (bomId, data) =>
    api.post(`/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs/batch`, data),
  updateAssemblyAttr: (attrId, data) =>
    api.put(`/assembly-kit/bom-attributes/bom/assembly-attrs/${attrId}`, data),
  autoAssignAttrs: (bomId, data) =>
    api.post(`/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs/auto`, data),
  applyTemplate: (bomId, data) =>
    api.post(`/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs/template`, data),

  // 齐套分析
  executeAnalysis: (data) =>
    withUnwrappedData(api.post("/assembly-kit/analysis", data)),
  getAnalysisDetail: (readinessId) =>
    withUnwrappedData(api.get(`/assembly-kit/analysis/${readinessId}`)),
  getProjectReadiness: (projectId, params) =>
    withUnwrappedData(
      api.get(`/assembly-kit/projects/${projectId}/assembly-readiness`, {
        params,
      }),
    ),

  // 智能推荐
  getRecommendations: (bomId) =>
    withUnwrappedData(
      api.get(
        `/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs/recommendations`,
      ),
    ),
  smartRecommend: (bomId, data) =>
    withUnwrappedData(
      api.post(
        `/assembly-kit/bom-attributes/bom/${bomId}/assembly-attrs/smart-recommend`,
        data,
      ),
    ),

  // 排产建议
  generateSuggestions: (params) =>
    api.post("/assembly-kit/scheduling/suggestions/generate", null, { params }),

  // 优化建议
  getOptimizationSuggestions: (readinessId) =>
    api.get(`/assembly-kit/analysis/${readinessId}/optimize`),

  // 缺料预警
  getShortageAlerts: (params) =>
    withUnwrappedData(api.get("/assembly-kit/shortage-alerts", { params })),

  // 预警规则
  getAlertRules: (params) => api.get("/assembly-kit/alert-rules", { params }),
  createAlertRule: (data) => api.post("/assembly-kit/alert-rules", data),
  updateAlertRule: (id, data) => api.put(`/assembly-kit/alert-rules/${id}`, data),

  // 排产建议
  getSuggestions: (params) =>
    api.get("/assembly-kit/scheduling/suggestions", { params }),
  acceptSuggestion: (id, data) =>
    api.post(`/assembly-kit/scheduling/suggestions/${id}/accept`, data),
  rejectSuggestion: (id, data) =>
    api.post(`/assembly-kit/scheduling/suggestions/${id}/reject`, data),

  // 装配模板
  getTemplates: (params) =>
    withUnwrappedData(api.get("/assembly-kit/templates", { params })),
  createTemplate: (data) => api.post("/assembly-kit/templates", data),
  updateTemplate: (id, data) =>
    api.put(`/assembly-kit/templates/${id}`, data),
  deleteTemplate: (id) => api.delete(`/assembly-kit/templates/${id}`),
};
