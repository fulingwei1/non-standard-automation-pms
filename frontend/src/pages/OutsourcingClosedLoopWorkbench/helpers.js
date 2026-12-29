export function unwrapList(response) {
  const payload = response?.formatted ?? response?.data ?? response;
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data?.items)) return payload.data.items;
  if (Array.isArray(payload?.data)) return payload.data;
  return [];
}

export function errorText(error) {
  const detail = error?.response?.data?.detail || error?.response?.data?.message;
  if (typeof detail === "string") return detail;
  return error?.message || "请求失败";
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export function toNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function wipBalance(row) {
  if (row?.balance_qty != null) return toNumber(row.balance_qty);
  if (row?.balance != null) return toNumber(row.balance);
  const issued = row?.quantity ?? row?.issued_qty;
  return toNumber(issued) - toNumber(row?.returned_qty) - toNumber(row?.consumed_qty);
}

export function labelOf(map, id, fallback) {
  if (id == null || id === "") return fallback || "-";
  return map?.[id] || map?.[String(id)] || fallback || `#${id}`;
}

export const PROCESS_TYPES = [
  { value: "MACHINING", label: "机加工" },
  { value: "SHEET_METAL", label: "钣金" },
  { value: "PLATING", label: "表面处理" },
  { value: "HEAT_TREATMENT", label: "热处理" },
  { value: "ASSEMBLY", label: "装配" },
];

export const ISSUE_STATUS = {
  DRAFT: "草稿",
  ISSUED: "已发料",
  PARTIAL_RETURNED: "部分回厂",
  CLOSED: "已关闭",
};

export const QC_STATUS = {
  DRAFT: "待确认",
  CONFIRMED: "已确认",
  POSTED: "已过账",
};

export const RECON_STATUS = {
  DRAFT: "草稿",
  PENDING: "待确认",
  CONFIRMED: "已确认",
  LOCKED: "已锁定",
};

export const emptyIssueItem = () => ({
  drawing_no: "",
  part_no: "",
  quantity: "",
  weight: "",
  batch_no: "",
});

export const emptyIssueForm = () => ({
  order_id: "",
  project_id: "",
  vendor_id: "",
  process_type: "MACHINING",
  items: [emptyIssueItem()],
});

export const emptyQcForm = () => ({
  issue_id: "",
  order_id: "",
  project_id: "",
  vendor_id: "",
  drawing_no: "",
  part_no: "",
  received_qty: "",
  qualified_qty: "",
  defective_qty: "",
  rework_qty: "",
  scrap_qty: "",
  scrap_deduction: "",
  expected_return_date: "",
});

export const emptyReconForm = () => ({
  vendor_id: "",
  project_id: "",
  period_start: "",
  period_end: "",
});
