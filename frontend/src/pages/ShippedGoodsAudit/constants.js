export const STATUS_LABEL = {
  SHIPPED: "已发货",
  IN_TRANSIT: "物流中",
  SITE_STORED: "现场存放",
  OVERDUE: "超期未验",
  FINAL_ACCEPTED: "已终验",
  WRITTEN_OFF: "已核销",
};

export const OVERDUE_COLOR = {
  NONE: "bg-emerald-100 text-emerald-800",
  D90: "bg-amber-100 text-amber-800",
  D180: "bg-orange-100 text-orange-800",
  D365: "bg-rose-100 text-rose-800",
};

export const REPLY_LABEL = {
  PENDING: "待回函",
  MATCHED: "相符",
  MISMATCHED: "不符",
  NO_REPLY: "未回函",
};

export const money = (v) =>
  `¥${Number(v || 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
