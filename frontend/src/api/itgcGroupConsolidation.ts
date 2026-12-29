/**
 * ITGC + Group Consolidation API client (ZG-047/089/099~113/130~137)
 */
import { api } from "../services/api/client";

const prefix = "/itgc-group-consolidation";

export type Paginated<T> = {
  items: T[];
  total: number;
  page?: number;
  page_size?: number;
};

export const itgcGroupConsolidationApi = {
  listChanges: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/changes`, { params }),
  createChange: (body: Record<string, unknown>) =>
    api.post(`${prefix}/changes`, body),
  deployChange: (id: number, body: Record<string, unknown>) =>
    api.post(`${prefix}/changes/${id}/deploy`, body),

  listBackupDrills: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/backup-drills`, { params }),
  createBackupDrill: (body: Record<string, unknown>) =>
    api.post(`${prefix}/backup-drills`, body),
  recordBackupDrill: (id: number, params: Record<string, unknown>) =>
    api.post(`${prefix}/backup-drills/${id}/record`, null, { params }),

  listPrivilegedOps: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/privileged-ops`, { params }),
  createPrivilegedOp: (body: Record<string, unknown>) =>
    api.post(`${prefix}/privileged-ops`, body),
  approvePrivilegedOp: (id: number, body: Record<string, unknown>) =>
    api.post(`${prefix}/privileged-ops/${id}/approve`, body),
  executePrivilegedOp: (id: number, afterSnapshot: string) =>
    api.post(`${prefix}/privileged-ops/${id}/execute`, null, {
      params: { after_snapshot: afterSnapshot },
    }),
  reviewPrivilegedOp: (id: number, body: Record<string, unknown>) =>
    api.post(`${prefix}/privileged-ops/${id}/review`, body),

  listControls: (period: string) =>
    api.get(`${prefix}/controls`, { params: { period } }),
  upsertControl: (body: Record<string, unknown>) =>
    api.put(`${prefix}/controls`, body),

  listInventoryRecons: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/inventory-recons`, { params }),
  createInventoryRecon: (body: Record<string, unknown>) =>
    api.post(`${prefix}/inventory-recons`, body),

  listFxBankRecons: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/fx-bank-recons`, { params }),
  createFxBankRecon: (body: Record<string, unknown>) =>
    api.post(`${prefix}/fx-bank-recons`, body),

  listEliminations: (params?: Record<string, unknown>) =>
    api.get(`${prefix}/eliminations`, { params }),
  createElimination: (body: Record<string, unknown>) =>
    api.post(`${prefix}/eliminations`, body),
  postElimination: (id: number) => api.post(`${prefix}/eliminations/${id}/post`),
  lockElimination: (id: number) => api.post(`${prefix}/eliminations/${id}/lock`),

  getChecklist: (period: string) => api.get(`${prefix}/checklists/${period}`),
  signChecklist: (id: number, body: Record<string, unknown>) =>
    api.post(`${prefix}/checklists/${id}/sign`, body),

  exportJson: (period: string) =>
    api.get(`${prefix}/export/${period}`, { params: { format: "json" } }),
  exportCsv: (period: string) =>
    api.get(`${prefix}/export/${period}`, {
      params: { format: "csv" },
      responseType: "blob",
    }),
};
