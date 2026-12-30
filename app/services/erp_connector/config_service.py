# -*- coding: utf-8 -*-
"""ERP 连接器配置服务（凭证加密落库，对外只返回掩码）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpConnectorConfig, ErpSyncBatch
from app.services.erp_connector.connectors import BaseErpConnector, create_connector
from app.services.erp_connector.connectors.transport import validate_base_url
from app.services.erp_connector.constants import (
    CONNECTION_MODES,
    CONNECTOR_FEISHU_RDM,
    CONNECTOR_TYPES,
    MODE_OFFLINE,
    MODE_ONLINE,
)
from app.services.erp_connector.credentials import (
    MASK,
    CredentialError,
    decrypt_secret,
    encrypt_secret,
    masked,
)
from app.services.erp_connector.errors import NotFoundError, transaction

_PLAIN_FIELDS = ("app_key", "username", "acct_id", "remark")
_SECRET_FIELDS = ("app_secret", "access_token")


def _clean(value: Any) -> Optional[str]:
    return str(value).strip() or None if value is not None else None


def _new_secret(value: Any) -> Optional[str]:
    """空值或回传的掩码表示保持原密钥。"""
    text = _clean(value)
    return None if text == MASK else text


def source_key_for(connector_type: str, cfg: Optional[ErpConnectorConfig]) -> str:
    """来源标识：同一厂商的不同账套/配置互不冲突。"""
    if cfg is None:
        return connector_type
    if connector_type == CONNECTOR_FEISHU_RDM and not cfg.acct_id:
        # 研发数据常在手工导入、Webhook 与拉取间切换，未区分组织时共用去重键
        return connector_type
    return f"{connector_type}:{cfg.acct_id or cfg.connector_code}"


class ErpConnectorConfigService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_configs(self, tenant_id: int) -> List[ErpConnectorConfig]:
        return (
            self.db.query(ErpConnectorConfig)
            .filter(ErpConnectorConfig.tenant_id == tenant_id)
            .order_by(ErpConnectorConfig.id.desc())
            .all()
        )

    def get(self, tenant_id: int, config_id: int) -> ErpConnectorConfig:
        row = (
            self.db.query(ErpConnectorConfig)
            .filter(ErpConnectorConfig.tenant_id == tenant_id, ErpConnectorConfig.id == config_id)
            .first()
        )
        if not row:
            raise NotFoundError("连接器配置不存在")
        return row

    def create(
        self, tenant_id: int, data: Dict[str, Any], operator_id: Optional[int] = None
    ) -> ErpConnectorConfig:
        connector_type = data.get("connector_type")
        if connector_type not in CONNECTOR_TYPES:
            raise ValueError(f"不支持的连接器类型: {connector_type}")
        code, name = _clean(data.get("connector_code")), _clean(data.get("connector_name"))
        if not code or not name:
            raise ValueError("连接器编码和名称必填")
        exists = (
            self.db.query(ErpConnectorConfig.id)
            .filter(ErpConnectorConfig.tenant_id == tenant_id, ErpConnectorConfig.connector_code == code)
            .first()
        )
        if exists:
            raise ValueError(f"连接器编码已存在: {code}")
        row = ErpConnectorConfig(
            tenant_id=tenant_id, connector_code=code, connector_name=name,
            connector_type=connector_type, connection_mode=MODE_OFFLINE,
            enabled=True, updated_by=operator_id,
        )
        self._apply(row, data)
        with transaction(self.db, f"连接器编码已存在: {code}"):
            self.db.add(row)
        self.db.refresh(row)
        return row

    def update(
        self, tenant_id: int, config_id: int, data: Dict[str, Any], operator_id: Optional[int] = None
    ) -> ErpConnectorConfig:
        row = self.get(tenant_id, config_id)
        with transaction(self.db):
            self._apply(row, data)
            row.updated_by = operator_id
        self.db.refresh(row)
        return row

    def _apply(self, row: ErpConnectorConfig, data: Dict[str, Any]) -> None:
        if _clean(data.get("connector_name")):
            row.connector_name = _clean(data["connector_name"])
        for name in _PLAIN_FIELDS:
            if name in data:
                setattr(row, name, _clean(data[name]))
        if data.get("connection_mode"):
            if data["connection_mode"] not in CONNECTION_MODES:
                raise ValueError(f"不支持的连接模式: {data['connection_mode']}")
            row.connection_mode = data["connection_mode"]
        if data.get("enabled") is not None:
            row.enabled = bool(data["enabled"])
        if "base_url" in data:
            self._apply_url(row, data)
        for name in _SECRET_FIELDS:
            secret = _new_secret(data.get(name))
            if secret:
                setattr(row, name, encrypt_secret(secret))
        if row.connection_mode == MODE_ONLINE and not row.base_url:
            raise ValueError("在线模式必须填写 API 地址")

    @staticmethod
    def _apply_url(row: ErpConnectorConfig, data: Dict[str, Any]) -> None:
        url = _clean(data.get("base_url"))
        url = validate_base_url(url) if url else None
        if url and url != row.base_url:
            # 更换地址时必须重新提供密钥，防止已存凭证被发往其他主机
            if any(getattr(row, f) and not _new_secret(data.get(f)) for f in _SECRET_FIELDS):
                raise ValueError("修改 API 地址时需要重新填写已保存的密钥")
        row.base_url = url

    def delete(self, tenant_id: int, config_id: int) -> None:
        row = self.get(tenant_id, config_id)
        with transaction(self.db):
            # 历史批次保留来源快照，仅解除关联
            self.db.query(ErpSyncBatch).filter(
                ErpSyncBatch.tenant_id == tenant_id, ErpSyncBatch.connector_id == config_id
            ).update({ErpSyncBatch.connector_id: None}, synchronize_session=False)
            self.db.delete(row)

    @staticmethod
    def build_connector(row: ErpConnectorConfig, *, online: bool = True) -> BaseErpConnector:
        if not online or row.connection_mode != MODE_ONLINE:
            return create_connector(row.connector_type, acct_id=row.acct_id)
        return create_connector(
            row.connector_type,
            base_url=row.base_url,
            app_key=row.app_key,
            app_secret=decrypt_secret(row.app_secret),
            access_token=decrypt_secret(row.access_token),
            acct_id=row.acct_id,
            username=row.username,
            connection_mode=MODE_ONLINE,
        )

    def test_connection(self, tenant_id: int, config_id: int) -> Dict[str, Any]:
        row = self.get(tenant_id, config_id)
        try:
            ok, message = self.build_connector(row).test_connection()
        except CredentialError as exc:
            ok, message = False, str(exc)
        with transaction(self.db):
            row.last_tested_at = datetime.now()
            row.last_test_ok = ok
            row.last_test_message = message[:500]
        return {"ok": ok, "message": message, "tested_at": row.last_tested_at.isoformat()}

    @staticmethod
    def serialize(row: ErpConnectorConfig) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "connector_code": row.connector_code,
            "connector_name": row.connector_name,
            "connector_type": row.connector_type,
            "base_url": row.base_url,
            "app_key": row.app_key,
            "username": row.username,
            "app_secret": masked(row.app_secret),
            "app_secret_configured": bool(row.app_secret),
            "access_token": masked(row.access_token),
            "access_token_configured": bool(row.access_token),
            "acct_id": row.acct_id,
            "connection_mode": row.connection_mode,
            "enabled": bool(row.enabled),
            "last_tested_at": row.last_tested_at.isoformat() if row.last_tested_at else None,
            "last_test_ok": row.last_test_ok,
            "last_test_message": row.last_test_message,
            "remark": row.remark,
        }
