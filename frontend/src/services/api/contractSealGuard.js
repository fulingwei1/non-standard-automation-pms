import { api } from "./client";

const BASE = "/contract-seal-guard";

export const contractSealGuardApi = {
  workbench: () => api.get(`${BASE}/workbench`),
  check: (data) => api.post(`${BASE}/check`, data),
  listCases: (params) => api.get(`${BASE}/cases`, { params }),
  createCase: (data) => api.post(`${BASE}/cases`, data),
  decideNode: (nodeId, data) => api.post(`${BASE}/nodes/${nodeId}/decide`, data),
  listSeals: (params) => api.get(`${BASE}/seals`, { params }),
  createSeal: (data) => api.post(`${BASE}/seals`, data),
  listApplications: (params) => api.get(`${BASE}/applications`, { params }),
  createApplication: (data) => api.post(`${BASE}/applications`, data),
  approveApplication: (id, data) =>
    api.post(`${BASE}/applications/${id}/approve`, data),
  registerUsage: (id, data) =>
    api.post(`${BASE}/applications/${id}/register`, data),
  sealEvidence: (data) => api.post(`${BASE}/evidence`, data),
  hashVerify: (data) => api.post(`${BASE}/hash-verify`, data),
  auditEvents: (params) => api.get(`${BASE}/audit-events`, { params }),
  auditExportUrl: (caseId) =>
    caseId
      ? `${BASE}/audit-export?case_id=${caseId}`
      : `${BASE}/audit-export`,
};

export default contractSealGuardApi;
