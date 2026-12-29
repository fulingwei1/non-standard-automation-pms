import { api } from "./client.js";

export const supplierOnboardingApi = {
  listApplications: (params = {}) =>
    api.get("/supplier-onboarding/applications", { params }),
  getApplication: (id) => api.get(`/supplier-onboarding/applications/${id}`),
  createApplication: (data) =>
    api.post("/supplier-onboarding/applications", data),
  submitApplication: (id) =>
    api.post(`/supplier-onboarding/applications/${id}/submit`),
  upsertQualification: (id, data) =>
    api.post(`/supplier-onboarding/applications/${id}/qualifications`, data),
  listSampleReviews: (params = {}) =>
    api.get("/supplier-onboarding/sample-reviews", { params }),
  createSampleReview: (data) =>
    api.post("/supplier-onboarding/sample-reviews", data),
  recordOpinion: (reviewId, data) =>
    api.post(`/supplier-onboarding/sample-reviews/${reviewId}/opinions`, data),
  listAvl: (params = {}) => api.get("/supplier-onboarding/avl", { params }),
  approveAvl: (data) => api.post("/supplier-onboarding/avl/approve", data),
  updateAvlStatus: (id, data) =>
    api.put(`/supplier-onboarding/avl/${id}/status`, data),
  checkPoGuard: (vendorId) =>
    api.post("/supplier-onboarding/po-guard/check", { vendor_id: vendorId }),
};
