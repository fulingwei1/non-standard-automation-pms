# -*- coding: utf-8 -*-
"""确定性清洗校验与脏数据拦截。"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set, Tuple

from app.services.erp_connector.constants import (
    ERR_CROSS_PERIOD_ANOMALY,
    ERR_DUPLICATE_RECORD,
    ERR_INVALID_AMOUNT,
    ERR_MISSING_REQUIRED_FIELD,
    ERR_UNMAPPED_SUBJECT,
)


def compute_source_hash(
    tenant_id: int,
    connector_type: str,
    document_type: str,
    document_no: str,
) -> str:
    raw = f"{tenant_id}|{connector_type}|{document_type}|{document_no}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _period_of(doc_date: Optional[date]) -> Optional[str]:
    if not doc_date:
        return None
    return f"{doc_date.year:04d}-{doc_date.month:02d}"


def validate_row(
    *,
    tenant_id: int,
    connector_type: str,
    document_type: str,
    row: Dict[str, Any],
    declared_period: Optional[str],
    mapped_accounts: Set[str],
    mapped_projects: Set[str],
    existing_hashes: Set[str],
    require_account: bool = True,
    require_project: bool = False,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
    """
    校验单行。

    Returns:
        (cleaned_row, error_dict)
        cleaned_row 含 source_hash / pms_account_code / pms_project_code
        error_dict: {error_code, error_message, field_name}
    """
    document_no = (row.get("document_no") or "").strip()
    document_date = row.get("document_date")
    entity_code = row.get("entity_code")
    amount = row.get("amount")

    if not document_no:
        return None, {
            "error_code": ERR_MISSING_REQUIRED_FIELD,
            "error_message": "缺少单据号",
            "field_name": "document_no",
        }
    if not document_date:
        return None, {
            "error_code": ERR_MISSING_REQUIRED_FIELD,
            "error_message": "缺少单据日期",
            "field_name": "document_date",
        }
    if not entity_code and not row.get("counterparty_code"):
        return None, {
            "error_code": ERR_MISSING_REQUIRED_FIELD,
            "error_message": "缺少主体或往来方编码",
            "field_name": "entity_code",
        }
    if amount is None:
        return None, {
            "error_code": ERR_MISSING_REQUIRED_FIELD,
            "error_message": "缺少金额",
            "field_name": "amount",
        }

    if not isinstance(amount, Decimal):
        return None, {
            "error_code": ERR_INVALID_AMOUNT,
            "error_message": "金额无法解析",
            "field_name": "amount",
        }
    if amount == 0:
        return None, {
            "error_code": ERR_INVALID_AMOUNT,
            "error_message": "金额为 0",
            "field_name": "amount",
        }
    # 异常负数：无借贷拆分时禁止负数；借贷拆分场景允许净额为负但 debit/credit 单独校验
    debit = row.get("debit_amount")
    credit = row.get("credit_amount")
    if debit is None and credit is None and amount < 0:
        return None, {
            "error_code": ERR_INVALID_AMOUNT,
            "error_message": "金额异常为负数",
            "field_name": "amount",
        }

    source_hash = compute_source_hash(
        tenant_id, connector_type, document_type, document_no
    )
    if source_hash in existing_hashes:
        return None, {
            "error_code": ERR_DUPLICATE_RECORD,
            "error_message": f"重复单据号 {document_no}，幂等跳过",
            "field_name": "document_no",
        }

    account_code = row.get("account_code")
    project_code = row.get("project_code")
    pms_account = None
    pms_project = None

    if require_account and account_code:
        if account_code not in mapped_accounts:
            return None, {
                "error_code": ERR_UNMAPPED_SUBJECT,
                "error_message": f"科目未映射: {account_code}",
                "field_name": "account_code",
            }
        pms_account = account_code  # 映射表校验通过；PMS 码由调用方填充
    elif require_account and not account_code and document_type == "VOUCHER":
        return None, {
            "error_code": ERR_UNMAPPED_SUBJECT,
            "error_message": "凭证缺少科目编码",
            "field_name": "account_code",
        }

    if project_code:
        if project_code not in mapped_projects:
            return None, {
                "error_code": ERR_UNMAPPED_SUBJECT,
                "error_message": f"项目未映射: {project_code}",
                "field_name": "project_code",
            }
        pms_project = project_code
    elif require_project:
        return None, {
            "error_code": ERR_UNMAPPED_SUBJECT,
            "error_message": "缺少项目编码且未映射",
            "field_name": "project_code",
        }

    row_period = row.get("accounting_period") or _period_of(document_date)
    if declared_period and row_period and declared_period != row_period:
        return None, {
            "error_code": ERR_CROSS_PERIOD_ANOMALY,
            "error_message": (
                f"单据期间 {row_period} 与声明会计期间 {declared_period} 不一致"
            ),
            "field_name": "accounting_period",
        }

    cleaned = dict(row)
    cleaned["source_hash"] = source_hash
    cleaned["accounting_period"] = row_period
    cleaned["pms_account_code"] = pms_account
    cleaned["pms_project_code"] = pms_project
    return cleaned, None


def dumps_payload(obj: Any) -> str:
    def _default(o: Any) -> Any:
        if isinstance(o, Decimal):
            return f"{o:.2f}"
        if isinstance(o, date):
            return o.isoformat()
        return str(o)

    return json.dumps(obj, ensure_ascii=False, default=_default)


def summarize_errors(errors: List[Dict[str, Any]]) -> str:
    counts: Dict[str, int] = {}
    for err in errors:
        code = err.get("error_code") or "UNKNOWN"
        counts[code] = counts.get(code, 0) + 1
    return "; ".join(f"{k}={v}" for k, v in sorted(counts.items()))
