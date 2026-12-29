# -*- coding: utf-8 -*-
"""飞书租户配置服务。"""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.feishu_integration import FeishuTenantSettings
from app.services.feishu_integration.constants import SCENARIO_FIELD_MAP
from app.services.feishu_integration.masking import mask_secret, mask_webhook_url


class FeishuSettingsService:
    """按 tenant_id 读写飞书配置；默认全关。"""

    def __init__(self, db: Session):
        self.db = db

    def get_or_default(self, tenant_id: Optional[int]) -> FeishuTenantSettings:
        if tenant_id is None:
            return FeishuTenantSettings(tenant_id=0, enabled=False)
        row = (
            self.db.query(FeishuTenantSettings)
            .filter(FeishuTenantSettings.tenant_id == tenant_id)
            .first()
        )
        if row:
            return row
        return FeishuTenantSettings(
            tenant_id=tenant_id,
            enabled=False,
            approval_todo_enabled=False,
            project_overdue_enabled=False,
            acceptance_payment_enabled=False,
            ipo_control_enabled=False,
            connection_mode="webhook",
        )

    def get_or_create(self, tenant_id: int) -> FeishuTenantSettings:
        row = (
            self.db.query(FeishuTenantSettings)
            .filter(FeishuTenantSettings.tenant_id == tenant_id)
            .first()
        )
        if row:
            return row
        row = FeishuTenantSettings(
            tenant_id=tenant_id,
            enabled=False,
            approval_todo_enabled=False,
            project_overdue_enabled=False,
            acceptance_payment_enabled=False,
            ipo_control_enabled=False,
            connection_mode="webhook",
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update(
        self,
        tenant_id: int,
        payload: Dict[str, Any],
        operator_id: Optional[int] = None,
    ) -> FeishuTenantSettings:
        row = self.get_or_create(tenant_id)
        secret_fields = {"webhook_secret", "app_secret"}
        for key, value in payload.items():
            if not hasattr(row, key):
                continue
            # 敏感字段传空串表示不覆盖
            if key in secret_fields and (value is None or value == ""):
                continue
            setattr(row, key, value)
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def is_scenario_enabled(self, tenant_id: Optional[int], scenario: str) -> bool:
        settings = self.get_or_default(tenant_id)
        if not settings.enabled:
            return False
        field = SCENARIO_FIELD_MAP.get(scenario)
        if not field:
            return False
        return bool(getattr(settings, field, False))

    def is_configured(self, settings: FeishuTenantSettings) -> bool:
        if settings.connection_mode == "app":
            return bool(settings.app_id and settings.app_secret)
        return bool(settings.webhook_url)

    def to_public_dict(self, settings: FeishuTenantSettings) -> Dict[str, Any]:
        """返回前端安全视图：secret 脱敏。"""
        return {
            "tenant_id": settings.tenant_id,
            "enabled": bool(settings.enabled),
            "approval_todo_enabled": bool(settings.approval_todo_enabled),
            "project_overdue_enabled": bool(settings.project_overdue_enabled),
            "acceptance_payment_enabled": bool(settings.acceptance_payment_enabled),
            "ipo_control_enabled": bool(settings.ipo_control_enabled),
            "connection_mode": settings.connection_mode or "webhook",
            "webhook_url": mask_webhook_url(settings.webhook_url),
            "webhook_url_configured": bool(settings.webhook_url),
            "webhook_secret": mask_secret(settings.webhook_secret),
            "webhook_secret_configured": bool(settings.webhook_secret),
            "app_id": settings.app_id or "",
            "app_secret": mask_secret(settings.app_secret),
            "app_secret_configured": bool(settings.app_secret),
            "default_receive_id": settings.default_receive_id or "",
            "default_receive_id_type": settings.default_receive_id_type or "chat_id",
            "link_base_url": settings.link_base_url or "",
            "configured": self.is_configured(settings),
        }
