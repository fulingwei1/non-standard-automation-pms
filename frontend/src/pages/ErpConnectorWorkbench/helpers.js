export function payload(res) {
  return res?.formatted ?? res?.data?.data ?? res?.data ?? {};
}

export function errText(e) {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  if (typeof v === "string") return v;
  if (v && typeof v === "object") return v.message || JSON.stringify(v);
  return "请求失败";
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const EMPTY_CONNECTOR = {
  connector_code: "",
  connector_name: "",
  connector_type: "GENERIC_CSV",
  connection_mode: "OFFLINE",
  base_url: "",
  app_key: "",
  app_secret: "",
  access_token: "",
  acct_id: "",
  enabled: true,
};

export const EMPTY_MAPPING = {
  mapping_type: "ACCOUNT_SUBJECT",
  erp_code: "",
  erp_name: "",
  pms_code: "",
  pms_name: "",
  is_active: true,
  remark: "",
};
