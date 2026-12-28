import { api } from "./client.js";

export const aiSalesApi = {
  recommendScripts: (customerId, opportunityId, scenario) =>
    api.get(`/sales/ai/customers/${customerId}/recommend-scripts`, {
      params: { opportunity_id: opportunityId, scenario_type: scenario },
    }),
  generateProposal: (opportunityId, type) =>
    api.post(`/sales/ai/opportunities/${opportunityId}/generate-proposal`, null, {
      params: { proposal_type: type },
    }),
  analyzeCompetitor: (name, category) =>
    api.get("/sales/ai/competitor-analysis", {
      params: { competitor_name: name, product_category: category },
    }),
  getChurnRiskList: () => api.get("/sales/ai/churn-risk-list"),
};
