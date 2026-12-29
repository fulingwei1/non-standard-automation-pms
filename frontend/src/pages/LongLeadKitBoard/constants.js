export const TRAFFIC_LIGHTS = {
  RED: {
    label: "Red",
    cn: "红灯",
    className: "bg-red-100 text-red-800 border-red-200",
    dot: "bg-red-500",
  },
  YELLOW: {
    label: "Yellow",
    cn: "黄灯",
    className: "bg-amber-100 text-amber-800 border-amber-200",
    dot: "bg-amber-400",
  },
  GREEN: {
    label: "Green",
    cn: "绿灯",
    className: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dot: "bg-emerald-500",
  },
};

export const COUNTDOWN_ALERTS = {
  T14: { cn: "T-14 黄灯", className: "bg-amber-50 text-amber-800 border-amber-200" },
  T7: { cn: "T-7 红灯", className: "bg-red-50 text-red-800 border-red-200" },
  NONE: { cn: "-", className: "text-slate-400" },
};

export const LOCK_STATUSES = {
  PENDING: "待锁",
  LOCKED: "已锁货",
  ORDERED: "已下单",
  ARRIVED: "已到货",
  DELAYED: "延误",
};

export function formatPct(rate) {
  if (rate === null || rate === undefined || rate === "") return "-";
  const n = Number(rate);
  if (!Number.isFinite(n)) return "-";
  return `${(n * 100).toFixed(1)}%`;
}
