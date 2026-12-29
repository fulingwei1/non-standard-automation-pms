export const SIGNAL_CLASS = {
  GREEN: "bg-emerald-100 text-emerald-800",
  YELLOW: "bg-amber-100 text-amber-800",
  RED: "bg-rose-100 text-rose-800",
};

export const STATUS_LABEL = {
  DRAFT: "草稿",
  PENDING_APPROVAL: "审批中",
  ACTIVE: "已生效",
  ARCHIVED: "已归档",
  APPROVED: "已通过",
  REJECTED: "已驳回",
};

export const ACCOUNT_POOLS = [
  { code: "SALES_EXPENSE", label: "销售费用" },
  { code: "RD_EXPENSE", label: "研发费用" },
  { code: "ADMIN_EXPENSE", label: "管理费用" },
  { code: "MFG_EXPENSE", label: "制造费用" },
  { code: "CAPEX", label: "采购/资本开支" },
];

export const currentYear = () => new Date().getFullYear();
export const currentMonth = () => new Date().getMonth() + 1;

export const unwrap = (res) => res?.data ?? res;

export const moneyText = (v) => {
  const n = Number(v);
  return Number.isFinite(n)
    ? n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : String(v ?? "");
};
