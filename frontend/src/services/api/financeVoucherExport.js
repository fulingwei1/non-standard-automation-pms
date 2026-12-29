import api from "./client";

const prefix = "/finance/voucher-export";

export const financeVoucherExportApi = {
  getSettings: () => api.get(`${prefix}/settings`),
  updateSettings: (payload) => api.put(`${prefix}/settings`, payload),
  listAccountMappings: () => api.get(`${prefix}/account-mappings`),
  upsertAccountMapping: (payload) => api.put(`${prefix}/account-mappings`, payload),
  fieldDescriptions: () => api.get(`${prefix}/field-descriptions`),
  preview: (params) => api.get(`${prefix}/preview`, { params }),
  exportFile: (params) =>
    api.get(`${prefix}/export`, { params, responseType: "blob" }),
  listBatches: (params) => api.get(`${prefix}/batches`, { params }),
};
