# -*- coding: utf-8 -*-
"""通用 CSV/Excel/JSON 标准模板连接器，在线模式以 GET 读取 JSON。"""

from typing import Optional

from app.services.erp_connector.connectors.base import (
    BaseErpConnector,
    Rows,
    date_window,
    extract_rows,
)
from app.services.erp_connector.connectors.transport import HttpSession
from app.services.erp_connector.constants import CONNECTOR_GENERIC_CSV


class GenericCsvConnector(BaseErpConnector):
    connector_type = CONNECTOR_GENERIC_CSV

    def query(self, session: HttpSession, document_type: str, period: Optional[str]) -> Rows:
        headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if self.app_key:
            headers["X-App-Key"] = self.app_key
        if self.app_secret:
            headers["X-App-Secret"] = self.app_secret
        params = {"document_type": document_type, **date_window(period)}
        return extract_rows(session.request_json("GET", headers=headers, params=params))
