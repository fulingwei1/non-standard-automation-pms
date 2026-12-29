/**
 * 三大角色工作台聚合 API
 */
import api from "./client.js";

const PREFIX = "/role-workbench";

export const roleWorkbenchApi = {
  listPmProjects: (params = {}) =>
    api.get(`${PREFIX}/pm/projects`, { params }),

  getPmSummary: (projectId, params = {}) =>
    api.get(`${PREFIX}/pm/projects/${projectId}/summary`, { params }),

  getEngineerInbox: (params = {}) =>
    api.get(`${PREFIX}/engineer/inbox`, { params }),

  copyYesterdayTimesheet: () =>
    api.post(`${PREFIX}/engineer/timesheet/copy-yesterday`),

  reportHoursFromTask: (data) =>
    api.post(`${PREFIX}/engineer/timesheet/from-task`, data),

  getExecutiveOverview: (params = {}) =>
    api.get(`${PREFIX}/executive/overview`, { params }),
};

export default roleWorkbenchApi;
