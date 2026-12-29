/** Payment status badge / filter config for receivable list */
export const paymentStatusConfig = {
  PENDING: { label: "待收款", color: "bg-amber-500" },
  PARTIAL: { label: "部分回款", color: "bg-blue-500" },
  OVERDUE: { label: "逾期", color: "bg-red-500" },
  PAID: { label: "已结清", color: "bg-emerald-500" },
};

/** Aging bucket display order (lower first) */
export const agingBucketOrder = {
  not_due: 0,
  "0-30": 1,
  "31-90": 2,
  "91-180": 3,
  "181-365": 4,
  over_1y: 5,
  // legacy aliases kept so old payloads still sort
  current: 0,
  "31-60": 2,
  "61-90": 2,
  "90+": 3,
};

export const agingBucketLabelMap = {
  not_due: "未到期",
  "0-30": "0-30天",
  "31-90": "31-90天",
  "91-180": "91-180天",
  "181-365": "181-365天",
  over_1y: "1年以上",
  current: "未到期",
  "31-60": "31-90天",
  "61-90": "31-90天",
  "90+": "90天以上",
};

export const agingBucketColorMap = {
  not_due: "bg-slate-500",
  "0-30": "bg-emerald-500",
  "31-90": "bg-amber-500",
  "91-180": "bg-orange-500",
  "181-365": "bg-red-500",
  over_1y: "bg-red-700",
  current: "bg-slate-500",
  "31-60": "bg-amber-500",
  "61-90": "bg-amber-500",
  "90+": "bg-orange-500",
};

/** Canonical bucket keys to render (skip aliases when both present) */
export const agingCanonicalKeys = [
  "not_due",
  "0-30",
  "31-90",
  "91-180",
  "181-365",
  "over_1y",
];

// 兼容已有测试 / hooks
export const statusConfigs = {
  pending: { label: "待收款", color: "bg-amber-500" },
  partial: { label: "部分收款", color: "bg-blue-500" },
  completed: { label: "已收款", color: "bg-emerald-500" },
  overdue: { label: "逾期", color: "bg-red-500" },
};

export const agingConfigs = {
  not_due: { label: "未到期", color: "bg-slate-500", range: "未到期" },
  "0-30": { label: "0-30天", color: "bg-emerald-500", range: "0-30天" },
  "31-90": { label: "31-90天", color: "bg-amber-500", range: "31-90天" },
  "91-180": { label: "91-180天", color: "bg-orange-500", range: "91-180天" },
  "181-365": { label: "181-365天", color: "bg-red-500", range: "181-365天" },
  over_1y: { label: "1年以上", color: "bg-red-700", range: ">365天" },
  current: { label: "未到期", color: "bg-emerald-500", range: "0天" },
  "1-30": { label: "1-30天", color: "bg-amber-500", range: "1-30天" },
  "31-60": { label: "31-60天", color: "bg-orange-500", range: "31-60天" },
  "61-90": { label: "61-90天", color: "bg-red-400", range: "61-90天" },
  "90+": { label: "90天以上", color: "bg-red-600", range: ">90天" },
};
