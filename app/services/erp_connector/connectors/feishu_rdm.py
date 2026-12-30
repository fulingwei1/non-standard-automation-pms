# -*- coding: utf-8 -*-
"""飞书研发工作台（RDM）只读连接器。

在线拉取协议：GET {base_url}?entity=rd_projects&period=YYYY-MM&start_date=...&end_date=...
响应可为行数组、{entity: [...]} 或常见信封 {"data": {"items": [...]}}；
带 has_more 与 page_token 时继续翻页。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.erp_connector import constants as c
from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    Rows,
    date_window,
    extract_rows,
)
from app.services.erp_connector.connectors.rdm_normalizer import normalize_rdm
from app.services.erp_connector.connectors.transport import ConnectorError, HttpSession
from app.services.erp_connector.payload import find_rows, parse_payload

_MAX_PAGES = 200


def entity_rows(data: Any, document_type: str) -> Optional[List[Any]]:
    """从整包导出中取出指定实体；不是整包结构时返回 None。"""
    for _ in range(3):
        if not isinstance(data, dict):
            return None
        if any(entity in data for entity in c.RD_ENTITIES):
            rows = data.get(c.RD_ENTITY_BY_DOCUMENT[document_type])
            return rows if isinstance(rows, list) else []
        data = data.get("data")
    return None


def _load_json(payload: Any) -> Any:
    if isinstance(payload, (bytes, bytearray)):
        payload = bytes(payload[: settings.MAX_UPLOAD_SIZE + 1]).decode("utf-8-sig", "ignore")
    if not isinstance(payload, str):
        return payload
    text = payload.lstrip("\ufeff").strip()
    if not text.startswith("{") or len(text) > settings.MAX_UPLOAD_SIZE:
        return None
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None  # 交给通用解析给出错误信息


def _drop_counter_entries(rows: Rows) -> Rows:
    """借贷平衡的凭证导出中，无项目的贷方分录是对方科目，不计入研发费用。"""
    debited = {r["voucher_no"] for r in rows if r["direction"] == "DEBIT"}
    return [
        r for r in rows
        if not (r["direction"] == "CREDIT" and not r["project_code"] and r["voucher_no"] in debited)
    ]


def _next_token(data: Any) -> Optional[str]:
    for node in (data, data.get("data") if isinstance(data, dict) else None):
        if isinstance(node, dict) and node.get("has_more") and node.get("page_token"):
            return str(node["page_token"])
    return None


class FeishuRdmConnector(BaseErpConnector):
    connector_type = c.CONNECTOR_FEISHU_RDM

    def parse(self, document_type: str, payload: Any) -> Rows:
        self._check_document_type(document_type)
        bundled = entity_rows(_load_json(payload), document_type)
        source = parse_payload(payload if bundled is None else bundled)
        rows = [normalize_rdm(document_type, row) for row in source]
        return _drop_counter_entries(rows) if document_type == c.DOC_RD_EXPENSE_VOUCHER else rows

    def map_row(self, document_type: str, row: Dict[str, Any]) -> Dict[str, Any]:
        self._check_document_type(document_type)
        return normalize_rdm(document_type, row)

    def probe(self, session: HttpSession) -> None:
        self._fetch(session, c.DOC_RD_PROJECT, {"entity": c.RD_ENTITY_BY_DOCUMENT[c.DOC_RD_PROJECT]})

    def _headers(self) -> Dict[str, str]:
        headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if self.app_key:
            headers["X-App-Key"] = self.app_key
        if self.app_secret:
            headers["X-App-Secret"] = self.app_secret
        return headers

    def _fetch(self, session: HttpSession, document_type: str, params: Dict[str, str]):
        data = session.request_json("GET", headers=self._headers(), params=params)
        rows = entity_rows(data, document_type)
        code = data.get("code") if isinstance(data, dict) else None
        if rows is None and isinstance(code, int) and code not in (0, 200) and not find_rows(data):
            raise ConnectorError(f"飞书 RDM 接口返回错误码 {code}")
        return (extract_rows(data) if rows is None else rows), _next_token(data)

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        params = {"entity": c.RD_ENTITY_BY_DOCUMENT[document_type]}
        if document_type != c.DOC_RD_PROJECT:
            # 立项清单是主数据，始终全量拉取
            params.update(date_window(period))
        if self.acct_id:
            params["org_code"] = self.acct_id
        rows: Rows = []
        for _ in range(_MAX_PAGES):
            page, token = self._fetch(session, document_type, params)
            rows.extend(page)
            if len(rows) > c.MAX_IMPORT_ROWS:
                raise ConnectorError(f"单批次最多拉取 {c.MAX_IMPORT_ROWS} 行，请按会计期间拉取")
            if not token:
                return rows
            params = {**params, "page_token": token}
        raise ConnectorError("飞书 RDM 返回分页过多，请按会计期间拉取")
