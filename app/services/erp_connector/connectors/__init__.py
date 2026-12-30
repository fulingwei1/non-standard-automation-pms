# -*- coding: utf-8 -*-
"""ERP 只读连接器工厂。"""

from typing import Dict, Optional, Type

from app.services.erp_connector.connectors.base import BaseErpConnector
from app.services.erp_connector.connectors.feishu_rdm import FeishuRdmConnector
from app.services.erp_connector.connectors.generic_csv import GenericCsvConnector
from app.services.erp_connector.connectors.kingdee import KingdeeCloudConnector
from app.services.erp_connector.connectors.yonyou_nc import YonyouNcConnector
from app.services.erp_connector.connectors.yonyou_u9 import YonyouU9Connector

_REGISTRY: Dict[str, Type[BaseErpConnector]] = {
    cls.connector_type: cls
    for cls in (
        KingdeeCloudConnector,
        YonyouU9Connector,
        YonyouNcConnector,
        GenericCsvConnector,
        FeishuRdmConnector,
    )
}


def create_connector(connector_type: str, **options: Optional[str]) -> BaseErpConnector:
    cls = _REGISTRY.get(connector_type)
    if cls is None:
        raise ValueError(f"不支持的连接器类型: {connector_type}")
    return cls(**options)


__all__ = [
    "create_connector",
    "BaseErpConnector",
    "KingdeeCloudConnector",
    "YonyouU9Connector",
    "YonyouNcConnector",
    "GenericCsvConnector",
    "FeishuRdmConnector",
]
