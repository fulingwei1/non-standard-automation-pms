/**
 * 设计评审门禁 + BOM 发布基线 API
 */
import { api } from "./client";

const GATE = "/design-review-gates";
const BASELINE = "/bom-baselines";

export const designReviewGateApi = {
  list: (params) => api.get(GATE, { params }),
  get: (id) => api.get(`${GATE}/${id}`),
  create: (data) => api.post(GATE, data),
  submit: (id) => api.post(`${GATE}/${id}/submit`),
  signoff: (id, discipline, data) =>
    api.post(`${GATE}/${id}/signoffs/${discipline}`, data),
  gateStatus: (id) => api.get(`${GATE}/${id}/gate-status`),
};

export const bomBaselineApi = {
  list: (params) => api.get(BASELINE, { params }),
  get: (id) => api.get(`${BASELINE}/${id}`),
  freeze: (data) => api.post(`${BASELINE}/freeze`, data),
  void: (id, data) => api.post(`${BASELINE}/${id}/void`, data),
  diff: (fromId, toId) =>
    api.get(`${BASELINE}/diff`, { params: { from_id: fromId, to_id: toId } }),
  validate: (data) => api.post(`${BASELINE}/validate`, data),
};
