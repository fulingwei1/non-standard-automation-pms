# -*- coding: utf-8 -*-
"""把厂商字段行归一为标准字段行，并保留解析失败信息供逐行拦截。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from app.services.erp_connector.constants import (
    DOC_INVENTORY_MOVEMENT,
    DOC_RD_EXPENSE_VOUCHER,
    DOC_RD_MATERIAL_DISPOSITION,
    DOC_RD_PROJECT,
    DOC_RD_TIMESHEET,
    DOC_SALES_INVOICE,
    MAP_CUSTOMER,
    MAP_SUPPLIER,
    RD_DISPOSITION_CONSUME,
    RD_DISPOSITION_LABELS,
    RD_DISPOSITION_PROTOTYPE,
    RD_DISPOSITION_RESALE_OFFSET,
    RD_DISPOSITION_RETURN,
    RD_DISPOSITION_SCRAP,
    RD_DOCUMENT_TYPES,
)
from app.services.erp_connector.parsing import (
    is_blank,
    parse_date,
    parse_decimal,
    parse_flag,
    parse_period,
    to_text,
)

Aliases = Mapping[str, Sequence[str]]

_TEXT_FIELDS = (
    "document_no", "line_no", "entity_code", "entity_name", "account_code",
    "account_name", "project_code", "material_code", "summary",
)
_AMOUNT_FIELDS = ("amount", "debit_amount", "credit_amount")
_DIRECTIONS = {
    "RECEIPT": "RECEIPT", "收款": "RECEIPT", "收": "RECEIPT", "收入": "RECEIPT",
    "PAYMENT": "PAYMENT", "付款": "PAYMENT", "付": "PAYMENT", "支出": "PAYMENT",
    "IN": "IN", "入库": "IN", "入": "IN",
    "OUT": "OUT", "出库": "OUT", "出": "OUT", "领料": "OUT",
}
_CURRENCIES = {"PRE001": "CNY", "RMB": "CNY", "人民币": "CNY", "C001": "CNY"}
_DISPOSITION_ALIASES = {
    "CONSUME": RD_DISPOSITION_CONSUME, "耗用": RD_DISPOSITION_CONSUME, "消耗": RD_DISPOSITION_CONSUME,
    "PROTOTYPE": RD_DISPOSITION_PROTOTYPE, "样机": RD_DISPOSITION_PROTOTYPE,
    "RETURN": RD_DISPOSITION_RETURN, "退库": RD_DISPOSITION_RETURN,
    "SCRAP": RD_DISPOSITION_SCRAP, "报废": RD_DISPOSITION_SCRAP,
    "RESALE_OFFSET": RD_DISPOSITION_RESALE_OFFSET, "转售冲减": RD_DISPOSITION_RESALE_OFFSET,
    "转售": RD_DISPOSITION_RESALE_OFFSET, "冲减": RD_DISPOSITION_RESALE_OFFSET,
}
_RD_EXTRA_TEXT = (
    "employee_code", "employee_name", "approver_code", "approver_name",
    "approval_status", "project_name", "tech_goal", "capitalize_stage",
    "pick_order_no",
)


def _present(value: Any) -> bool:
    return not is_blank(value) and not isinstance(value, (dict, list))


def pick_fields(row: Dict[str, Any], *alias_maps: Aliases) -> Dict[str, Any]:
    """按别名优先级取值（大小写不敏感）。"""
    lowered = {str(k).strip().lower(): v for k, v in row.items() if _present(v)}
    picked: Dict[str, Any] = {}
    for aliases in alias_maps:
        for field, names in aliases.items():
            if field in picked:
                continue
            for name in names:
                value = lowered.get(name.lower())
                if value is not None:
                    picked[field] = value
                    break
    return picked


def _counterparty(
    document_type: str, f: Dict[str, Any], direction: Optional[str]
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """返回 (往来方类型, 编码, 名称)。"""
    for prefix, kind in (("customer", MAP_CUSTOMER), ("supplier", MAP_SUPPLIER)):
        code, name = to_text(f.get(f"{prefix}_code")), to_text(f.get(f"{prefix}_name"))
        if code or name:
            return kind, code, name
    code, name = to_text(f.get("counterparty_code")), to_text(f.get("counterparty_name"))
    if not (code or name):
        return None, None, None
    is_supplier = document_type != DOC_SALES_INVOICE and (
        direction == "PAYMENT" or (document_type == DOC_INVENTORY_MOVEMENT and direction != "OUT")
    )
    return (MAP_SUPPLIER if is_supplier else MAP_CUSTOMER), code, name


def _amounts(f: Dict[str, Any]) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    invalid = None
    present = False
    for field in _AMOUNT_FIELDS:
        raw = f.get(field)
        values[field] = parse_decimal(raw)
        if raw is not None:
            present = True
            if values[field] is None and invalid is None:
                invalid = field
    values["amount_present"] = present
    values["invalid_amount_field"] = invalid
    return values


def _resolve_amount(values: Dict[str, Any]) -> Tuple[Optional[Decimal], Optional[str]]:
    """借贷分列时取非零一侧作为金额，并记录借贷方向。"""
    debit, credit = values["debit_amount"], values["credit_amount"]
    if debit:
        return debit, "DEBIT"
    if credit:
        return credit, "CREDIT"
    if values["amount"] is not None:
        return values["amount"], None
    if debit is not None or credit is not None:
        return Decimal("0.00"), None
    return None, None


def _disposition(value: Any) -> Optional[str]:
    text = (to_text(value) or "").strip()
    if not text:
        return None
    return _DISPOSITION_ALIASES.get(text.upper()) or _DISPOSITION_ALIASES.get(text)


def _rd_extras(document_type: str, f: Dict[str, Any]) -> Dict[str, Any]:
    """研发实体扩展字段（写入 normalized_json，供合规与底稿使用）。"""
    if document_type not in RD_DOCUMENT_TYPES:
        return {}
    extras: Dict[str, Any] = {name: to_text(f.get(name)) for name in _RD_EXTRA_TEXT}
    extras["start_date"] = parse_date(f.get("start_date"))
    extras["end_date"] = parse_date(f.get("end_date"))
    extras["raw_start_date"] = to_text(f.get("start_date"))
    extras["raw_end_date"] = to_text(f.get("end_date"))
    attendance = parse_decimal(f.get("attendance_hours"), places=4)
    extras["attendance_hours"] = attendance
    extras["invalid_attendance_hours"] = (
        f.get("attendance_hours") is not None and attendance is None
    )
    extras["attendance_diff_flag"] = parse_flag(f.get("attendance_diff_flag"))
    extras["mixed_use_alert"] = parse_flag(f.get("mixed_use_alert"))
    offset = parse_decimal(f.get("offset_amount"))
    extras["offset_amount"] = offset
    extras["invalid_offset_amount"] = f.get("offset_amount") is not None and offset is None
    disposition = _disposition(f.get("disposition_type"))
    extras["disposition_type"] = disposition
    extras["disposition_label"] = RD_DISPOSITION_LABELS.get(disposition or "", disposition)
    extras["raw_disposition_type"] = to_text(f.get("disposition_type"))
    return extras


def _rd_document_defaults(document_type: str, f: Dict[str, Any], row: Dict[str, Any]) -> None:
    """研发单据缺省单据号 / 金额 / 主体的归一兜底。"""
    if document_type == DOC_RD_PROJECT:
        if not row.get("document_no") and row.get("project_code"):
            row["document_no"] = row["project_code"]
        if row.get("document_date") is None and row.get("start_date"):
            row["document_date"] = row["start_date"]
            row["raw_document_date"] = row.get("raw_start_date")
        if not row.get("amount_present"):
            row["amount"] = Decimal("0.00")
            row["amount_present"] = True
        if not row.get("summary") and row.get("tech_goal"):
            row["summary"] = row["tech_goal"]
    elif document_type == DOC_RD_TIMESHEET:
        hours = row.get("quantity")
        if hours is None:
            hours = parse_decimal(f.get("hours"), places=4)
            row["quantity"] = hours
            row["invalid_quantity"] = f.get("hours") is not None and hours is None
        if not row.get("document_no"):
            parts = [
                row.get("employee_code") or "",
                (row.get("document_date").isoformat() if row.get("document_date") else ""),
                row.get("project_code") or "",
            ]
            if any(parts):
                row["document_no"] = "|".join(parts)
        if not row.get("amount_present") and hours is not None:
            row["amount"] = hours.quantize(Decimal("0.01"))
            row["amount_present"] = True
    elif document_type == DOC_RD_MATERIAL_DISPOSITION:
        if not row.get("document_no") and row.get("pick_order_no"):
            row["document_no"] = row["pick_order_no"]
        if not row.get("direction"):
            row["direction"] = "OUT"
    elif document_type == DOC_RD_EXPENSE_VOUCHER:
        if not row.get("document_no") and to_text(f.get("voucher_no")):
            row["document_no"] = to_text(f.get("voucher_no")) or ""


def normalize(document_type: str, f: Dict[str, Any], raw: Dict[str, Any]) -> Dict[str, Any]:
    row: Dict[str, Any] = {field: to_text(f.get(field)) for field in _TEXT_FIELDS}
    row["document_no"] = row["document_no"] or ""
    row.update(_amounts(f))
    amount, side = _resolve_amount(row)
    direction = _DIRECTIONS.get((to_text(f.get("direction")) or "").upper())
    kind, code, name = _counterparty(document_type, f, direction)
    currency = (to_text(f.get("currency")) or "CNY").upper()
    quantity = parse_decimal(f.get("quantity"), places=4)
    if quantity is None and f.get("hours") is not None:
        quantity = parse_decimal(f.get("hours"), places=4)
    row.update(
        amount=amount,
        direction=side or direction,
        counterparty_type=kind,
        counterparty_code=code,
        counterparty_name=name,
        currency=_CURRENCIES.get(currency, currency),
        document_date=parse_date(f.get("document_date")),
        raw_document_date=to_text(f.get("document_date")),
        accounting_period=parse_period(f.get("accounting_period")),
        raw_accounting_period=to_text(f.get("accounting_period")),
        quantity=quantity,
        invalid_quantity=(
            (f.get("quantity") is not None or f.get("hours") is not None) and quantity is None
        ),
        is_reversal=parse_flag(f.get("is_reversal")),
        raw=raw,
    )
    row.update(_rd_extras(document_type, f))
    _rd_document_defaults(document_type, f, row)
    return row
