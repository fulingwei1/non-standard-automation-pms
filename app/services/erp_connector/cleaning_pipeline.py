# -*- coding: utf-8 -*-
"""确定性清洗校验与脏数据拦截。规则按固定顺序执行，命中首个错误即拦截。"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from app.services.erp_connector import constants as c
from app.services.erp_connector.parsing import period_of, period_range
from app.services.erp_connector.rd_cleaning import (
    assign_rd_line_numbers,
    check_rd_amount,
    check_rd_required,
    infer_material_date,
)

Row = Dict[str, Any]
Issue = Dict[str, Any]
MappingTable = Dict[str, Dict[str, str]]

_CODE_LIMITS = {
    "document_no": 100, "line_no": 64, "entity_code": 100, "counterparty_code": 100,
    "account_code": 100, "project_code": 100, "material_code": 100, "currency": 10,
}
_TEXT_LIMITS = {"entity_name": 200, "counterparty_name": 200, "account_name": 200, "summary": 500}
_FINGERPRINT_FIELDS = (
    "account_code", "material_code", "project_code",
    "counterparty_code", "counterparty_name", "direction", "summary",
)
_BLOCKING = (("account_code", c.MAP_ACCOUNT_SUBJECT, "科目"), ("project_code", c.MAP_PROJECT, "项目"))


@dataclass
class CleaningContext:
    tenant_id: int
    source_key: str
    document_type: str
    mappings: MappingTable = field(default_factory=dict)
    declared_period: Optional[str] = None
    default_entity_code: Optional[str] = None
    seen_hashes: Set[str] = field(default_factory=set)


def _digest(parts: Iterable[Any]) -> str:
    return hashlib.sha256(json.dumps(list(parts), ensure_ascii=False).encode("utf-8")).hexdigest()


def compute_source_hash(
    tenant_id: int, source_key: str, document_type: str, document_no: str, line_no: str = ""
) -> str:
    """幂等键：租户 + 来源 + 单据类型 + 单号 + 行标识。"""
    return _digest((tenant_id, source_key, document_type, document_no, line_no or ""))


def assign_line_numbers(document_type: str, rows: List[Row]) -> None:
    """多行单据缺少行号时，用行维度指纹生成稳定行标识（不含金额）。"""
    if document_type in c.RD_DOCUMENT_TYPES:
        assign_rd_line_numbers(document_type, rows)
        return
    if document_type not in c.MULTI_LINE_DOCUMENTS:
        return
    for row in rows:
        if not row.get("line_no"):
            fingerprint = _digest(row.get(f) or "" for f in _FINGERPRINT_FIELDS)
            row["line_no"] = f"auto-{fingerprint[:16]}"


def row_hash(ctx: CleaningContext, row: Row) -> str:
    return compute_source_hash(
        ctx.tenant_id, ctx.source_key, ctx.document_type, row["document_no"], row.get("line_no") or ""
    )


def _issue(code: str, field_name: str, message: str, **extra: Any) -> Issue:
    return {"error_code": code, "field_name": field_name, "error_message": message[:500], **extra}


def _check_required(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    def missing(name: str, message: str) -> Issue:
        return _issue(c.ERR_MISSING_REQUIRED_FIELD, name, message)

    if not row.get("document_no"):
        return missing("document_no", "缺少单据号")
    if not row.get("document_date"):
        raw = row.get("raw_document_date")
        return missing("document_date", f"单据日期无效: {raw}" if raw else "缺少单据日期")
    if not any(row.get(f) for f in ("entity_code", "counterparty_code")):
        return missing("entity_code", "缺少主体或往来方编码（可在导入时填写缺省主体）")
    if not row.get("amount_present"):
        return missing("amount", "缺少金额")
    if ctx.document_type == c.DOC_VOUCHER and not row.get("account_code"):
        return missing("account_code", "凭证缺少科目编码")
    for name, limit in _CODE_LIMITS.items():
        if len(row.get(name) or "") > limit:
            return missing(name, f"{name} 超过 {limit} 个字符，不是有效编码")
    return None


def _check_amount(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    def invalid(name: str, message: str) -> Issue:
        return _issue(c.ERR_INVALID_AMOUNT, name, message)

    if row.get("invalid_amount_field"):
        return invalid(row["invalid_amount_field"], "金额无法解析或超出有效范围")
    if row.get("invalid_quantity"):
        return invalid("quantity", "数量无法解析或超出有效范围")
    if row.get("debit_amount") and row.get("credit_amount"):
        return invalid("credit_amount", "同一分录借方和贷方不能同时有金额")
    amount = row.get("amount")
    if not amount:
        return invalid("amount", "金额为 0")
    if amount < 0 and not row.get("is_reversal"):
        return invalid("amount", "金额为异常负数（红字冲销请标记 is_reversal）")
    return None


def _check_duplicate(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    if row_hash(ctx, row) not in ctx.seen_hashes:
        return None
    line = f"（行 {row['line_no']}）" if row.get("line_no") else ""
    return _issue(c.ERR_DUPLICATE_RECORD, "document_no", f"重复单据 {row['document_no']}{line}，已幂等跳过")


def _check_mapping(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    unmapped, messages, first_field = [], [], ""
    for name, kind, label in _BLOCKING:
        code = row.get(name)
        if code and code not in ctx.mappings.get(kind, {}):
            first_field = first_field or name
            messages.append(f"{label}未映射: {code}")
            erp_name = row.get("account_name") if name == "account_code" else None
            unmapped.append({"mapping_type": kind, "erp_code": code, "erp_name": erp_name})
    if not unmapped:
        return None
    return _issue(c.ERR_UNMAPPED_SUBJECT, first_field, "；".join(messages), unmapped=unmapped)


def _check_period(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    doc_date = row["document_date"]
    if row.get("raw_accounting_period") and not row.get("accounting_period"):
        return _issue(
            c.ERR_CROSS_PERIOD_ANOMALY, "accounting_period",
            f"会计期间无法识别: {row['raw_accounting_period']}",
        )
    for period in (ctx.declared_period, row.get("accounting_period")):
        if not period:
            continue
        start, end = period_range(period)
        if not start <= doc_date <= end:
            return _issue(
                c.ERR_CROSS_PERIOD_ANOMALY, "document_date",
                f"单据日期 {doc_date.isoformat()} 不在会计期间 {period} 内",
            )
    return None


_RULES = (_check_required, _check_amount, _check_duplicate, _check_mapping, _check_period)


def _rd_rule(check):
    def rule(ctx: CleaningContext, row: Row) -> Optional[Issue]:
        problem = check(ctx.document_type, row)
        return _issue(*problem) if problem else None
    return rule


def _check_rd_period(ctx: CleaningContext, row: Row) -> Optional[Issue]:
    # 立项清单跨期有效，不受声明期间限制
    return None if ctx.document_type == c.DOC_RD_PROJECT else _check_period(ctx, row)


# 研发主数据以 RDM 为准：已有映射照常套用，未映射不拦截
_RD_RULES = (_rd_rule(check_rd_required), _rd_rule(check_rd_amount), _check_duplicate, _check_rd_period)


def _mapped(ctx: CleaningContext, kind: Optional[str], code: Optional[str]) -> Optional[str]:
    return ctx.mappings.get(kind or "", {}).get(code) if code else None


def validate_row(ctx: CleaningContext, source: Row) -> Tuple[Optional[Row], Optional[Issue]]:
    """校验单行，返回 (清洗结果, None) 或 (None, 错误)。通过的行会登记到 seen_hashes。"""
    row = dict(source)
    if not row.get("entity_code") and ctx.default_entity_code:
        row["entity_code"] = ctx.default_entity_code
    rules = _RULES
    if ctx.document_type in c.RD_DOCUMENT_TYPES:
        rules = _RD_RULES
        infer_material_date(ctx.document_type, row, ctx.declared_period)
    for rule in rules:
        issue = rule(ctx, row)
        if issue:
            return None, issue
    for name, limit in _TEXT_LIMITS.items():
        if row.get(name):
            row[name] = row[name][:limit]
    row.update(
        source_hash=row_hash(ctx, row),
        accounting_period=period_of(row["document_date"]),
        pms_account_code=_mapped(ctx, c.MAP_ACCOUNT_SUBJECT, row.get("account_code")),
        pms_project_code=_mapped(ctx, c.MAP_PROJECT, row.get("project_code")),
        pms_material_code=_mapped(ctx, c.MAP_MATERIAL, row.get("material_code")),
        pms_counterparty_code=_mapped(ctx, row.get("counterparty_type"), row.get("counterparty_code")),
    )
    ctx.seen_hashes.add(row["source_hash"])
    return row, None


def summarize_errors(issues: Iterable[Issue]) -> Optional[str]:
    counts = Counter(issue["error_code"] for issue in issues)
    return "; ".join(f"{code}={n}" for code, n in sorted(counts.items())) or None
