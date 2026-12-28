import { api } from "./api/client";

const root = "/presale/project-library";
const read = (path, params) =>
  api.get(root + path, { params }).then((r) => r.data);
const write = (path, data) => api.post(root + path, data).then((r) => r.data);

export const projectLibrary = {
  capabilities: () => read("/capabilities"),
  lineExperience: (form, page = 1) =>
    write("/line-experience?page_size=6&page=" + page, form),
  sample: (id) => read("/projects/" + id + "/cost-sample"),
  captureSample: (id, form) => write("/projects/" + id + "/cost-sample", form),
  verifySample: (id, sample, form) =>
    write("/projects/" + id + "/cost-sample/" + sample + "/verify", form),
  projects: (params) => read("/projects", params),
  details: (id) => read("/projects/" + id),
  unlinked: (params) => read("/unlinked-cases", params),
  link: (projectId, caseId) =>
    write("/projects/" + projectId + "/cases/" + caseId, {}),
  suggestion: (id) =>
    api.get("/presale/ai/quotation/" + id).then((r) => r.data),
  tickets: (params) => read("/tickets", params),
  prices: (params) => read("/prices", params),
  preview: (payload) => write("/preview", payload),
  save: (payload) => write("/drafts", payload),
  drafts: (params) => read("/drafts", params),
  promote: (id) =>
    api
      .post("/presale/ai/quotation/" + id + "/promote-to-sales-quote", {})
      .then((r) => r.data),
};
