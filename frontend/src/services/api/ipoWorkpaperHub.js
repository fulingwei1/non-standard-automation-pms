import { api } from "./client.js";

/**
 * 发行人 IPO 四大循环迎检底稿包 API
 */
export const ipoWorkpaperHubApi = {
  getDashboard: (params = {}) =>
    api.get("/finance/ipo-workpaper/dashboard", { params }),

  getAnomalies: (params = {}) =>
    api.get("/finance/ipo-workpaper/anomalies", { params }),

  generatePackage: (body) =>
    api.post("/finance/ipo-workpaper/packages/generate", body),

  exportPackage: (body) =>
    api.post("/finance/ipo-workpaper/packages/export", body, {
      responseType: "blob",
    }),

  listPackages: (params = {}) =>
    api.get("/finance/ipo-workpaper/packages", { params }),

  listFindings: (params = {}) =>
    api.get("/finance/ipo-workpaper/findings", { params }),

  assignFinding: (findingId, body) =>
    api.post(`/finance/ipo-workpaper/findings/${findingId}/assign`, body),

  resolveFinding: (findingId, body) =>
    api.post(`/finance/ipo-workpaper/findings/${findingId}/resolve`, body),

  closeFinding: (findingId, body = {}) =>
    api.post(`/finance/ipo-workpaper/findings/${findingId}/close`, body),
};

export default ipoWorkpaperHubApi;
