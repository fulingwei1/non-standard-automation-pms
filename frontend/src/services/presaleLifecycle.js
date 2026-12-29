import { api } from "./api/client";
const root = "/presale/flows";
const read = (path, params) =>
  api.get(root + path, { params }).then((r) => r.data);
const write = (path, body, options) =>
  api.post(root + path, body, options).then((r) => r.data);

export const lifecycle = {
  capabilities: () => read("/capabilities"),
  tickets: (params) => read("/tickets", params),
  inbox: (params) => read("/inbox", params),
  opportunities: (params) => read("/opportunities", params),
  open: (payload) => write("/open", payload),
  managers: (params) => read("/managers", params),
  flow: (id) => read("/" + id),
  matches: (id) => read("/" + id + "/matches"),
  feedback: (id) => read("/" + id + "/feedback"),
  preview: (id, cmd) => write("/" + id + "/cost-preview", cmd),
  act: (id, cmd) => write("/" + id + "/actions", cmd),
  pendingInquiry: (id) => read("/" + id + "/pending-inquiry"),
  listRfqs: (id) => read("/" + id + "/rfqs"),
  createRfqs: (id, body) => write("/" + id + "/rfqs", body),
  applyRfq: (id, rfqId) => write("/" + id + "/rfqs/" + rfqId + "/apply"),
  intake: (
    id,
    { revision, key, inquiry, sources, keep_source_ids = [], use_local_ai },
  ) => {
    const form = new FormData();
    form.set("key", key);
    form.set("revision", String(revision));
    form.set("inquiry", inquiry);
    form.set("use_local_ai", String(use_local_ai));
    form.set("keep_source_ids", JSON.stringify(keep_source_ids));
    form.set("kinds", JSON.stringify(sources.map((s) => s.kind)));
    for (const source of sources) form.append("files", source.file);
    return write("/" + id + "/intake", form, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 900000,
    });
  },
  download: async (ticket, path, filename) => {
    const response = await api.get(root + "/" + ticket + "/" + path, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  },
  configTiers: (id) => read("/" + id + "/config-tiers"),
  comparisonPdf: (id, { revision, include_margin = false }) =>
    api
      .get(root + "/" + id + "/comparison-pdf", {
        params: { revision, include_margin },
        responseType: "blob",
      })
      .then((response) => {
        const suffix = include_margin ? "internal" : "customer";
        const url = URL.createObjectURL(response.data);
        const link = document.createElement("a");
        link.href = url;
        link.download = `tier-compare-${id}-r${revision}-${suffix}.pdf`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      }),
};
