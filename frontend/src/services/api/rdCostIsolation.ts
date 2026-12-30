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

export interface AttendanceVerificationSummary {
  total_count: number;
  checked_count: number;
  pass_count: number;
  pass_rate: number | null;
  anomaly_count: number;
  pending_count: number;
  approved_exception_count: number;
  coverage_rate: number | null;
}

export interface AttendanceMonthlyKpi extends AttendanceVerificationSummary {
  year: number;
  month: number;
  pending_exception_count: number;
  exception_approval_rate: number;
}

export interface AttendanceConsistencyRow {
  user_id: number;
  employee_name?: string | null;
  department_id?: number | null;
  department_source: "ATTENDANCE" | "TIMESHEET" | "UNRESOLVED";
  attendance_date: string;
  attendance_status?: string | null;
  attendance_hours: number | null;
  rd_hours: number;
  diff_hours: number | null;
  verification_status: "PASS" | "ANOMALY" | "PENDING" | "APPROVED_EXCEPTION" | "NOT_APPLICABLE";
  verification_note?: string | null;
  anomaly_reasons: string[];
  has_approved_exception: boolean;
}

export interface AttendanceConsistencyReport extends AttendanceVerificationSummary {
  year: number;
  month: number;
  attendance_hours_total: number | null;
  attendance_hours_total_is_partial: boolean;
  rd_hours_total: number;
  diff_hours_total: number | null;
  exception_count: number;
  exception_approval_rate: number;
  rows: AttendanceConsistencyRow[];
}

export interface AttendanceException {
  id: number;
  user_id: number;
  attendance_date: string;
  reason: string;
  status: string;
  exception_type: string;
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
  importAttendance: (data: { items: Record<string, unknown>[]; source?: string }) =>
    api.post(`${BASE}/attendance/import`, data),
  importAttendanceCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post(`${BASE}/attendance/import-csv`, form);
  },
  listAttendance: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/attendance`, { params }),
  crossCheckAttendance: (data: Record<string, unknown>) =>
    api.post(`${BASE}/attendance/cross-check`, data),
  createAttendanceException: (data: Record<string, unknown>) =>
    api.post(`${BASE}/attendance/exceptions`, data),
  listAttendanceExceptions: (status?: string) =>
    api.get(`${BASE}/attendance/exceptions`, {
      params: status ? { status } : {},
    }),
  approveAttendanceException: (id: number, approval_notes?: string) =>
    api.post(`${BASE}/attendance/exceptions/${id}/approve`, { approval_notes }),
  rejectAttendanceException: (id: number, approval_notes?: string) =>
    api.post(`${BASE}/attendance/exceptions/${id}/reject`, { approval_notes }),
  getAttendanceConsistencyReport: (year: number, month: number) =>
    api.get(`${BASE}/attendance/consistency-report`, { params: { year, month } }),
  exportAttendanceConsistencyCsv: (year: number, month: number) =>
    api.get(`${BASE}/attendance/consistency-report/export`, {
      params: { year, month },
      responseType: "blob" as const,
    }),
  getAttendanceMonthlyKpi: (year: number, month: number) =>
    api.get(`${BASE}/attendance/monthly-kpi`, { params: { year, month } }),
};

export default rdCostIsolationApi;
