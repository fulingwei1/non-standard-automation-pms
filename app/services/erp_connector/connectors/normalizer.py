# -*- coding: utf-8 -*-
"""把厂商字段行归一为标准字段行，并保留解析失败信息供逐行拦截。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from app.services.erp_connector.constants import (
    DOC_INVENTORY_MOVEMENT,
    DOC_SALES_INVOICE,
    MAP_CUSTOMER,
    MAP_SUPPLIER,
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


def normalize(document_type: str, f: Dict[str, Any], raw: Dict[str, Any]) -> Dict[str, Any]:
    row: Dict[str, Any] = {field: to_text(f.get(field)) for field in _TEXT_FIELDS}
    row["document_no"] = row["document_no"] or ""
    row.update(_amounts(f))
    amount, side = _resolve_amount(row)
    direction = _DIRECTIONS.get((to_text(f.get("direction")) or "").upper())
    kind, code, name = _counterparty(document_type, f, direction)
    currency = (to_text(f.get("currency")) or "CNY").upper()
    quantity = parse_decimal(f.get("quantity"), places=4)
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
        invalid_quantity=f.get("quantity") is not None and quantity is None,
        is_reversal=parse_flag(f.get("is_reversal")),
        raw=raw,
    )
    return row
