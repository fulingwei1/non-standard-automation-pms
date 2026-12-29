export const LIGHT_CLASS = {
  GREEN: "text-emerald-700 bg-emerald-50",
  YELLOW: "text-amber-700 bg-amber-50",
  RED: "text-rose-700 bg-rose-50",
};

export const METHOD_LABEL = {
  CALL: "电话",
  VISIT: "上门",
  LETTER: "函件",
  EMAIL: "邮件",
  LEGAL: "法务",
  OTHER: "其他",
};

export const money = (v) =>
  Number(v || 0).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

export const pct = (v) => `${Number(v || 0).toFixed(2)}%`;

export const errText = (e) => {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  return typeof v === "string" ? v : "请求失败，请稍后重试";
};
