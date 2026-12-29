# -*- coding: utf-8 -*-
"""产能借调/外包补位审批适配器。"""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.approval import ApprovalInstance
from app.models.capacity_load_loop import CapacityStaffingRequest
from app.services.capacity_load_loop import staffing

from .base import ApprovalAdapter


class CapacityStaffingApprovalAdapter(ApprovalAdapter):
    """将 ecl_staffing_requests 接入统一审批引擎。"""

    entity_type = "CAPACITY_STAFFING"

    def __init__(self, db: Session):
        self.db = db

    def get_entity(self, entity_id: int) -> Optional[CapacityStaffingRequest]:
        return (
            self.db.query(CapacityStaffingRequest)
            .filter(CapacityStaffingRequest.id == entity_id)
            .first()
        )

    def get_entity_data(self, entity_id: int) -> Dict[str, Any]:
        row = self.get_entity(entity_id)
        if not row:
            return {}
        return {
            "request_no": row.request_no,
            "request_type": row.request_type,
            "discipline": row.discipline,
            "hours_per_week": float(row.hours_per_week or 0),
            "estimated_cost": float(row.estimated_cost or 0),
            "from_project_id": row.from_project_id,
            "to_project_id": row.to_project_id,
            "engineer_id": row.engineer_id,
        }

    def on_submit(self, entity_id: int, instance: ApprovalInstance):
        row = self.get_entity(entity_id)
        if row and row.status in ("DRAFT", "REJECTED"):
            row.status = "PENDING"
            self.db.flush()

    def on_approved(self, entity_id: int, instance: ApprovalInstance):
        row = self.get_entity(entity_id)
        if not row:
            return
        actor_id = instance.initiator_id or row.created_by
        if row.status == "PENDING":
            staffing.approve_staffing_request(
                self.db,
                row.tenant_id,
                actor_id,
                row.id,
                approved=True,
                note="approval_engine",
                auto_execute=True,
            )

    def on_rejected(self, entity_id: int, instance: ApprovalInstance):
        row = self.get_entity(entity_id)
        if not row:
            return
        actor_id = instance.initiator_id or row.created_by
        if row.status == "PENDING":
            staffing.approve_staffing_request(
                self.db,
                row.tenant_id,
                actor_id,
                row.id,
                approved=False,
                note="approval_engine rejected",
                auto_execute=False,
            )

    def get_summary(self, entity_id: int) -> str:
        row = self.get_entity(entity_id)
        if not row:
            return "产能调配申请"
        return f"{row.request_type} {row.request_no} / {row.discipline}"
