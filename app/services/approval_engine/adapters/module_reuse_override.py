# -*- coding: utf-8 -*-
"""模块复用率 override 审批适配器。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from app.models.approval import ApprovalInstance
from app.models.standard_module import ModuleReuseOverrideRequest

from .base import ApprovalAdapter


class ModuleReuseOverrideApprovalAdapter(ApprovalAdapter):
    entity_type = "MODULE_REUSE_OVERRIDE"

    def get_entity(self, entity_id: int) -> Optional[ModuleReuseOverrideRequest]:
        return (
            self.db.query(ModuleReuseOverrideRequest)
            .filter(ModuleReuseOverrideRequest.id == entity_id)
            .first()
        )

    def get_entity_data(self, entity_id: int) -> dict[str, Any]:
        row = self.get_entity(entity_id)
        if not row:
            return {}
        return {
            "override_id": row.id,
            "project_id": row.project_id,
            "bom_id": row.bom_id,
            "status": row.status,
            "reuse_rate_station": float(row.reuse_rate_station or 0),
            "reuse_rate_amount": float(row.reuse_rate_amount or 0),
            "threshold_station": float(row.threshold_station or 0),
            "threshold_amount": float(row.threshold_amount or 0),
            "custom_new_count": row.custom_new_count or 0,
            "technical_reason": row.technical_reason,
        }

    def on_submit(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.status = "PENDING"
        row.approval_instance_id = instance.id
        row.submitted_at = instance.submitted_at or datetime.utcnow()
        self.db.add(row)

    def on_approved(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.status = "APPROVED"
        row.decided_at = instance.completed_at or datetime.utcnow()
        row.decided_by = instance.final_approver_id
        self.db.add(row)

    def on_rejected(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.status = "REJECTED"
        row.decided_at = instance.completed_at or datetime.utcnow()
        row.decided_by = instance.final_approver_id
        self.db.add(row)

    def on_withdrawn(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.status = "WITHDRAWN"
        self.db.add(row)

    def generate_title(self, entity_id: int) -> str:
        row = self.get_entity(entity_id)
        if not row:
            return f"模块复用放行审批 - {entity_id}"
        return f"模块复用放行 - 项目{row.project_id}"

    def generate_summary(self, entity_id: int) -> str:
        data = self.get_entity_data(entity_id)
        if not data:
            return ""
        return (
            f"工位复用率 {data.get('reuse_rate_station')}% / "
            f"金额复用率 {data.get('reuse_rate_amount')}% / "
            f"定制工位 {data.get('custom_new_count')}"
        )

    def validate_submit(self, entity_id: int) -> tuple[bool, Optional[str]]:
        row = self.get_entity(entity_id)
        if not row:
            return False, "override 单不存在"
        if row.status not in ("DRAFT", "PENDING"):
            return False, "当前状态不可提交审批"
        if not row.technical_reason:
            return False, "技术原因必填"
        return True, None