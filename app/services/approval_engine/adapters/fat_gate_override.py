# -*- coding: utf-8 -*-
"""FAT 发货门禁特批放行审批适配器。"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.acceptance_loss_prevention import FatShipmentGateOverride
from app.models.approval import ApprovalInstance

from .base import ApprovalAdapter


class FatGateOverrideApprovalAdapter(ApprovalAdapter):
    """FAT 特批须经统一审批通过后才激活发货放行。"""

    entity_type = "FAT_GATE_OVERRIDE"

    def __init__(self, db: Session):
        self.db = db

    def get_entity(self, entity_id: int) -> Optional[FatShipmentGateOverride]:
        return (
            self.db.query(FatShipmentGateOverride)
            .filter(FatShipmentGateOverride.id == entity_id)
            .first()
        )

    def get_entity_data(self, entity_id: int) -> Dict[str, Any]:
        row = self.get_entity(entity_id)
        if not row:
            return {}
        return {
            "project_id": row.project_id,
            "delivery_order_id": row.delivery_order_id,
            "reason": row.reason,
            "conditions": row.conditions,
            "approval_status": row.approval_status,
            "is_active": bool(row.is_active),
        }

    def on_submit(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.approval_status = "PENDING"
        row.approval_instance_id = instance.id
        row.is_active = False
        self.db.flush()

    def on_approved(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.approval_status = "APPROVED"
        row.is_active = True
        row.approved_by = instance.final_approver_id
        row.approved_at = instance.completed_at or datetime.now()
        self.db.flush()

    def on_rejected(self, entity_id: int, instance: ApprovalInstance) -> None:
        row = self.get_entity(entity_id)
        if not row:
            return
        row.approval_status = "REJECTED"
        row.is_active = False
        self.db.flush()
