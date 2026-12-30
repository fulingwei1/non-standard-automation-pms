# -*- coding: utf-8 -*-
"""ERP 连接器配置服务（凭证脱敏不回显）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.erp_connector import ErpConnectorConfig
from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.constants import CONNECTOR_TYPES, CONNECTION_MODES
from app.services.feishu_integration.masking import mask_secret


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

    def get(self, tenant_id: int, config_id: int) -> Optional[ErpConnectorConfig]:
        return (
            self.db.query(ErpConnectorConfig)
            .filter(
                ErpConnectorConfig.tenant_id == tenant_id,
                ErpConnectorConfig.id == config_id,
            )
            .first()
        )

    def create(
        self,
        tenant_id: int,
        data: Dict[str, Any],
        operator_id: Optional[int] = None,
    ) -> ErpConnectorConfig:
        connector_type = data.get("connector_type")
        if connector_type not in CONNECTOR_TYPES:
            raise ValueError(f"不支持的连接器类型: {connector_type}")
        mode = data.get("connection_mode") or "OFFLINE"
        if mode not in CONNECTION_MODES:
            raise ValueError(f"不支持的连接模式: {mode}")
        code = (data.get("connector_code") or "").strip()
        name = (data.get("connector_name") or "").strip()
        if not code or not name:
            raise ValueError("connector_code / connector_name 必填")
        exists = (
            self.db.query(ErpConnectorConfig)
            .filter(
                ErpConnectorConfig.tenant_id == tenant_id,
                ErpConnectorConfig.connector_code == code,
            )
            .first()
        )
        if exists:
            raise ValueError(f"连接器编码已存在: {code}")

        row = ErpConnectorConfig(
            tenant_id=tenant_id,
            connector_code=code,
            connector_name=name,
            connector_type=connector_type,
            base_url=(data.get("base_url") or None),
            app_key=(data.get("app_key") or None),
            app_secret=(data.get("app_secret") or None),
            access_token=(data.get("access_token") or None),
            acct_id=(data.get("acct_id") or None),
            connection_mode=mode,
            enabled=bool(data.get("enabled", True)),
            remark=data.get("remark"),
            updated_by=operator_id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update(
        self,
        tenant_id: int,
        config_id: int,
        data: Dict[str, Any],
        operator_id: Optional[int] = None,
    ) -> ErpConnectorConfig:
        row = self.get(tenant_id, config_id)
        if not row:
            raise ValueError("连接器配置不存在")
        if "connector_name" in data and data["connector_name"]:
            row.connector_name = str(data["connector_name"]).strip()
        if "base_url" in data:
            row.base_url = data["base_url"] or None
        if "app_key" in data:
            row.app_key = data["app_key"] or None
        # 空串表示不覆盖密钥
        if data.get("app_secret"):
            row.app_secret = data["app_secret"]
        if data.get("access_token"):
            row.access_token = data["access_token"]
        if "acct_id" in data:
            row.acct_id = data["acct_id"] or None
        if "connection_mode" in data and data["connection_mode"]:
            if data["connection_mode"] not in CONNECTION_MODES:
                raise ValueError(f"不支持的连接模式: {data['connection_mode']}")
            row.connection_mode = data["connection_mode"]
        if "enabled" in data and data["enabled"] is not None:
            row.enabled = bool(data["enabled"])
        if "remark" in data:
            row.remark = data["remark"]
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def delete(self, tenant_id: int, config_id: int) -> None:
        row = self.get(tenant_id, config_id)
        if not row:
            raise ValueError("连接器配置不存在")
        self.db.delete(row)
        self.db.commit()

    def test_connection(
        self, tenant_id: int, config_id: int
    ) -> Dict[str, Any]:
        row = self.get(tenant_id, config_id)
        if not row:
            raise ValueError("连接器配置不存在")
        connector = create_connector(
            row.connector_type,
            base_url=row.base_url,
            app_key=row.app_key,
            app_secret=row.app_secret,
            access_token=row.access_token,
            acct_id=row.acct_id,
            connection_mode=row.connection_mode,
        )
        ok, message = connector.test_connection()
        row.last_tested_at = datetime.utcnow()
        row.last_test_ok = bool(ok)
        row.last_test_message = message[:500]
        self.db.commit()
        return {"ok": ok, "message": message, "tested_at": row.last_tested_at}

    def serialize(self, row: ErpConnectorConfig) -> Dict[str, Any]:
        """对外序列化：密钥仅脱敏，绝不回显明文。"""
        secret_plain = row.app_secret or ""
        token_plain = row.access_token or ""
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "connector_code": row.connector_code,
            "connector_name": row.connector_name,
            "connector_type": row.connector_type,
            "base_url": row.base_url,
            "app_key": row.app_key,
            "app_secret": mask_secret(secret_plain),
            "app_secret_configured": bool(secret_plain),
            "access_token": mask_secret(token_plain),
            "access_token_configured": bool(token_plain),
            "acct_id": row.acct_id,
            "connection_mode": row.connection_mode,
            "enabled": bool(row.enabled),
            "last_tested_at": (
                row.last_tested_at.isoformat() if row.last_tested_at else None
            ),
            "last_test_ok": row.last_test_ok,
            "last_test_message": row.last_test_message,
            "remark": row.remark,
        }
