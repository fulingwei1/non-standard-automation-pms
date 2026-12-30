# -*- coding: utf-8 -*-
"""标准字段别名：通用中英文列名 + 现有财务凭证导出 / 期末结账导出列名。"""

from typing import Dict, Tuple

from app.services.finance_voucher_export.exporters import HEADERS

# 与 finance_voucher_export.exporters._flatten_rows 的列顺序一一对应
_EXPORT_COLUMNS = (
    "document_no",
    "document_date",
    "summary",
    "account_code",
    "account_name",
    "debit_amount",
    "credit_amount",
    "project_code",
    None,  # 部门
    "customer_name",
    "supplier_name",
)

_COMMON_ALIASES: Dict[str, Tuple[str, ...]] = {
    "document_no": ("单据号", "单号", "单据编号", "发票号", "发票号码", "回单号", "外部编号", "凭证号", "领料单号"),
    "line_no": ("行号", "分录号", "分录行号"),
    "document_date": ("单据日期", "日期", "业务日期", "开票日期", "交易日期", "回单日", "工时日期", "立项日期"),
    "accounting_period": ("会计期间", "期间"),
    "entity_code": ("主体编码", "组织编码", "账簿编码", "核算组织"),
    "entity_name": ("主体名称", "组织名称", "账簿名称"),
    "customer_code": ("客户编码",),
    "customer_name": ("客户名称",),
    "supplier_code": ("供应商编码",),
    "supplier_name": ("供应商名称",),
    "counterparty_code": ("往来方编码", "对方编码"),
    "counterparty_name": ("往来方名称", "对方名称", "对方户名", "付款方"),
    "account_code": ("科目编码", "科目代码", "费用科目"),
    "account_name": ("科目名称", "费用科目名称"),
    "project_code": ("项目编码", "研发项目编码"),
    "material_code": ("物料编码",),
    "currency": ("币种", "币别"),
    "direction": ("方向", "收付方向", "出入库方向"),
    "amount": ("金额", "价税合计", "交易金额", "费用金额", "领料金额"),
    "debit_amount": ("借方", "借方金额"),
    "credit_amount": ("贷方", "贷方金额"),
    "quantity": ("数量", "工时", "工时小时", "hours"),
    "summary": ("摘要", "备注", "技术目标"),
    "is_reversal": ("红字", "是否红字", "冲销"),
    "employee_code": ("员工编码", "工号"),
    "employee_name": ("员工姓名",),
    "approver_code": ("审批人编码", "审批人"),
    "approver_name": ("审批人姓名",),
    "approval_status": ("审批状态", "立项审批状态"),
    "attendance_hours": ("考勤工时", "出勤小时"),
    "attendance_diff_flag": ("考勤差异标记",),
    "disposition_type": ("处置方式", "处置类型"),
    "offset_amount": ("冲减金额",),
    "pick_order_no": ("ERP领料单号", "领料单号"),
    "project_name": ("项目名称",),
    "tech_goal": ("技术目标",),
    "capitalize_stage": ("资本化费用化阶段", "费用化阶段"),
    "start_date": ("开始日期", "立项开始日"),
    "end_date": ("结束日期", "立项结束日"),
    "mixed_use_alert": ("非研发混用告警", "含非研发混用"),
    "hours": ("工时", "工时小时"),
}

STANDARD_FIELDS = tuple(_COMMON_ALIASES)


def _build_common_aliases() -> Dict[str, Tuple[str, ...]]:
    merged = {field: [field, *names] for field, names in _COMMON_ALIASES.items()}
    for headers in HEADERS.values():
        for field, header in zip(_EXPORT_COLUMNS, headers):
            if field and header not in merged[field]:
                merged[field].append(header)
    return {field: tuple(names) for field, names in merged.items()}


COMMON_ALIASES = _build_common_aliases()
