# -*- coding: utf-8 -*-
"""ERP 连接器 API Schema。"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ErpConnectorConfigCreate(BaseModel):
    connector_code: str = Field(..., min_length=1, max_length=64)
    connector_name: str = Field(..., min_length=1, max_length=120)
    connector_type: str
    base_url: Optional[str] = None
    app_key: Optional[str] = None
    app_secret: Optional[str] = None
    access_token: Optional[str] = None
    acct_id: Optional[str] = None
    connection_mode: str = "OFFLINE"
    enabled: bool = True
    remark: Optional[str] = None


class ErpConnectorConfigUpdate(BaseModel):
    connector_name: Optional[str] = None
    base_url: Optional[str] = None
    app_key: Optional[str] = None
    app_secret: Optional[str] = None
    access_token: Optional[str] = None
    acct_id: Optional[str] = None
    connection_mode: Optional[str] = None
    enabled: Optional[bool] = None
    remark: Optional[str] = None


class ErpMasterMappingUpsert(BaseModel):
    mapping_type: str
    erp_code: str
    erp_name: Optional[str] = None
    pms_code: str
    pms_name: Optional[str] = None
    is_active: bool = True
    remark: Optional[str] = None


class ErpImportRequest(BaseModel):
    connector_type: str = "GENERIC_CSV"
    document_type: str
    connector_id: Optional[int] = None
    accounting_period: Optional[str] = Field(
        None, description="声明会计期间 YYYY-MM"
    )
    use_builtin_template: bool = False
    source_mode: str = "MANUAL_IMPORT"
    payload_text: Optional[str] = Field(
        None, description="CSV 或 JSON 文本（离线导入）"
    )
    payload_items: Optional[List[Dict[str, Any]]] = Field(
        None, description="JSON 行列表"
    )
