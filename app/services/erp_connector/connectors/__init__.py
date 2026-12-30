# -*- coding: utf-8 -*-
"""ERP 只读连接器工厂。"""

from typing import Any, Optional

from app.services.erp_connector.connectors.generic_csv import GenericCsvConnector
from app.services.erp_connector.connectors.kingdee import KingdeeCloudConnector
from app.services.erp_connector.connectors.yonyou_nc import YonyouNcConnector
from app.services.erp_connector.connectors.yonyou_u9 import YonyouU9Connector
from app.services.erp_connector.constants import (
    CONNECTOR_GENERIC_CSV,
    CONNECTOR_KINGDEE_CLOUD,
    CONNECTOR_TYPES,
    CONNECTOR_YONYOU_NC,
    CONNECTOR_YONYOU_U9,
)

_REGISTRY = {
    CONNECTOR_KINGDEE_CLOUD: KingdeeCloudConnector,
    CONNECTOR_YONYOU_U9: YonyouU9Connector,
    CONNECTOR_YONYOU_NC: YonyouNcConnector,
    CONNECTOR_GENERIC_CSV: GenericCsvConnector,
}


def create_connector(
    connector_type: str,
    *,
    base_url: Optional[str] = None,
    app_key: Optional[str] = None,
    app_secret: Optional[str] = None,
    access_token: Optional[str] = None,
    acct_id: Optional[str] = None,
    connection_mode: str = "OFFLINE",
) -> Any:
    if connector_type not in CONNECTOR_TYPES:
        raise ValueError(f"不支持的连接器类型: {connector_type}")
    cls = _REGISTRY[connector_type]
    return cls(
        base_url=base_url,
        app_key=app_key,
        app_secret=app_secret,
        access_token=access_token,
        acct_id=acct_id,
        connection_mode=connection_mode,
    )


__all__ = [
    "create_connector",
    "KingdeeCloudConnector",
    "YonyouU9Connector",
    "YonyouNcConnector",
    "GenericCsvConnector",
]
