# -*- coding: utf-8 -*-
"""飞书 RDM 四类研发实体的字段别名与取值口径。"""

from typing import Dict, Tuple

from app.services.erp_connector import constants as c

AliasMap = Dict[str, Tuple[str, ...]]

_COMMON: AliasMap = {
    "project_code": ("rd_project_code", "project_no", "项目编码", "研发项目编码", "项目编号", "研发项目编号", "核算项目"),
    "entity_code": ("org_code", "主体编码", "组织编码"),
    "entity_name": ("org_name", "主体名称", "组织名称"),
    "summary": ("remark", "摘要", "备注"),
}
_RECORD_ID = ("document_no", "record_id", "id", "记录ID", "单据号")
_LINE_NO = ("行号", "明细行号", "分录号", "分录行号")
_APPROVAL = ("status", "审批状态", "立项审批状态", "立项状态")
_PERIOD = ("period", "期间", "会计期间", "所属期间")
_AMOUNT = ("金额",)

_BY_DOCUMENT: Dict[str, AliasMap] = {
    c.DOC_RD_PROJECT: {
        "project_name": ("rd_project_name", "name", "项目名称", "研发项目名称", "名称"),
        "start_date": ("begin_date", "document_date", "开始日期", "起始日期", "立项日期", "项目开始日期"),
        "end_date": ("finish_date", "结束日期", "截止日期", "终止日期", "项目结束日期"),
        "tech_goal": ("technical_goal", "technical_objective", "goal", "技术目标", "研发目标"),
        "approval_status": _APPROVAL,
        "capitalize_stage": ("accounting_stage", "stage", "资本化/费用化阶段", "资本化费用化阶段", "资本化或费用化", "核算阶段", "阶段"),
    },
    c.DOC_RD_TIMESHEET: {
        "document_no": ("timesheet_id", *_RECORD_ID, "工时单号"),
        "line_no": _LINE_NO,
        "document_date": ("work_date", "date", "日期", "工时日期", "工作日期", "填报日期"),
        "employee_code": ("employee_no", "employee_id", "user_id", "employee", "员工编码", "员工工号", "工号", "员工", "人员"),
        "employee_name": ("user_name", "员工姓名", "姓名", "人员姓名"),
        "hours": ("work_hours", "quantity", "工时", "工时数", "工时(小时)", "工时（小时）", "研发工时"),
        "approver": ("approvers", "approver_code", "approver_id", "审批人", "审批人编码", "审批人工号"),
        "approver_name": ("审批人姓名",),
        "approval_status": _APPROVAL,
        "attendance_hours": ("考勤工时", "考勤时长", "出勤工时", "出勤小时", "考勤小时"),
        "attendance_diff_flag": ("attendance_diff", "考勤比对差异标记", "考勤差异标记", "考勤差异", "考勤比对差异"),
    },
    c.DOC_RD_MATERIAL_DISPOSITION: {
        "document_no": ("disposition_id", *_RECORD_ID),
        "line_no": _LINE_NO,
        "pick_order_no": ("erp_pick_no", "requisition_no", "issue_no", "ERP领料单号", "ERP 领料单号", "领料单号", "出库单号"),
        "document_date": ("pick_date", "issue_date", "disposition_date", "date", "领料日期", "处置日期", "日期", "单据日期"),
        "accounting_period": _PERIOD,
        "material_code": ("material", "物料编码", "物料编号", "物料代码", "物料"),
        "material_name": ("物料名称",),
        "quantity": ("数量", "领料数量"),
        "amount": ("领料金额", "处置金额", *_AMOUNT),
        "disposition_type": ("disposition", "disposal_type", "处置方式", "处置类型", "处置去向"),
        "disposition_status": ("closure_status", "status", "处置状态", "闭环状态"),
        "offset_amount": ("deduction_amount", "冲减金额", "冲减研发费用金额"),
        "resold": ("is_resold", "是否转售", "样机是否转售"),
        "currency": ("币种",),
    },
    c.DOC_RD_EXPENSE_VOUCHER: {
        "document_no": ("expense_id", *_RECORD_ID),
        "line_no": _LINE_NO,
        "voucher_no": ("voucher_number", "凭证号", "凭证编号", "凭证字号"),
        "accounting_period": _PERIOD,
        "document_date": ("voucher_date", "date", "凭证日期", "记账日期", "日期", "单据日期"),
        "account_code": ("expense_account", "subject_code", "费用科目", "科目编码", "科目代码", "费用科目编码", "会计科目"),
        "account_name": ("subject_name", "费用科目名称", "科目名称"),
        "amount": ("费用金额", "归集金额", *_AMOUNT),
        "debit_amount": ("debit", "借方", "借方金额"),
        "credit_amount": ("credit", "贷方", "贷方金额"),
        "mixed_use_alert": ("is_mixed_use", "has_mixed_use", "是否含非研发混用告警", "非研发混用告警", "含非研发混用", "混用告警"),
        "is_reversal": ("红字", "是否红字", "冲销"),
        "currency": ("币种", "币别"),
    },
}


