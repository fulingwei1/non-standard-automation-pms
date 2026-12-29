export const statusTone = {
  AVAILABLE: "bg-emerald-100 text-emerald-800",
  WARNING: "bg-amber-100 text-amber-800",
  CALIBRATION_EXPIRED: "bg-rose-100 text-rose-800",
  RETIRED: "bg-slate-100 text-slate-700",
};

export const statusLabel = {
  AVAILABLE: "绿灯·可用",
  WARNING: "黄灯·临期",
  CALIBRATION_EXPIRED: "红灯·过期锁定",
  RETIRED: "已报废",
};

export const currentMonth = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

export const money = (v) =>
  Number(v ?? 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

export function unwrapList(res) {
  const payload = res?.data?.data || res?.data || res || {};
  if (Array.isArray(payload)) return payload;
  return payload.items || [];
}
