# -*- coding: utf-8 -*-
"""租户止损配置与项目验收条款。"""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.acceptance_loss_prevention import (
    AcceptanceLossTenantConfig,
    ProjectAcceptanceTerms,
)
from app.models.project.core import Project
from app.schemas.acceptance_loss_prevention import ProjectTermsUpsert, TenantConfigUpdate
from app.services.acceptance_loss_prevention.constants import (
    DEFAULT_BURN_RED,
    DEFAULT_BURN_YELLOW,
)


class AcceptanceLossConfigService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def get_or_create_tenant_config(self) -> AcceptanceLossTenantConfig:
        row = (
            self.db.query(AcceptanceLossTenantConfig)
            .filter(AcceptanceLossTenantConfig.tenant_id == self.tenant_id)
            .first()
        )
        if row:
            return row
        row = AcceptanceLossTenantConfig(
            tenant_id=self.tenant_id,
            burn_yellow_pct=DEFAULT_BURN_YELLOW,
            burn_red_pct=DEFAULT_BURN_RED,
            fat_hard_gate_enabled=False,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update_tenant_config(
        self, data: TenantConfigUpdate, user_id: Optional[int] = None
    ) -> AcceptanceLossTenantConfig:
        row = self.get_or_create_tenant_config()
        payload = data.model_dump(exclude_unset=True)
        yellow = payload.get("burn_yellow_pct", row.burn_yellow_pct)
        red = payload.get("burn_red_pct", row.burn_red_pct)
        if yellow is not None and red is not None and yellow > red:
            raise ValueError("黄灯阈值不能高于红灯阈值")
        for key, value in payload.items():
            setattr(row, key, value)
        row.updated_by = user_id
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_project_terms(self, project_id: int) -> Optional[ProjectAcceptanceTerms]:
        return (
            self.db.query(ProjectAcceptanceTerms)
            .filter(
                ProjectAcceptanceTerms.tenant_id == self.tenant_id,
                ProjectAcceptanceTerms.project_id == project_id,
            )
            .first()
        )

    def upsert_project_terms(
        self,
        project_id: int,
        data: ProjectTermsUpsert,
        user_id: Optional[int] = None,
    ) -> ProjectAcceptanceTerms:
        project = (
            self.db.query(Project)
            .filter(Project.id == project_id, Project.tenant_id == self.tenant_id)
            .first()
        )
        if not project:
            raise ValueError("项目不存在或不属于当前租户")

        row = self.get_project_terms(project_id)
        if not row:
            row = ProjectAcceptanceTerms(
                tenant_id=self.tenant_id,
                project_id=project_id,
            )
            self.db.add(row)

        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        row.updated_by = user_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def serialize_config(self, row: AcceptanceLossTenantConfig) -> Dict[str, Any]:
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "burn_yellow_pct": float(row.burn_yellow_pct or DEFAULT_BURN_YELLOW),
            "burn_red_pct": float(row.burn_red_pct or DEFAULT_BURN_RED),
            "fat_hard_gate_enabled": bool(row.fat_hard_gate_enabled),
            "default_free_commissioning_man_days": (
                float(row.default_free_commissioning_man_days)
                if row.default_free_commissioning_man_days is not None
                else None
            ),
            "default_acceptance_cycle_days": row.default_acceptance_cycle_days,
            "default_deemed_acceptance_trigger_days": (
                row.default_deemed_acceptance_trigger_days
            ),
        }
