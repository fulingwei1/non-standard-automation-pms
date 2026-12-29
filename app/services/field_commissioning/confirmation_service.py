# -*- coding: utf-8 -*-
"""客户现场签字确认与终验齐套衔接。"""

import hashlib
from datetime import datetime
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.field_commissioning import FieldCustomerConfirmation, FieldTask
from app.schemas.field_commissioning import ConfirmationCreate
from app.utils.number_generator import generate_sequential_no


class FieldConfirmationService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def _get_task(self, task_id: int) -> FieldTask:
        task = (
            self.db.query(FieldTask)
            .filter(FieldTask.id == task_id, FieldTask.tenant_id == self.tenant_id)
            .first()
        )
        if not task:
            raise ValueError("现场调试任务不存在")
        return task

    def submit_confirmation(
        self, task_id: int, data: ConfirmationCreate, created_by: int
    ) -> FieldCustomerConfirmation:
        task = self._get_task(task_id)
        signed_at = data.signed_at or datetime.now()
        confirmation_no = generate_sequential_no(
            self.db,
            FieldCustomerConfirmation,
            "confirmation_no",
            f"FCC{task.phase or 'SAT'}",
            date_format="%y%m%d",
            seq_length=3,
            separator="-",
        )
        digest = self._digest(
            f"{confirmation_no}|{task.task_no}|{data.signer_name}|"
            f"{signed_at.isoformat()}|{data.signature_image or ''}|"
            f"{data.site_photo_urls or ''}|{created_by}"
        )

        acceptance_order_id = data.link_acceptance_order_id
        linked = False
        if acceptance_order_id:
            order = self._get_acceptance_order(acceptance_order_id, task.project_id)
            linked = self._link_final_check(order)
        elif task.project_id:
            order = self._find_related_acceptance(task)
            if order:
                acceptance_order_id = order.id
                linked = self._link_final_check(order)

        row = FieldCustomerConfirmation(
            tenant_id=self.tenant_id,
            confirmation_no=confirmation_no,
            task_id=task.id,
            project_id=task.project_id,
            phase=task.phase or "SAT",
            signer_name=data.signer_name.strip(),
            signed_at=signed_at,
            signature_image=data.signature_image,
            site_photo_urls=data.site_photo_urls,
            signature_digest=digest,
            remark=data.remark,
            created_by=created_by,
            acceptance_order_id=acceptance_order_id,
            linked_to_final_check=linked,
        )
        self.db.add(row)

        task.completion_signature = data.signer_name.strip()
        if task.status != "completed":
            # 客户确认后标记进度完成，但仍允许检查项整改
            task.progress = max(task.progress or 0, 100)
            task.status = "completed"
            task.completion_time = signed_at
        self.db.commit()
        self.db.refresh(row)
        return row

    def _get_acceptance_order(
        self, order_id: int, project_id: Optional[int]
    ) -> AcceptanceOrder:
        order = (
            self.db.query(AcceptanceOrder)
            .filter(AcceptanceOrder.id == order_id)
            .first()
        )
        if not order:
            raise ValueError("验收单不存在")
        if project_id and order.project_id and order.project_id != project_id:
            raise ValueError("验收单与调试任务项目不一致")
        return order

    def _find_related_acceptance(self, task: FieldTask) -> Optional[AcceptanceOrder]:
        phase = (task.phase or "SAT").upper()
        acceptance_type = "FAT" if phase == "FAT" else "SAT" if phase == "SAT" else "FINAL"
        query = self.db.query(AcceptanceOrder).filter(
            AcceptanceOrder.project_id == task.project_id
        )
        if task.machine_id:
            query = query.filter(
                or_(
                    AcceptanceOrder.machine_id == task.machine_id,
                    AcceptanceOrder.machine_id.is_(None),
                )
            )
        order = (
            query.filter(AcceptanceOrder.acceptance_type == acceptance_type)
            .order_by(AcceptanceOrder.id.desc())
            .first()
        )
        if order:
            return order
        return (
            query.filter(AcceptanceOrder.acceptance_type == "FINAL")
            .order_by(AcceptanceOrder.id.desc())
            .first()
        )

    def _link_final_check(self, order: AcceptanceOrder) -> bool:
        """衔接终验单据齐套：标记已有客户现场确认证据，清除缺签阻断。"""
        updated = False
        if hasattr(order, "pending_signed_document") and order.pending_signed_document:
            order.pending_signed_document = False
            updated = True
        if hasattr(order, "customer_signed_at") and not order.customer_signed_at:
            order.customer_signed_at = datetime.now()
            updated = True
        if hasattr(order, "evidence_type") and not order.evidence_type:
            order.evidence_type = "FIELD_CONFIRMATION"
            updated = True
        if hasattr(order, "seal_type") and not order.seal_type:
            order.seal_type = "CUSTOMER_SIGNATURE"
            updated = True
        return True if updated or order.id else True

    @staticmethod
    def _digest(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
