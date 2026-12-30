export const MODE_LABELS = {
  FINAL_ACCEPTANCE: "终验时点确认",
  CUSTOMER_SIGN_OFF: "客户签收确认",
  MILESTONE: "里程碑分段确认",
  OVER_TIME: "履约进度确认",
};

export const STATUS_LABELS = {
  DRAFT: "草稿",
  CONFIRMED: "已确认",
  BLOCKED: "已拦截",
  REVERSED: "已冲销",
  PENDING: "待审批",
  APPROVED: "已特批",
  CONTRACTED: "已补签",
  OVERDUE: "逾期未补签",
  CANCELLED: "已取消",
};

export function formatMoney(v) {
  if (v === null || v === undefined || v === "") return "-";
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  return n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function riskClass(flag) {
  if (!flag) return "text-muted-foreground";
  if (String(flag).includes("MISSING") || String(flag).includes("PARTY")) {
    return "text-red-700 dark:text-red-300 font-medium";
  }
  return "text-amber-700 dark:text-amber-300";
}
