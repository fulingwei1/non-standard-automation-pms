import { api } from "./client.js";

const BASE = "/finance/ai-evidence";

export const aiEvidenceApi = {
  getDashboard: () => api.get(`${BASE}/dashboard`),

  listDocuments: (params = {}) =>
    api.get(`${BASE}/documents`, { params }),

  getDocument: (id) => api.get(`${BASE}/documents/${id}`),

  upload: (file, docType) => {
    const form = new FormData();
    form.append("file", file);
    if (docType) form.append("doc_type", docType);
    return api.post(`${BASE}/documents/upload`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },

  uploadBatch: (files, docType) => {
    const form = new FormData();
    for (const f of files) form.append("files", f);
    if (docType) form.append("doc_type", docType);
    return api.post(`${BASE}/documents/upload-batch`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },

  extractText: (payload) =>
    api.post(`${BASE}/documents/extract-text`, payload),

  reExtract: (id, docType) =>
    api.post(`${BASE}/documents/${id}/re-extract`, null, {
      params: docType ? { doc_type: docType } : undefined,
    }),

  reviewFields: (id, body) =>
    api.patch(`${BASE}/documents/${id}/fields`, body),

  listCandidates: (id) =>
    api.get(`${BASE}/documents/${id}/candidates`),

  confirmLink: (id, body) =>
    api.post(`${BASE}/documents/${id}/links/confirm`, body),

  manualLink: (id, body) =>
    api.post(`${BASE}/documents/${id}/links/manual`, body),

  unlink: (id, linkId) =>
    api.delete(`${BASE}/documents/${id}/links/${linkId}`),

  listAuditLogs: (id) =>
    api.get(`${BASE}/documents/${id}/audit-logs`),

  fileUrl: (id) => `${BASE}/documents/${id}/file`,
};
