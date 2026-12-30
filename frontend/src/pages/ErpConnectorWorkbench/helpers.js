export const PAGE_SIZE = 20;
const MAX_FILE_SIZE = 10 * 1024 * 1024;

export const DEFAULT_META = {
  connector_types: {
    KINGDEE_CLOUD: "金蝶云星空 K/3 Cloud",
    YONYOU_U9: "用友 U9 Cloud",
    YONYOU_NC: "用友 NC",
    GENERIC_CSV: "通用 CSV/Excel/JSON",
    FEISHU_RDM: "飞书研发工作台（RDM）",
  },
  document_types: {
    VOUCHER: "财务凭证",
    INVENTORY_MOVEMENT: "领料/出库/存货流水",
    SALES_INVOICE: "销售发票/开票",
    BANK_RECEIPT: "银行收付款回单",
    RD_PROJECT: "研发项目立项与边界清单",
    RD_TIMESHEET: "研发分项目日工时与考勤核对",
    RD_MATERIAL_DISPOSITION: "研发领料与五路处置闭环",
    RD_EXPENSE_VOUCHER: "研发费用归集与凭证清单",
  },
  rd_document_types: {
    RD_PROJECT: "研发项目立项与边界清单",
    RD_TIMESHEET: "研发分项目日工时与考勤核对",
    RD_MATERIAL_DISPOSITION: "研发领料与五路处置闭环",
    RD_EXPENSE_VOUCHER: "研发费用归集与凭证清单",
  },
  mapping_types: {
    ACCOUNT_SUBJECT: "会计科目映射",
    CUSTOMER: "客户映射",
    SUPPLIER: "供应商映射",
    MATERIAL: "物料映射",
    PROJECT: "项目映射",
  },
  error_codes: {
    MISSING_REQUIRED_FIELD: "缺必填字段",
    INVALID_AMOUNT: "金额异常",
    DUPLICATE_RECORD: "重复记录（幂等跳过）",
    UNMAPPED_SUBJECT: "科目/项目未映射",
    CROSS_PERIOD_ANOMALY: "跨期异常",
    RD_TIMESHEET_OVER_ATTENDANCE: "工时超考勤告警",
    RD_TIMESHEET_SELF_APPROVE: "工时自审告警",
    RD_MATERIAL_OPEN_LOOP: "研发领料未完成处置闭环",
    RD_PROTOTYPE_UNOFFSET: "样机转售未冲减研发费用",
    RD_EXPENSE_WITHOUT_PROJECT: "无立项直接归集研发费用",
  },
};

export const RD_ENTITY_TYPES = [
  "RD_PROJECT",
  "RD_TIMESHEET",
  "RD_MATERIAL_DISPOSITION",
  "RD_EXPENSE_VOUCHER",
];

export const BATCH_STATUS = {
  RUNNING: { label: "处理中", variant: "info" },
  SUCCESS: { label: "成功", variant: "success" },
  PARTIAL: { label: "部分通过", variant: "warning" },
  FAILED: { label: "失败", variant: "danger" },
};

export const SOURCE_MODES = {
  MANUAL_IMPORT: "手动导入",
  ONLINE_PULL: "在线拉取",
  TEMPLATE_SAMPLE: "模板样例",
  RERUN: "整改重跑",
};

export const EMPTY_CONNECTOR = {
  connector_code: "",
  connector_name: "",
  connector_type: "KINGDEE_CLOUD",
  connection_mode: "OFFLINE",
  base_url: "",
  app_key: "",
  username: "",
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

export const EMPTY_SOURCE = { text: "", file: null };

export function payload(res) {
  return res?.formatted ?? res?.data?.data ?? res?.data ?? {};
}

export function errText(e) {
  const body = e?.response?.data;
  const v = body?.detail || body?.message;
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map((i) => i.msg || i.message).join("；");
  if (v && typeof v === "object") return v.message || JSON.stringify(v);
  return e?.message || "请求失败";
}

export function fillForm(template, source) {
  return Object.fromEntries(
    Object.entries(template).map(([k, fallback]) => [k, source[k] ?? fallback])
  );
}

export function batchSummary(batch) {
  return `批次 ${batch.batch_no}：通过 ${batch.cleaned_count}，拦截 ${batch.error_count}，重复跳过 ${batch.duplicate_count}`;
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function readFile(file, mode) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("文件读取失败"));
    reader[mode](file);
  });
}

export const readBlobText = (blob) => readFile(blob, "readAsText");

export async function readUpload(file) {
  if (file.size > MAX_FILE_SIZE) throw new Error("文件不能超过 10MB");
  const dataUrl = await readFile(file, "readAsDataURL");
  return { name: file.name, base64: String(dataUrl).split(",")[1] || "" };
}

export function hasSource(source) {
  return Boolean(source.file || source.text.trim());
}

export function sourceBody(source) {
  if (source.file) return { file_base64: source.file.base64 };
  return source.text.trim() ? { payload_text: source.text } : {};
}
