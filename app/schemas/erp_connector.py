# -*- coding: utf-8 -*-
"""ERP 连接器 API Schema。"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class _ConnectorFields(BaseModel):
    base_url: Optional[str] = Field(None, max_length=500)
    app_key: Optional[str] = Field(None, max_length=200)
    username: Optional[str] = Field(None, max_length=100)
    app_secret: Optional[str] = Field(None, max_length=500, repr=False)
    access_token: Optional[str] = Field(None, max_length=4000, repr=False)
    acct_id: Optional[str] = Field(None, max_length=100)
    remark: Optional[str] = Field(None, max_length=500)


class ErpConnectorConfigCreate(_ConnectorFields):
    connector_code: str = Field(..., min_length=1, max_length=64)
    connector_name: str = Field(..., min_length=1, max_length=120)
    connector_type: str
    connection_mode: str = "OFFLINE"
    enabled: bool = True


class ErpConnectorConfigUpdate(_ConnectorFields):
    connector_name: Optional[str] = Field(None, min_length=1, max_length=120)
    connection_mode: Optional[str] = None
    enabled: Optional[bool] = None


class ErpMasterMappingUpdate(BaseModel):
    erp_name: Optional[str] = Field(None, max_length=200)
    pms_code: Optional[str] = Field(None, min_length=1, max_length=100)
    pms_name: Optional[str] = Field(None, max_length=200)
    is_active: Optional[bool] = None
    remark: Optional[str] = Field(None, max_length=500)


class ErpMasterMappingUpsert(ErpMasterMappingUpdate):
    mapping_type: str
    erp_code: str = Field(..., min_length=1, max_length=100)
    pms_code: str = Field(..., min_length=1, max_length=100)


class ErpRerunRequest(BaseModel):
    accounting_period: Optional[str] = Field(None, max_length=10, description="声明会计期间 YYYY-MM")
    payload_text: Optional[str] = Field(None, description="CSV 或 JSON 文本")
    payload_items: Optional[List[Dict[str, Any]]] = Field(None, description="JSON 行列表")
    file_base64: Optional[str] = Field(None, description="CSV/Excel/JSON 文件的 Base64 内容")


class ErpImportRequest(ErpRerunRequest):
    connector_type: str = "GENERIC_CSV"
    document_type: str
    connector_id: Optional[int] = None
    default_entity_code: Optional[str] = Field(None, max_length=100, description="缺省主体编码")
    use_builtin_template: bool = False
    source_mode: str = "MANUAL_IMPORT"
