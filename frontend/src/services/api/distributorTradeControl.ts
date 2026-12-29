import { api } from "./client.js";

const BASE = "/distributor-trade-control";

export const distributorTradeControlApi = {
  // Distributors
  listDistributors: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/distributors`, { params }),
  createDistributor: (data: Record<string, unknown>) =>
    api.post(`${BASE}/distributors`, data),
  getDistributor: (id: number) => api.get(`${BASE}/distributors/${id}`),
  updateDistributor: (id: number, data: Record<string, unknown>) =>
    api.patch(`${BASE}/distributors/${id}`, data),

  // Sell-through
  listSellthroughReports: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/sellthrough-reports`, { params }),
  createSellthroughReport: (data: Record<string, unknown>) =>
    api.post(`${BASE}/sellthrough-reports`, data),

  // Rebates
  listRebates: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/rebates`, { params }),
  createRebate: (data: Record<string, unknown>) =>
    api.post(`${BASE}/rebates`, data),
  getNetRevenue: (params: Record<string, unknown>) =>
    api.get(`${BASE}/rebates/net-revenue`, { params }),

  // Spare parts
  listSparePartOrders: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/spare-part-orders`, { params }),
  createSparePartOrder: (data: Record<string, unknown>) =>
    api.post(`${BASE}/spare-part-orders`, data),
  updateSparePartOrder: (id: number, data: Record<string, unknown>) =>
    api.patch(`${BASE}/spare-part-orders/${id}`, data),
  confirmSparePartRevenue: (id: number) =>
    api.post(`${BASE}/spare-part-orders/${id}/confirm-revenue`, {}),

  // Trade
  listTradeTransactions: (params?: Record<string, unknown>) =>
    api.get(`${BASE}/trade-transactions`, { params }),
  createTradeTransaction: (data: Record<string, unknown>) =>
    api.post(`${BASE}/trade-transactions`, data),
  updateTradeTransaction: (id: number, data: Record<string, unknown>) =>
    api.patch(`${BASE}/trade-transactions/${id}`, data),
  confirmTradeRevenue: (id: number, data?: Record<string, unknown>) =>
    api.post(`${BASE}/trade-transactions/${id}/confirm-revenue`, data || {}),

  // Export
  exportAuditEvidence: (params: Record<string, unknown>) =>
    api.get(`${BASE}/export`, {
      params,
      responseType: params.format === "csv" ? "blob" : "json",
    }),
};

export default distributorTradeControlApi;
