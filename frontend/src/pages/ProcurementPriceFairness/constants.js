export const RFQ_STATUS = {
  DRAFT: { cn: "草稿", className: "bg-slate-100 text-slate-700 border-slate-200" },
  QUOTING: { cn: "询价中", className: "bg-sky-100 text-sky-800 border-sky-200" },
  PENDING_SINGLE_SOURCE: {
    cn: "单一来源待批",
    className: "bg-amber-100 text-amber-800 border-amber-200",
  },
  PENDING_PREMIUM: {
    cn: "溢价待批",
    className: "bg-orange-100 text-orange-800 border-orange-200",
  },
  AWARDED: {
    cn: "已定标",
    className: "bg-emerald-100 text-emerald-800 border-emerald-200",
  },
  CANCELLED: { cn: "已取消", className: "bg-zinc-100 text-zinc-600 border-zinc-200" },
};

export const APPROVAL_TYPE = {
  SINGLE_SOURCE: "单一来源特批",
  PREMIUM_DEVIATION: "溢价偏离升级",
};

export function formatMoney(value) {
  if (value === null || value === undefined || value === "") return "-";
  const n = Number(value);
  if (!Number.isFinite(n)) return "-";
  return n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function formatRatio(value) {
  if (value === null || value === undefined || value === "") return "-";
  const n = Number(value);
  if (!Number.isFinite(n)) return "-";
  return `${(n * 100).toFixed(1)}%`;
}

export function statusMeta(status) {
  return RFQ_STATUS[status] || RFQ_STATUS.DRAFT;
}
