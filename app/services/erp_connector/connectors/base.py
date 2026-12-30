# -*- coding: utf-8 -*-
"""ERP 只读连接器抽象基类。只提供查询能力，不向 ERP 写入任何数据。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

from app.services.erp_connector.connectors.fields import COMMON_ALIASES
from app.services.erp_connector.connectors.normalizer import Aliases, normalize, pick_fields
from app.services.erp_connector.connectors.transport import ConnectorError, HttpSession
from app.services.erp_connector.constants import DOC_VOUCHER, DOCUMENT_TYPES, MODE_ONLINE
from app.services.erp_connector.parsing import period_range
from app.services.erp_connector.payload import find_rows, parse_payload

Rows = List[Dict[str, Any]]


def date_window(period: Optional[str]) -> Dict[str, str]:
    if not period:
        return {}
    start, end = period_range(period)
    return {"period": period, "start_date": start.isoformat(), "end_date": end.isoformat()}


def extract_rows(data: Any) -> Rows:
    rows = find_rows(data)
    if rows is None:
        raise ConnectorError("ERP 返回内容中未找到单据列表")
    return rows


class BaseErpConnector(ABC):
    """只读 ERP 连接器：子类声明字段别名与在线查询协议。"""

    connector_type: str = ""
    aliases: Aliases = {}

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        app_key: Optional[str] = None,
        app_secret: Optional[str] = None,
        access_token: Optional[str] = None,
        acct_id: Optional[str] = None,
        username: Optional[str] = None,
        connection_mode: str = "OFFLINE",
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.app_key = app_key or ""
        self.app_secret = app_secret or ""
        self.access_token = access_token or ""
        self.acct_id = acct_id or ""
        self.username = username or ""
        self.connection_mode = connection_mode or "OFFLINE"

    # ---------- 离线解析 ----------

    def parse(self, document_type: str, payload: Any) -> Rows:
        self._check_document_type(document_type)
        return [self.map_row(document_type, row) for row in parse_payload(payload)]

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        self._check_document_type(document_type)
        fields = pick_fields(row, self.aliases, COMMON_ALIASES)
        return normalize(document_type, self.prepare_fields(document_type, fields, row), row)

    def prepare_fields(
        self, document_type: str, fields: Dict[str, Any], row: Dict[str, Any]
    ) -> Dict[str, Any]:
        """厂商特有字段的补充处理钩子。"""
        return fields

    @staticmethod
    def _check_document_type(document_type: str) -> None:
        if document_type not in DOCUMENT_TYPES:
            raise ValueError(f"不支持的单据类型: {document_type}")

    # ---------- 在线查询 ----------

    def test_connection(self) -> Tuple[bool, str]:
        if self.connection_mode != MODE_ONLINE:
            return True, "离线模式可用，支持 CSV/Excel/JSON 文件导入"
        try:
            with self._open() as session:
                self.probe(session)
        except ConnectorError as exc:
            return False, str(exc)
        return True, "连接成功"

    def pull(self, document_type: str, period: Optional[str] = None) -> Rows:
        """在线拉取并标准化；失败直接抛错，不回落到样例数据。"""
        self._check_document_type(document_type)
        if self.connection_mode != MODE_ONLINE:
            raise ConnectorError("该连接器为离线模式，请改用文件导入")
        with self._open() as session:
            rows = self.query(session, document_type, period)
        return self.parse(document_type, rows)

    def _open(self) -> HttpSession:
        if not self.base_url:
            raise ConnectorError("在线模式缺少 API 地址")
        if not (self.access_token or (self.app_key and self.app_secret)):
            raise ConnectorError("在线模式需要 AppKey + AppSecret 或访问令牌")
        return HttpSession(self.base_url)

    def probe(self, session: HttpSession) -> None:
        self.query(session, DOC_VOUCHER, None)

    @abstractmethod
    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        """按厂商协议只读查询原始单据行。"""
