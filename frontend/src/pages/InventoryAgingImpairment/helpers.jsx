export const prefix = "/inventory-aging-impairment";

export const money = (v) =>
  v == null || v === ""
    ? "—"
    : "¥" +
      Number(v).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });

export const errorText = (e) => {
  const v = e.response?.data?.detail || e.response?.data?.message;
  return typeof v === "string" ? v : "请求失败，请稍后重试";
};

export const currentPeriod = () => {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0");
};

export function Card({ title, value, hint }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-sm text-slate-500">{title}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900">{value}</div>
      {hint ? <div className="mt-1 text-xs text-slate-400">{hint}</div> : null}
    </div>
  );
}