def _with_self(aliases: AliasMap) -> AliasMap:
    return {field: (field, *names) for field, names in aliases.items()}


RDM_ALIASES: Dict[str, AliasMap] = {
    doc: _with_self({**_COMMON, **aliases}) for doc, aliases in _BY_DOCUMENT.items()
}
# 仅作为兜底的泛化列名，排在更具体的列之后
RDM_FALLBACK_ALIASES: AliasMap = {"project_code": ("project", "项目", "研发项目")}

# 写入 normalized_json 的研发扩展字段
RD_EXTRA_FIELDS = (
    "project_name", "start_date", "end_date", "tech_goal", "approval_status", "capitalize_stage",
    "employee_code", "employee_name", "approvers", "approver_name", "attendance_hours",
    "attendance_diff_flag", "pick_order_no", "material_name", "disposition_type",
    "disposition_status", "disposition_open", "offset_amount", "resold", "date_inferred",
    "voucher_no", "mixed_use_alert",
)


def _table(mapping: Dict[str, str]) -> Dict[str, str]:
    return {alias.upper(): code for code, names in mapping.items() for alias in (code, *names.split())}


DISPOSITION_VALUES = _table({
    c.RD_DISPOSITION_CONSUME: "耗用 消耗 研发耗用 研发消耗 领用消耗 CONSUMED CONSUMPTION",
    c.RD_DISPOSITION_PROTOTYPE: "样机 转样机 形成样机 研发样机 SAMPLE",
    c.RD_DISPOSITION_RETURN: "退库 退料 退回 RETURNED RETURN_STOCK",
    c.RD_DISPOSITION_SCRAP: "报废 SCRAPPED",
    c.RD_DISPOSITION_RESALE_OFFSET: "转售冲减 转售 样机转售 销售冲减 出售 RESALE RESOLD SALE",
    c.RD_DISPOSITION_PENDING: "未处置 待处置 未闭环 待闭环 无 NONE OPEN UNDISPOSED -",
})

STAGE_VALUES = _table({
    "CAPITALIZE": "资本化 开发阶段 资本化阶段 CAPITALIZED CAPITALIZATION DEVELOPMENT",
    "EXPENSE": "费用化 研究阶段 费用化阶段 EXPENSED RESEARCH",
})

FALSE_FLAGS = frozenset((
    "0", "false", "n", "no", "否", "无", "正常", "一致", "通过", "无差异", "无告警", "无异常",
    "-", "--", "none", "null", "normal", "ok", "pass", "match", "matched", "consistent",
))

# 审批状态按关键词判定；未识别或未提供时视为有效
_UNAPPROVED_WORDS = (
    "草稿", "待", "审批中", "审核中", "评审中", "流程中", "驳回", "拒绝", "未通过", "不通过",
    "未审批", "未提交", "撤回", "撤销", "作废", "取消", "退回",
    "DRAFT", "PENDING", "SUBMITTED", "IN_REVIEW", "REVIEWING", "APPROVING", "IN_APPROVAL",
    "REJECT", "DENIED", "CANCEL", "WITHDRAW", "REVOKED", "UNAPPROVED", "NOT_APPROVED",
)
_REJECTED_WORDS = (
    "驳回", "拒绝", "未通过", "不通过", "撤回", "撤销", "作废", "取消", "退回",
    "REJECT", "DENIED", "CANCEL", "WITHDRAW", "REVOKED",
)
_OPEN_WORDS = (
    "未", "待", "进行中", "处理中", "处置中", "审批中", "部分", "草稿",
    "OPEN", "PENDING", "PARTIAL", "IN_PROGRESS", "PROCESSING", "DRAFT", "UNCLOSED", "TODO",
)


def _has(value: str, words: Tuple[str, ...]) -> bool:
    text = (value or "").upper()
    return any(word in text for word in words)


def is_unapproved(status: str) -> bool:
    return _has(status, _UNAPPROVED_WORDS)


def is_rejected(status: str) -> bool:
    return _has(status, _REJECTED_WORDS)


def is_open_status(status: str) -> bool:
    return _has(status, _OPEN_WORDS)
