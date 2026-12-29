# -*- coding: utf-8 -*-
"""绩效闭环增强模块 - 启停配置服务。"""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.performance import PerformanceLoopSettings
from app.schemas.performance_loop import PerformanceLoopSettingsUpdate

FEATURE_GOAL_ALIGNMENT = "goal_alignment"
FEATURE_COACHING = "coaching"
FEATURE_FORCED_DISTRIBUTION = "forced_distribution"
FEATURE_INTERVIEW_PIP = "interview_pip"

_FEATURE_FIELD_MAP = {
    FEATURE_GOAL_ALIGNMENT: "goal_alignment_enabled",
    FEATURE_COACHING: "coaching_enabled",
    FEATURE_FORCED_DISTRIBUTION: "forced_distribution_enabled",
    FEATURE_INTERVIEW_PIP: "interview_pip_enabled",
}


class FeatureDisabledError(Exception):
    """功能未启用。"""

    def __init__(self, feature: str, settings: PerformanceLoopSettings):
        self.feature = feature
        self.settings = settings
        super().__init__(f"绩效闭环功能未启用: {feature}")


class PerformanceLoopSettingsService:
    """租户级绩效闭环开关读写。"""

    def __init__(self, db: Session):
        self.db = db

    def get_or_default(self, tenant_id: Optional[int]) -> PerformanceLoopSettings:
        """获取租户配置；不存在则返回未持久化的默认全关对象。"""
        if tenant_id is None:
            return PerformanceLoopSettings(
                tenant_id=0,
                enabled=False,
                goal_alignment_enabled=False,
                coaching_enabled=False,
                forced_distribution_enabled=False,
                interview_pip_enabled=False,
            )
        row = (
            self.db.query(PerformanceLoopSettings)
            .filter(PerformanceLoopSettings.tenant_id == tenant_id)
            .first()
        )
        if row:
            return row
        return PerformanceLoopSettings(
            tenant_id=tenant_id,
            enabled=False,
            goal_alignment_enabled=False,
            coaching_enabled=False,
            forced_distribution_enabled=False,
            interview_pip_enabled=False,
        )

    def get_or_create(self, tenant_id: int) -> PerformanceLoopSettings:
        row = (
            self.db.query(PerformanceLoopSettings)
            .filter(PerformanceLoopSettings.tenant_id == tenant_id)
            .first()
        )
        if row:
            return row
        row = PerformanceLoopSettings(
            tenant_id=tenant_id,
            enabled=False,
            goal_alignment_enabled=False,
            coaching_enabled=False,
            forced_distribution_enabled=False,
            interview_pip_enabled=False,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update(
        self,
        tenant_id: int,
        data: PerformanceLoopSettingsUpdate,
        operator_id: Optional[int] = None,
    ) -> PerformanceLoopSettings:
        row = self.get_or_create(tenant_id)
        payload = data.model_dump(exclude_unset=True)
        for key, value in payload.items():
            if value is not None and hasattr(row, key):
                setattr(row, key, value)
        row.updated_by = operator_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def is_feature_enabled(self, tenant_id: Optional[int], feature: str) -> bool:
        """总开关关闭则所有子功能关闭；子开关再分别判定。"""
        settings = self.get_or_default(tenant_id)
        if not settings.enabled:
            return False
        field = _FEATURE_FIELD_MAP.get(feature)
        if not field:
            return False
        return bool(getattr(settings, field, False))

    def require_feature(self, tenant_id: Optional[int], feature: str) -> PerformanceLoopSettings:
        """写操作前校验；未启用抛 FeatureDisabledError。"""
        settings = self.get_or_default(tenant_id)
        if not self.is_feature_enabled(tenant_id, feature):
            raise FeatureDisabledError(feature, settings)
        return settings
