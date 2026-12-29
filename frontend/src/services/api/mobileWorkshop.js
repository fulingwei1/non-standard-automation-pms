import { api } from "./client.js";

/**
 * 车间移动端辅助 API（/mobile-workshop）
 */
export const mobileWorkshopApi = {
  resolveScan: (raw) => api.post("/mobile-workshop/scan/resolve", { raw }),
  getWorkOrderQr: (id) => api.get(`/mobile-workshop/qr/work-order/${id}`),
  getWorkstationQr: (id) => api.get(`/mobile-workshop/qr/workstation/${id}`),
  shortageExpedite: (data) => api.post("/mobile-workshop/shortage/expedite", data),
  listMyExpedites: (params) =>
    api.get("/mobile-workshop/shortage/expedite/my", { params }),
  getExpedite: (id) => api.get(`/mobile-workshop/shortage/expedite/${id}`),
  preuploadPhoto: (file, exceptionId) => {
    const form = new FormData();
    form.append("file", file);
    if (exceptionId != null) {
      form.append("exception_id", String(exceptionId));
    }
    return api.post("/mobile-workshop/photos/preupload", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  uploadExceptionPhotos: (exceptionId, files) => {
    const form = new FormData();
    (files || []).forEach((file) => form.append("files", file));
    return api.post(`/mobile-workshop/exceptions/${exceptionId}/photos`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  bindExceptionPhotos: (exceptionId, photoIds) =>
    api.post(`/mobile-workshop/exceptions/${exceptionId}/photos/bind`, photoIds),
  listExceptionPhotos: (exceptionId) =>
    api.get(`/mobile-workshop/exceptions/${exceptionId}/photos`),
  downloadPhotoUrl: (photoId) =>
    `/api/v1/mobile-workshop/photos/${photoId}/download`,
};
