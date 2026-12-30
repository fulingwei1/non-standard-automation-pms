import { api } from "./client.js";

const prefix = "/resources/capacity-load";

export const capacityLoadApi = {
  getDisciplines: () => api.get(`${prefix}/meta/disciplines`),
  getHeatmap: (params) => api.get(`${prefix}/heatmap`, { params }),
  upsertProfile: (body) => api.post(`${prefix}/discipline-profiles`, body),
  upsertAvailability: (body) => api.post(`${prefix}/availability`, body),
  upsertAllocation: (body) => api.post(`${prefix}/allocations`, body),
  detectConflicts: (params) => api.post(`${prefix}/conflicts/detect`, null, { params }),
  listConflicts: (params) => api.get(`${prefix}/conflicts`, { params }),
  runWhatIf: (body) => api.post(`${prefix}/what-if`, body),
  createStaffing: (body) => api.post(`${prefix}/staffing-requests`, body),
  listStaffing: (params) => api.get(`${prefix}/staffing-requests`, { params }),
  approveStaffing: (id, body) =>
    api.post(`${prefix}/staffing-requests/${id}/approve`, body),
};
