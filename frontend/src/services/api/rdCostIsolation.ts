import { api } from "./client.js";

const BASE = "/rd-cost-isolation";

export type ProjectClassification = "PLATFORM_RD" | "CUSTOMER_CUSTOMIZED";
export type ExpenseNature =
  | "PURE_RD"
  | "CUSTOMER_DELIVERY"
  | "MISMATCH_TO_PROD"
  | "MISMATCH_TO_RD";

export interface ComplianceDashboard {
  intercept_count: number;
  intercept_amount: number;
  timesheet_hit_count: number;
  timesheet_scanned_count: number;
  timesheet_hit_rate: number;
  timesheet_cleaned_count: number;
  expense_pending_count: number;
  expense_reclass_amount: number;
  rd_expense_before: number;
  rd_expense_after: number;
  rd_expense_rate_delta_pct: number;
  customized_project_count: number;
  platform_rd_project_count: number;
  pending_spinoff_count: number;
}

export const rdCostIsolationApi = {
  getDashboard: () => api.get(`${BASE}/dashboard`),
  listClassifications: (params?: { keyword?: string; page?: number }) =>
    api.get(`${BASE}/classifications`, { params }),
  createClassification: (data: Record<string, unknown>) =>
    api.post(`${BASE}/classifications`, data),
  listBoundaryRules: () => api.get(`${BASE}/boundary-rules`),
  createBoundaryRule: (data: Record<string, unknown>) =>
    api.post(`${BASE}/boundary-rules`, data),
  checkIntercept: (data: Record<string, unknown>) =>
    api.post(`${BASE}/intercept/check`, data),
  listInterceptLogs: () => api.get(`${BASE}/intercept/logs`),
  listKeywordRules: () => api.get(`${BASE}/keyword-rules`),
  scanTimesheets: (items: Record<string, unknown>[]) =>
    api.post(`${BASE}/timesheets/scan`, { items }),
  cleanTimesheets: (data: {
    check_ids: number[];
    action: "EXCLUDE" | "RECLASSIFY";
    target_reclass?: string;
  }) => api.post(`${BASE}/timesheets/clean`, data),
  listTimesheetChecks: (status?: string) =>
    api.get(`${BASE}/timesheets/checks`, { params: status ? { status } : {} }),
  createExpenseReclass: (data: Record<string, unknown>) =>
    api.post(`${BASE}/expense-reclass`, data),
  processExpenseReclass: (
    id: number,
    data: { action: "RECLASSIFY" | "DISMISS"; notes?: string }
  ) => api.post(`${BASE}/expense-reclass/${id}/process`, data),
  listExpenseReclass: (status?: string) =>
    api.get(`${BASE}/expense-reclass`, { params: status ? { status } : {} }),
  listSpinoffs: () => api.get(`${BASE}/spinoff-approvals`),
  createSpinoff: (data: Record<string, unknown>) =>
    api.post(`${BASE}/spinoff-approvals`, data),
  approveSpinoff: (id: number, finance_review_notes: string) =>
    api.post(`${BASE}/spinoff-approvals/${id}/approve`, { finance_review_notes }),
  exportJson: () => api.get(`${BASE}/export/json`),
  exportCsv: () =>
    api.get(`${BASE}/export/csv`, { responseType: "blob" as const }),
};

export default rdCostIsolationApi;
