export const TABS = [
  { key: "templates", label: "模板管理" },
  { key: "runs", label: "执行打勾" },
  { key: "defects", label: "缺陷队列" },
  { key: "release", label: "签字放行" },
];

export const RESULT_OPTIONS = [
  { value: "PASS", label: "通过" },
  { value: "FAIL", label: "不通过" },
  { value: "NA", label: "不适用" },
];

export function errorText(error) {
  const detail = error?.response?.data?.detail || error?.response?.data?.message;
  return typeof detail === "string" ? detail : "请求失败，请稍后重试";
}

export function StatusBadge({ value }) {
  return (
    <span className="inline-flex rounded px-2 py-0.5 text-xs bg-slate-100 text-slate-700">
      {value || "-"}
    </span>
  );
}
