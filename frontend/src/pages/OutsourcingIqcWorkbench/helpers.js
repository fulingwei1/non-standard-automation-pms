export const STAGE_LABELS = {
  MATERIAL_PREP: "下料",
  ROUGH_MACHINING: "粗加",
  HEAT_TREATMENT: "热处理",
  FINISH_MACHINING: "精加",
  SURFACE_TREATMENT: "表面处理",
  INSPECTION_READY: "送检",
  RECEIVED: "入库",
};

export const STAGE_ORDER = Object.keys(STAGE_LABELS);

export const ALERT_LABELS = {
  NONE: "正常",
  YELLOW: "临期黄",
  RED: "超期红",
};

export const DEFECT_LABELS = {
  DIMENSION: "尺寸超差",
  SURFACE: "表面处理不合格",
  MATERIAL: "材质错误",
  MISSING_PROCESS: "漏加工",
  APPEARANCE: "外观损伤",
};

export const DISP_LABELS = {
  CONCESSION: "让步接收",
  SUPPLIER_REWORK: "供应商返工",
  RETURN_AND_REPLACE: "退货急补",
};

export const GRADE_COLORS = {
  A: "text-emerald-600",
  B: "text-sky-600",
  C: "text-amber-600",
  D: "text-rose-600",
};

export function unwrapList(response) {
  const payload = response?.formatted ?? response?.data ?? response;
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data?.items)) return payload.data.items;
  if (Array.isArray(payload?.data)) return payload.data;
  return [];
}

export function errorText(error) {
  const detail = error?.response?.data?.detail || error?.response?.data?.message;
  if (typeof detail === "string") return detail;
  return error?.message || "Request failed";
}

export function nextStage(current) {
  const idx = STAGE_ORDER.indexOf(current);
  if (idx < 0 || idx >= STAGE_ORDER.length - 1) return null;
  return STAGE_ORDER[idx + 1];
}

export function currentPeriodKey() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${now.getFullYear()}-${month}`;
}
