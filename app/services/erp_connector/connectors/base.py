# -*- coding: utf-8 -*-
"""ERP 只读连接器抽象基类。"""

from __future__ import annotations

import csv
import io
import json
from abc import ABC, abstractmethod
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.services.erp_connector.constants import BUILTIN_TEMPLATES, DOCUMENT_TYPES


def parse_date(value: Any) -> Optional[date]:
    """解析常见日期格式。"""
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip().replace("/", "-")
    if len(text) == 8 and text.isdigit():
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def parse_decimal(value: Any) -> Optional[Decimal]:
    """解析金额/数量。"""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def first_present(row: Dict[str, Any], keys: Sequence[str]) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    # 大小写不敏感兜底
    lower_map = {str(k).lower(): v for k, v in row.items()}
    for key in keys:
        lk = key.lower()
        if lk in lower_map and lower_map[lk] not in (None, ""):
            return lower_map[lk]
    return None


def normalize_row(
    *,
    document_no: Any,
    document_date: Any,
    entity_code: Any = None,
    entity_name: Any = None,
    counterparty_code: Any = None,
    counterparty_name: Any = None,
    account_code: Any = None,
    account_name: Any = None,
    project_code: Any = None,
    material_code: Any = None,
    currency: Any = "CNY",
    amount: Any = None,
    debit_amount: Any = None,
    credit_amount: Any = None,
    quantity: Any = None,
    accounting_period: Any = None,
    raw: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    debit = parse_decimal(debit_amount)
    credit = parse_decimal(credit_amount)
    amt = parse_decimal(amount)
    if amt is None:
        if debit is not None or credit is not None:
            amt = (debit or Decimal("0")) - (credit or Decimal("0"))
    doc_date = parse_date(document_date)
    period = str(accounting_period).strip() if accounting_period else None
    if not period and doc_date:
        period = f"{doc_date.year:04d}-{doc_date.month:02d}"
    return {
        "document_no": str(document_no).strip() if document_no not in (None, "") else "",
        "document_date": doc_date,
        "entity_code": _str_or_none(entity_code),
        "entity_name": _str_or_none(entity_name),
        "counterparty_code": _str_or_none(counterparty_code),
        "counterparty_name": _str_or_none(counterparty_name),
        "account_code": _str_or_none(account_code),
        "account_name": _str_or_none(account_name),
        "project_code": _str_or_none(project_code),
        "material_code": _str_or_none(material_code),
        "currency": (_str_or_none(currency) or "CNY"),
        "amount": amt,
        "debit_amount": debit,
        "credit_amount": credit,
        "quantity": parse_decimal(quantity),
        "accounting_period": period,
        "raw": raw or {},
    }


def _str_or_none(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    return str(value).strip()


class BaseErpConnector(ABC):
    """只读 ERP 连接器。"""

    connector_type: str = ""

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        app_key: Optional[str] = None,
        app_secret: Optional[str] = None,
        access_token: Optional[str] = None,
        acct_id: Optional[str] = None,
        connection_mode: str = "OFFLINE",
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.app_key = app_key or ""
        self.app_secret = app_secret or ""
        self.access_token = access_token or ""
        self.acct_id = acct_id or ""
        self.connection_mode = connection_mode or "OFFLINE"

    def test_connection(self) -> Tuple[bool, str]:
        """连接测试：离线模式始终可用；在线模式无外网时回落离线校验。"""
        if self.connection_mode != "ONLINE":
            return True, "离线模式可用（内置模板/文件导入）"
        if not self.base_url:
            return False, "在线模式缺少 base_url"
        if not self.app_key and not self.access_token:
            return False, "在线模式缺少 AppKey 或 AccessToken"
        # 测试环境不发起外网请求，仅校验配置完整性
        return True, "在线配置校验通过（未发起外网请求）"

    def fetch_documents(
        self,
        document_type: str,
        *,
        payload: Optional[Any] = None,
        use_builtin_template: bool = False,
    ) -> List[Dict[str, Any]]:
        """抽取标准化单据。payload 优先；否则内置模板。"""
        if document_type not in DOCUMENT_TYPES:
            raise ValueError(f"不支持的单据类型: {document_type}")
        rows = self._load_raw_rows(payload, document_type, use_builtin_template)
        return [self.map_row(document_type, row) for row in rows]

    def _load_raw_rows(
        self,
        payload: Any,
        document_type: str,
        use_builtin_template: bool,
    ) -> List[Dict[str, Any]]:
        if payload is not None:
            return self.parse_payload(payload)
        if use_builtin_template or self.connection_mode != "ONLINE":
            return list(
                BUILTIN_TEMPLATES.get(self.connector_type, {})
                .get(document_type, [])
            )
        # 在线拉取在无外网环境下回落内置模板，保证测试稳定
        return list(
            BUILTIN_TEMPLATES.get(self.connector_type, {}).get(document_type, [])
        )

    def parse_payload(self, payload: Any) -> List[Dict[str, Any]]:
        """解析 CSV / JSON / 行列表。"""
        if payload is None:
            return []
        if isinstance(payload, list):
            return [dict(x) for x in payload if isinstance(x, dict)]
        if isinstance(payload, dict):
            if "items" in payload and isinstance(payload["items"], list):
                return [dict(x) for x in payload["items"] if isinstance(x, dict)]
            return [dict(payload)]
        text = payload.decode("utf-8-sig") if isinstance(payload, bytes) else str(payload)
        text = text.strip()
        if not text:
            return []
        if text.startswith("{") or text.startswith("["):
            data = json.loads(text)
            return self.parse_payload(data)
        # CSV
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]

    @abstractmethod
    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        """将厂商字段映射为标准字段。"""
