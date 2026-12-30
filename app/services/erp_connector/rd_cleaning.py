# -*- coding: utf-8 -*-
"""飞书 RDM 研发实体的清洗规则，错误码与通用流水线一致。"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple

from app.services.erp_connector import constants as c
from app.services.erp_connector.parsing import period_range

Row = Dict[str, Any]
Problem = Tuple[str, str, str]  # (错误码, 字段, 说明)

_REQUIRED = {
    c.DOC_RD_PROJECT: (("project_code", "项目编码"), ("project_name", "项目名称")),
    c.DOC_RD_TIMESHEET: (("employee_code", "员工"), ("project_code", "项目编码")),
    c.DOC_RD_MATERIAL_DISPOSITION: (
        ("pick_order_no", "ERP 领料单号"), ("project_code", "项目编码"), ("material_code", "物料"),
    ),
    c.DOC_RD_EXPENSE_VOUCHER: (("voucher_no", "凭证号"), ("account_code", "费用科目")),
}
_DATE_LABELS = {
    c.DOC_RD_PROJECT: "开始日期", c.DOC_RD_TIMESHEET: "日期",
    c.DOC_RD_MATERIAL_DISPOSITION: "领料日期", c.DOC_RD_EXPENSE_VOUCHER: "期间",
}
_LIMITS = {
    "document_no": 100, "line_no": 64, "entity_code": 100, "account_code": 100,
    "project_code": 100, "material_code": 100, "currency": 10, "employee_code": 100,
    "pick_order_no": 100, "voucher_no": 100,
}
# 无行号时的行维度；带记录 ID 的行按 ID 唯一
_LINE_FIELDS = {
    c.DOC_RD_TIMESHEET: ("employee_code", "document_date", "project_code", "summary"),
    c.DOC_RD_MATERIAL_DISPOSITION: (
        "pick_order_no", "project_code", "material_code", "disposition_type", "summary",
    ),
    c.DOC_RD_EXPENSE_VOUCHER: ("line_period", "project_code", "account_code", "direction", "summary"),
}
_MAX_HOURS = Decimal("24")


def _missing(field: str, message: str) -> Problem:
    return c.ERR_MISSING_REQUIRED_FIELD, field, message


def _invalid(field: str, message: str) -> Problem:
    return c.ERR_INVALID_AMOUNT, field, message


def assign_rd_line_numbers(document_type: str, rows: list) -> None:
    fields = _LINE_FIELDS.get(document_type)
    if not fields:
        return
    seen: Counter = Counter()
    for row in rows:
        if row.get("line_no") or row.get("has_record_id"):
            continue
        day = row.get("document_date")
        row["line_period"] = day.strftime("%Y-%m") if day else ""
        key = json.dumps([str(row.get(f) or "") for f in fields], ensure_ascii=False)
        line = "auto-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        if document_type != c.DOC_RD_TIMESHEET:
            # 同一凭证/领料单内维度相同的多行按出现次序区分，避免静默丢行
            seen[(row["document_no"], line)] += 1
            nth = seen[(row["document_no"], line)]
            line = line if nth == 1 else f"{line}-{nth}"
        row["line_no"] = line


def infer_material_date(document_type: str, row: Row, declared_period: Optional[str]) -> None:
    """领料处置导出可能不带日期：取声明期末或导入当日，并留下推断标记。"""
    if document_type != c.DOC_RD_MATERIAL_DISPOSITION or row.get("document_date"):
        return
    if row.get("raw_document_date") or row.get("raw_accounting_period"):
        return
    row["document_date"] = period_range(declared_period)[1] if declared_period else date.today()
    row["date_inferred"] = True


def check_rd_required(document_type: str, row: Row) -> Optional[Problem]:
    for name, label in _REQUIRED[document_type]:
        if not row.get(name):
            return _missing(name, f"缺少{label}")
    if row.get("raw_accounting_period") and not row.get("accounting_period"):
        return (c.ERR_CROSS_PERIOD_ANOMALY, "accounting_period",
                f"期间无法识别: {row['raw_accounting_period']}")
    if not row.get("document_date"):
        raw, label = row.get("raw_document_date"), _DATE_LABELS[document_type]
        return _missing("document_date", f"{label}无效: {raw}" if raw else f"缺少{label}")
    if row.get("invalid_end_date"):
        return _missing("end_date", f"结束日期无效: {row['invalid_end_date']}")
    if row.get("end_date") and row["end_date"] < row["document_date"]:
        return _missing("end_date", "结束日期早于开始日期")
    if document_type == c.DOC_RD_MATERIAL_DISPOSITION and not row.get("disposition_type"):
        return _missing(
            "disposition_type",
            f"处置方式无效: {row.get('raw_disposition_type')}（应为耗用/样机/退库/报废/转售冲减）",
        )
    for name, limit in _LIMITS.items():
        if len(row.get(name) or "") > limit:
            return _missing(name, f"{name} 超过 {limit} 个字符，不是有效编码")
    return None


def _check_hours(row: Row) -> Optional[Problem]:
    hours, attendance = row.get("quantity"), row.get("attendance_hours")
    if hours is None:
        return _missing("hours", "缺少工时")
    if not 0 < hours <= _MAX_HOURS:
        return _invalid("hours", "工时应大于 0 且不超过 24 小时")
    if attendance is not None and not 0 <= attendance <= _MAX_HOURS:
        return _invalid("attendance_hours", "考勤工时应在 0 到 24 小时之间")
    return None


def check_rd_amount(document_type: str, row: Row) -> Optional[Problem]:
    if row.get("invalid_amount_field"):
        return _invalid(row["invalid_amount_field"], "数值无法解析或超出有效范围")
    if row.get("invalid_quantity"):
        return _invalid("quantity", "数量无法解析或超出有效范围")
    if document_type == c.DOC_RD_PROJECT:
        return None
    if document_type == c.DOC_RD_TIMESHEET:
        return _check_hours(row)
    if row.get("debit_amount") and row.get("credit_amount"):
        return _invalid("credit_amount", "同一分录借方和贷方不能同时有金额")
    amount = row.get("amount")
    if amount is None:
        return _missing("amount", "缺少金额")
    if amount == 0:
        return _invalid("amount", "金额为 0")
    if amount < 0 and document_type == c.DOC_RD_MATERIAL_DISPOSITION:
        return _invalid("amount", "领料金额不能为负数，冲减请填写冲减金额")
    return None
