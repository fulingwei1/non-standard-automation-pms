export const LIGHT_LABEL = {
  GREEN: "正常",
  YELLOW: "预警",
  RED: "超支",
  NONE: "未设预算",
};

export const LIGHT_CLASS = {
  GREEN: "bg-emerald-100 text-emerald-800",
  YELLOW: "bg-amber-100 text-amber-800",
  RED: "bg-red-100 text-red-800",
  NONE: "bg-slate-100 text-slate-600",
};

export const ISSUE_CATEGORIES = [
  { value: "MECHANICAL", label: "机械" },
  { value: "ELECTRICAL", label: "电气" },
  { value: "SOFTWARE", label: "软件" },
  { value: "PROCESS", label: "工艺" },
  { value: "CUSTOMER_SITE", label: "客户现场" },
];

export const CHECK_STATUSES = [
  { value: "PASS", label: "通过" },
  { value: "FAIL", label: "不通过" },
  { value: "RECTIFYING", label: "整改中" },
  { value: "PENDING", label: "待检" },
];

export function todayIsoDate() {
  return new Date().toISOString().slice(0, 10);
}

export function unwrapData(res) {
  return res?.data?.data ?? res?.data ?? null;
}

export function unwrapList(res) {
  const data = unwrapData(res);
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.items)) return data.items;
  return [];
}
