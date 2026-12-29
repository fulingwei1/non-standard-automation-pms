/**
 * Acceptance compliance API — anti-backdating evidence & conditional retention.
 */
import { api } from "../services/api/client.js";

const PREFIX = "/acceptance-compliance";

const unwrap = <T>(response: { data?: { data?: T } | T }): T => {
  const body = response?.data as { data?: T } | T | undefined;
  if (body && typeof body === "object" && "data" in body && body.data !== undefined) {
    return body.data as T;
  }
  return body as T;
};

export type Evidence = {
  id: number;
  tenant_id: number;
  acceptance_order_id: number;
  project_id?: number | null;
  order_no?: string | null;
  shipped_at?: string | null;
  logistics_signed_at?: string | null;
  sat_completed_at?: string | null;
  customer_accepted_at?: string | null;
  uploaded_at: string;
  document_sha256?: string | null;
  original_filename?: string | null;
  file_size_bytes?: number | null;
  risk_flag?: string | null;
  cutoff_delay_days?: number | null;
  finance_review_note?: string | null;
  timeline_valid: boolean;
};

export type ConditionalItem = {
  id: number;
  release_id: number;
  title: string;
  description?: string | null;
  owner_name?: string | null;
  due_date?: string | null;
  is_blocking: boolean;
  status: string;
  customer_confirm_sha256?: string | null;
};

export type ConditionalRelease = {
  id: number;
  acceptance_order_id: number;
  acceptance_mode: string;
  withheld_amount: number | string;
  withheld_ratio?: number | string | null;
  planned_release_date?: string | null;
  release_status: string;
  unlock_note?: string | null;
  unlocked_at?: string | null;
  open_blocking_count: number;
  items: ConditionalItem[];
};

export type DashboardSummary = {
  evidence_total: number;
  cutoff_risk_count: number;
  timeline_invalid_count: number;
  conditional_total: number;
  withheld_count: number;
  ready_for_release_count: number;
  released_count: number;
  open_blocking_items: number;
};

export type AuditLog = {
  id: number;
  event_type: string;
  severity: string;
  message: string;
  acceptance_order_id?: number | null;
  release_id?: number | null;
  created_at?: string | null;
};

export type Paginated<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
};

export const acceptanceComplianceApi = {
  getDashboard: async (): Promise<DashboardSummary> => {
    const res = await api.get(`${PREFIX}/dashboard`);
    return unwrap(res);
  },

  listEvidences: async (params: Record<string, unknown> = {}): Promise<Paginated<Evidence>> => {
    const res = await api.get(`${PREFIX}/evidences`, { params });
    return unwrap(res);
  },

  createEvidence: async (body: Record<string, unknown>): Promise<Evidence> => {
    const res = await api.post(`${PREFIX}/evidences`, body);
    return unwrap(res);
  },

  uploadEvidence: async (form: FormData): Promise<Evidence> => {
    const res = await api.post(`${PREFIX}/evidences/upload`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return unwrap(res);
  },

  verifyEvidence: async (
    evidenceId: number,
    payload?: { expected_sha256?: string },
  ) => {
    const res = await api.post(`${PREFIX}/evidences/${evidenceId}/verify`, payload || {});
    return unwrap(res) as {
      evidence_id: number;
      matched: boolean;
      stored_sha256?: string;
      computed_sha256?: string;
      message: string;
    };
  },

  listReleases: async (
    params: Record<string, unknown> = {},
  ): Promise<Paginated<ConditionalRelease>> => {
    const res = await api.get(`${PREFIX}/conditional-releases`, { params });
    return unwrap(res);
  },

  createRelease: async (body: Record<string, unknown>): Promise<ConditionalRelease> => {
    const res = await api.post(`${PREFIX}/conditional-releases`, body);
    return unwrap(res);
  },

  updateReleaseStatus: async (
    releaseId: number,
    body: { release_status: string; unlock_note?: string },
  ): Promise<ConditionalRelease> => {
    const res = await api.patch(`${PREFIX}/conditional-releases/${releaseId}/status`, body);
    return unwrap(res);
  },

  updateItem: async (
    itemId: number,
    body: Record<string, unknown>,
  ): Promise<ConditionalItem> => {
    const res = await api.patch(`${PREFIX}/conditional-items/${itemId}`, body);
    return unwrap(res);
  },

  listAuditLogs: async (
    params: Record<string, unknown> = {},
  ): Promise<Paginated<AuditLog>> => {
    const res = await api.get(`${PREFIX}/audit-logs`, { params });
    return unwrap(res);
  },

  exportCutoff: async (format: "json" | "csv" = "json"): Promise<Blob> => {
    const res = await api.get(`${PREFIX}/export/cutoff`, {
      params: { format },
      responseType: "blob",
    });
    return res.data as Blob;
  },
};

export default acceptanceComplianceApi;
