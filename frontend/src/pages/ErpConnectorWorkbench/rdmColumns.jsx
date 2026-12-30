import { Badge } from "../../components/ui";

const DISPOSITIONS = {
  CONSUME: "耗用", PROTOTYPE: "样机", RETURN: "退库", SCRAP: "报废",
  RESALE_OFFSET: "转售冲减", PENDING: "未处置",
};
const STAGES = { CAPITALIZE: "资本化", EXPENSE: "费用化" };

const yesNo = (v) => (v ? "是" : "否");
const num = (v) => (v == null || v === "" ? "-" : String(Number(v)));
const wrap = (text) => <span className="block max-w-md whitespace-normal">{text || "-"}</span>;
const pair = (code, name) => [...new Set([code, name].filter(Boolean))].join(" ") || "-";
const rd = (key, label, format = (v) => v) => ({
  key, label, render: (r) => format(r.rd?.[key]) || "-",
});
const PROJECT = { key: "project_code", label: "项目编码" };
const AMOUNT = { key: "amount", label: "金额" };

const COLUMNS = {
  RD_PROJECT: [
    PROJECT,
    rd("project_name", "项目名称"),
    { key: "document_date", label: "开始日期" },
    rd("end_date", "结束日期"),
    rd("tech_goal", "技术目标", wrap),
    rd("approval_status", "立项审批状态"),
    rd("capitalize_stage", "核算阶段", (v) => STAGES[v] || v),
  ],
  RD_TIMESHEET: [
    { key: "document_date", label: "日期" },
    { key: "employee", label: "员工", render: (r) => [r.rd?.employee_code, r.rd?.employee_name].filter(Boolean).join(" ") },
    PROJECT,
    { key: "quantity", label: "工时", render: (r) => num(r.quantity) },
    rd("attendance_hours", "考勤工时", num),
    { key: "approvers", label: "审批人", render: (r) => r.rd?.approvers?.join("、") || r.rd?.approver_name || "-" },
    rd("approval_status", "审批状态"),
    rd("attendance_diff_flag", "考勤差异", yesNo),
  ],
  RD_MATERIAL_DISPOSITION: [
    rd("pick_order_no", "ERP 领料单号"),
    { key: "document_date", label: "日期", render: (r) => `${r.document_date}${r.rd?.date_inferred ? "（推断）" : ""}` },
    PROJECT,
    { key: "material_code", label: "物料", render: (r) => pair(r.material_code, r.rd?.material_name) },
    AMOUNT,
    rd("disposition_type", "处置方式", (v) => DISPOSITIONS[v] || v),
    rd("disposition_open", "闭环", (v) => (v ? "未闭环" : "已闭环")),
    rd("offset_amount", "冲减金额"),
  ],
  RD_EXPENSE_VOUCHER: [
    { key: "accounting_period", label: "期间" },
    rd("voucher_no", "凭证号"),
    PROJECT,
    { key: "account_code", label: "费用科目", render: (r) => pair(r.account_code, r.account_name) },
    AMOUNT,
    rd("mixed_use_alert", "非研发混用", yesNo),
  ],
};

export const rdRecordColumns = (documentType) => COLUMNS[documentType] || [];

export const ALERT_COLUMNS = [
  { key: "alert_label", label: "红灯类型", render: (r) => <Badge variant={r.is_active ? "danger" : "secondary"}>{r.alert_label}</Badge> },
  { key: "document_date", label: "业务日期" },
  PROJECT,
  { key: "message", label: "说明", render: (r) => wrap(r.message) },
  { key: "amount_impact", label: "涉及金额" },
  {
    key: "state",
    label: "状态",
    render: (r) => `${r.is_active ? "待核查" : "已消除"}${r.is_sample ? "（样例）" : ""}`,
  },
];
