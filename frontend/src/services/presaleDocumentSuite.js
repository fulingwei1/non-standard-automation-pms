import { api } from "./api/client";

const root = "/presale/document-suite";

const read = (path, params) =>
  api.get(root + path, { params }).then((r) => r.data);
const write = (path, body) => api.post(root + path, body).then((r) => r.data);
const put = (path, body) => api.put(root + path, body).then((r) => r.data);

async function download(path, filename) {
  const response = await api.get(root + path, { responseType: "blob" });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export const documentSuite = {
  suite: (opportunityId) => read(`/opportunities/${opportunityId}`),
  detectDrift: (opportunityId) => write(`/opportunities/${opportunityId}/detect-drift`, {}),
  regenerate: (opportunityId, body = {}) =>
    write(`/opportunities/${opportunityId}/regenerate`, body),

  generateAgreement: (body) => write("/technical-agreements/generate", body),
  listAgreements: (opportunityId) =>
    read("/technical-agreements", { opportunity_id: opportunityId }),
  getAgreement: (id) => read(`/technical-agreements/${id}`),
  updateAgreementContent: (id, content) =>
    put(`/technical-agreements/${id}/content`, { content }),
  submitAgreementReview: (id) => write(`/technical-agreements/${id}/submit-review`, {}),
  finalizeAgreement: (id) => write(`/technical-agreements/${id}/finalize`, {}),
  syncAcceptance: (id, projectId) =>
    api
      .post(`/presale/document-suite/technical-agreements/${id}/sync-acceptance`, null, {
        params: projectId ? { project_id: projectId } : undefined,
      })
      .then((r) => r.data),
  exportAgreement: (id, fmt = "docx") =>
    download(
      `/technical-agreements/${id}/export?fmt=${fmt}`,
      `technical-agreement-${id}.${fmt}`,
    ),

  generateContractDraft: (body) => write("/contract-drafts/generate", body),
  listContractDrafts: (opportunityId) =>
    read("/contract-drafts", { opportunity_id: opportunityId }),
  getContractDraft: (id) => read(`/contract-drafts/${id}`),
  updateContractDraft: (id, body) => put(`/contract-drafts/${id}`, body),
  convertContractDraft: (id, body = {}) => write(`/contract-drafts/${id}/convert`, body),
  exportContractDraft: (id, fmt = "docx") =>
    download(`/contract-drafts/${id}/export?fmt=${fmt}`, `contract-draft-${id}.${fmt}`),

  getRedlineConfig: () => read("/redline-config"),
  updateRedlineConfig: (body) => put("/redline-config", body),
};
