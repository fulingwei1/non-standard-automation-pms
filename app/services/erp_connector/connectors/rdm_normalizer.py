# -*- coding: utf-8 -*-
"""飞书 RDM 行标准化：在通用标准化结果上补充研发扩展字段。"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.services.erp_connector import constants as c
from app.services.erp_connector.connectors.fields import COMMON_ALIASES
from app.services.erp_connector.connectors.normalizer import normalize, pick_fields
from app.services.erp_connector.connectors.rdm_fields import (
    DISPOSITION_VALUES,
    FALSE_FLAGS,
    RDM_ALIASES,
    RDM_FALLBACK_ALIASES,
    STAGE_VALUES,
    is_open_status,
)
from app.services.erp_connector.parsing import (
    is_blank,
    parse_date,
    parse_decimal,
    parse_flag,
    parse_period,
    period_range,
    to_text,
)

Row = Dict[str, Any]
ZERO = Decimal("0.00")
_CST = timezone(timedelta(hours=8))
_OBJECT_KEYS = ("text", "name", "code", "value", "id")
_DATE_FIELDS = ("document_date", "start_date", "end_date")
_SPLIT = re.compile(r"[,，;；、|/→>]+")
# 这些通用字段由研发口径单独处理
_OWN_FIELDS = ("document_no", "line_no", "document_date", "accounting_period", "amount",
               "debit_amount", "credit_amount", "quantity", "direction", "is_reversal")


def _scalar(value: Any) -> Any:
    """把飞书多维表格的人员/文本/单选结构压平成标量。"""
    if isinstance(value, dict):
        return next((_scalar(value[k]) for k in _OBJECT_KEYS if not is_blank(value.get(k))), None)
    if isinstance(value, (list, tuple)):
        parts = [p for p in (_scalar(v) for v in value) if not is_blank(p)]
        if len(parts) == 1:
            return parts[0]
        joiner = "" if all(isinstance(v, dict) and "text" in v for v in value) else ","
        return joiner.join(str(p) for p in parts) or None
    return value


def flatten_row(row: Row) -> Row:
    fields = row.get("fields")
    if isinstance(fields, dict):
        row = {**{k: v for k, v in row.items() if k != "fields"}, **fields}
    return {k: _scalar(v) for k, v in row.items()}


def _date(value: Any) -> Optional[date]:
    """兼容飞书毫秒/秒级时间戳。"""
    text = to_text(value) or ""
    if text.isascii() and text.isdigit() and len(text) in (10, 13):
        seconds = int(text) / (1000 if len(text) == 13 else 1)
        return parse_date(datetime.fromtimestamp(seconds, _CST).date().isoformat())
    return parse_date(value)


def _flag(value: Any) -> bool:
    """差异/告警标记：布尔、数值差异或文字说明均视为命中。"""
    text = (to_text(value) or "").lower()
    if not text or text in FALSE_FLAGS:
        return False
    number = parse_decimal(text, places=4)
    return number != 0 if number is not None else True


def _number(row: Row, f: Row, name: str, places: int = 2) -> Optional[Decimal]:
    value = parse_decimal(f.get(name), places=places)
    if f.get(name) is not None and value is None:
        row["invalid_amount_field"] = row.get("invalid_amount_field") or name
    return value


def _approvers(value: Any) -> List[str]:
    return [p.strip()[:100] for p in _SPLIT.split(to_text(value) or "") if p.strip()][:10]


def _project(row: Row, f: Row) -> None:
    start, end = _date(f.get("start_date")), _date(f.get("end_date"))
    stage = to_text(f.get("capitalize_stage"))
    row.update(
        document_no=row["project_code"] or "", document_date=start,
        raw_document_date=to_text(f.get("start_date")), start_date=start, end_date=end,
        invalid_end_date=to_text(f.get("end_date")) if end is None else None,
        project_name=(to_text(f.get("project_name")) or "")[:200] or None,
        tech_goal=(to_text(f.get("tech_goal")) or "")[:2000] or None,
        capitalize_stage=STAGE_VALUES.get((stage or "").upper(), (stage or "")[:50] or None),
        amount=ZERO, amount_present=True,
    )


def _timesheet(row: Row, f: Row) -> None:
    name = (to_text(f.get("employee_name")) or "")[:100] or None
    code = to_text(f.get("employee_code")) or name
    hours = _number(row, f, "hours", places=2)
    if not row["document_no"] and code and row["document_date"]:
        row["document_no"] = f"{code}@{row['document_date'].isoformat()}"
    row.update(
        employee_code=code, employee_name=name, quantity=hours,
        approvers=_approvers(f.get("approver")),
        approver_name=(to_text(f.get("approver_name")) or "")[:200] or None,
        attendance_hours=_number(row, f, "attendance_hours"),
        attendance_diff_flag=_flag(f.get("attendance_diff_flag")),
        amount=ZERO, amount_present=True,
    )


def _material(row: Row, f: Row) -> None:
    pick = to_text(f.get("pick_order_no")) or row["document_no"] or None
    name = (to_text(f.get("material_name")) or "")[:200] or None
    raw = to_text(f.get("disposition_type"))
    kind = DISPOSITION_VALUES.get(raw.upper()) if raw else c.RD_DISPOSITION_PENDING
    status = (to_text(f.get("disposition_status")) or "")[:50] or None
    offset = _number(row, f, "offset_amount")
    row.update(
        pick_order_no=pick, document_no=row["document_no"] or pick or "",
        material_code=row["material_code"] or name, material_name=name,
        disposition_type=kind, raw_disposition_type=raw, disposition_status=status,
        disposition_open=kind == c.RD_DISPOSITION_PENDING or is_open_status(status or ""),
        # 冲减金额统一按正数保存
        offset_amount=abs(offset) if offset is not None else ZERO,
        resold=kind == c.RD_DISPOSITION_RESALE_OFFSET or _flag(f.get("resold")),
        direction="OUT",
    )


def _expense(row: Row, f: Row) -> None:
    voucher = to_text(f.get("voucher_no")) or row["document_no"] or None
    amount = row["amount"]
    if amount is not None:
        # 研发费用按净额保存：贷方与红字冲销记为负数
        if row["direction"] == "CREDIT":
            amount = -amount
        elif row["is_reversal"]:
            amount = -abs(amount)
    row.update(
        voucher_no=voucher, document_no=row["document_no"] or voucher or "",
        account_code=row["account_code"] or (row["account_name"] or "")[:100] or None,
        amount=amount, mixed_use_alert=_flag(f.get("mixed_use_alert")),
    )


_HANDLERS = {
    c.DOC_RD_PROJECT: _project,
    c.DOC_RD_TIMESHEET: _timesheet,
    c.DOC_RD_MATERIAL_DISPOSITION: _material,
    c.DOC_RD_EXPENSE_VOUCHER: _expense,
}


def _common_fields(f: Row) -> Row:
    common = dict(f)
    for name in _DATE_FIELDS:
        if name in common:
            common[name] = _date(common[name]) or common[name]
    period = common.get("accounting_period")
    if period is not None and not parse_period(period):
        day = _date(period)
        if day:
            common["accounting_period"] = day.strftime("%Y-%m")
    return common


def normalize_rdm(document_type: str, raw: Row) -> Row:
    flat = flatten_row(raw)
    f = pick_fields(flat, RDM_ALIASES[document_type], RDM_FALLBACK_ALIASES)
    shared = {k: v for k, v in COMMON_ALIASES.items() if k not in _OWN_FIELDS}
    if document_type == c.DOC_RD_PROJECT:
        shared = {k: shared[k] for k in ("entity_code", "entity_name", "project_code", "summary")}
    f = {**pick_fields(flat, shared), **_common_fields(f)}
    # 保存压平后的原始行，整改 CSV 才能逐列修改后回传
    row = normalize(document_type, f, flat)
    row["is_reversal"] = parse_flag(f.get("is_reversal"))
    row["approval_status"] = (to_text(f.get("approval_status")) or "")[:50] or None
    row["has_record_id"] = bool(row["document_no"])
    _HANDLERS[document_type](row, f)
    if row["document_date"] is None and not row["raw_document_date"] and row["accounting_period"]:
        # 只给出期间时记在期末
        row["document_date"] = period_range(row["accounting_period"])[1]
    return row
