import { api } from "./client.js";

/**
 * 相似历史项目对标与报价校准 API
 */
export const quoteCalibrationApi = {
  searchSimilarProjects: (payload) =>
    api.post("/sales/quotes/similar-projects/search", payload),

  getSimilarForQuote: (quoteId, params = {}) =>
    api.get(`/sales/quotes/${quoteId}/similar-projects`, { params }),

  calibrate: (payload) => api.post("/sales/quotes/calibrate", payload),

  previewReuseTemplate: (projectId) =>
    api.get(`/sales/quotes/reuse-template/${projectId}`),

  reuseFromProject: (payload) =>
    api.post("/sales/quotes/reuse-from-project", payload),

  applyCalibration: (payload) =>
    api.post("/sales/quotes/apply-calibration", payload),
};
