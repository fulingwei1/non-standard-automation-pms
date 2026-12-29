import { api } from "./client.js";

/**
 * 绩效闭环增强 API（开关 / 目标对齐 / 辅导 / 强制分布 / 面谈 PIP）
 */
export const performanceLoopApi = {
  getSettings: () => api.get("/performance/loop/settings"),
  updateSettings: (data) => api.put("/performance/loop/settings", data),

  listAlignmentLinks: (params) =>
    api.get("/performance/loop/goal-alignment/links", { params }),
  createAlignmentLink: (data) =>
    api.post("/performance/loop/goal-alignment/links", data),
  deactivateAlignmentLink: (linkId) =>
    api.delete(`/performance/loop/goal-alignment/links/${linkId}`),
  recordConfidence: (data) =>
    api.post("/performance/loop/goal-alignment/confidence", data),
  getCurrentConfidence: (params) =>
    api.get("/performance/loop/goal-alignment/confidence/current", { params }),
  listConfidenceHistory: (params) =>
    api.get("/performance/loop/goal-alignment/confidence/history", { params }),

  listCoachingSessions: (params) =>
    api.get("/performance/loop/coaching/sessions", { params }),
  getCoachingSession: (sessionId) =>
    api.get(`/performance/loop/coaching/sessions/${sessionId}`),
  createCoachingSession: (data) =>
    api.post("/performance/loop/coaching/sessions", data),
  updateCoachingSession: (sessionId, data) =>
    api.put(`/performance/loop/coaching/sessions/${sessionId}`, data),
  completeCoachingSession: (sessionId) =>
    api.post(`/performance/loop/coaching/sessions/${sessionId}/complete`),
  completeActionItem: (itemId) =>
    api.post(`/performance/loop/coaching/action-items/${itemId}/complete`),

  listDistributionRules: (params) =>
    api.get("/performance/loop/forced-distribution/rules", { params }),
  createDistributionRule: (data) =>
    api.post("/performance/loop/forced-distribution/rules", data),
  updateDistributionRule: (ruleId, data) =>
    api.put(`/performance/loop/forced-distribution/rules/${ruleId}`, data),
  getDistributionBoard: (params) =>
    api.get("/performance/loop/forced-distribution/board", { params }),
  validateDistribution: (params) =>
    api.post("/performance/loop/forced-distribution/validate", null, { params }),
  listCalibrationSessions: (params) =>
    api.get("/performance/loop/forced-distribution/sessions", { params }),
  getCalibrationSession: (sessionId) =>
    api.get(`/performance/loop/forced-distribution/sessions/${sessionId}`),
  createCalibrationSession: (data) =>
    api.post("/performance/loop/forced-distribution/sessions", data),
  addCalibrationAdjustments: (sessionId, data) =>
    api.post(
      `/performance/loop/forced-distribution/sessions/${sessionId}/adjustments`,
      data,
    ),
  confirmCalibration: (sessionId, data) =>
    api.post(
      `/performance/loop/forced-distribution/sessions/${sessionId}/confirm`,
      data,
    ),
  publishCalibration: (sessionId) =>
    api.post(
      `/performance/loop/forced-distribution/sessions/${sessionId}/publish`,
    ),

  getCLevelTemplate: () =>
    api.get("/performance/loop/interview-pip/c-level-template"),
  listInterviews: (params) =>
    api.get("/performance/loop/interview-pip/interviews", { params }),
  getInterview: (interviewId) =>
    api.get(`/performance/loop/interview-pip/interviews/${interviewId}`),
  createInterview: (data) =>
    api.post("/performance/loop/interview-pip/interviews", data),
  updateInterview: (interviewId, data) =>
    api.put(`/performance/loop/interview-pip/interviews/${interviewId}`, data),
  submitInterview: (interviewId) =>
    api.post(`/performance/loop/interview-pip/interviews/${interviewId}/submit`),
  confirmInterview: (interviewId, data) =>
    api.post(
      `/performance/loop/interview-pip/interviews/${interviewId}/confirm`,
      data,
    ),
  appealInterview: (interviewId, data) =>
    api.post(
      `/performance/loop/interview-pip/interviews/${interviewId}/appeal`,
      data,
    ),
  listPips: (params) =>
    api.get("/performance/loop/interview-pip/pips", { params }),
  getPip: (pipId) => api.get(`/performance/loop/interview-pip/pips/${pipId}`),
  createPip: (data) => api.post("/performance/loop/interview-pip/pips", data),
  reviewPipMilestone: (milestoneId, data) =>
    api.post(
      `/performance/loop/interview-pip/milestones/${milestoneId}/review`,
      data,
    ),
  closePip: (pipId, data) =>
    api.post(`/performance/loop/interview-pip/pips/${pipId}/close`, data),
};
