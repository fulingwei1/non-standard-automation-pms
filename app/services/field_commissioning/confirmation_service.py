# -*- coding: utf-8 -*-
"""客户现场签字确认与终验齐套衔接。"""

import hashlib
import os
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.state_machine.exceptions import (
    InvalidStateTransitionError,
    StateMachineValidationError,
)
from app.core.state_machine.field_task import transition_field_task_status
from app.models.acceptance import AcceptanceOrder
from app.models.field_commissioning import FieldCustomerConfirmation, FieldTask
from app.schemas.field_commissioning import ConfirmationCreate
from app.services.acceptance_signed_evidence import (
    apply_signed_evidence,
    has_valid_customer_signed_evidence,
    record_evidence_audit,
    try_complete_final_with_evidence,
)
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
            tenant_id=self.tenant_id,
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
            linked = self._link_final_check(
                order,
                confirmation_no=confirmation_no,
                digest=digest,
                signer_name=data.signer_name.strip(),
                signed_at=signed_at,
                signature_image=data.signature_image,
                operator_id=created_by,
            )
        elif task.project_id:
            order = self._find_related_acceptance(task)
            if order:
                acceptance_order_id = order.id
                linked = self._link_final_check(
                    order,
                    confirmation_no=confirmation_no,
                    digest=digest,
                    signer_name=data.signer_name.strip(),
                    signed_at=signed_at,
                    signature_image=data.signature_image,
                    operator_id=created_by,
                )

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
            try:
                transition_field_task_status(
                    self.db,
                    task,
                    "completed",
                    completion_time=signed_at,
                )
            except (InvalidStateTransitionError, StateMachineValidationError) as exc:
                raise ValueError(str(exc)) from exc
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

    def _link_final_check(
        self,
        order: AcceptanceOrder,
        *,
        confirmation_no: str,
        digest: str,
        signer_name: str,
        signed_at: datetime,
        signature_image: Optional[str],
        operator_id: int,
    ) -> bool:
        """衔接终验齐套：写入客户签署存证后再清除 pending 标记。"""
        relative_path = self._persist_confirmation_evidence(
            order,
            confirmation_no=confirmation_no,
            digest=digest,
            signer_name=signer_name,
            signed_at=signed_at,
            signature_image=signature_image,
        )

        apply_signed_evidence(
            order,
            evidence_type="OTHER",
            seal_type="AUTHORIZED_SIGNATURE",
            customer_signed_at=signed_at,
            file_path=relative_path,
        )
        if hasattr(order, "customer_signer") and not order.customer_signer:
            order.customer_signer = signer_name

        completed = try_complete_final_with_evidence(order, require_final=False)
        record_evidence_audit(
            self.db,
            order,
            operator_id=operator_id,
            action="FIELD_CONFIRMATION_LINK"
            if not completed
            else "FIELD_CONFIRMATION_COMPLETE",
            detail=(
                f"现场确认单 {confirmation_no} 衔接验收单；"
                f"digest={digest[:16]}…；正式完成={completed}"
            ),
        )

        # 仅在证据齐备后才清除 pending；否则保持待补签状态
        if has_valid_customer_signed_evidence(order):
            order.pending_signed_document = False
            return True
        return False

    def _persist_confirmation_evidence(
        self,
        order: AcceptanceOrder,
        *,
        confirmation_no: str,
        digest: str,
        signer_name: str,
        signed_at: datetime,
        signature_image: Optional[str],
    ) -> str:
        """将现场确认存证落盘为验收签署件附件，返回相对 UPLOAD_DIR 的路径。"""
        upload_dir = os.path.join(settings.UPLOAD_DIR, "acceptance_signed_documents")
        os.makedirs(upload_dir, exist_ok=True)

        order_no = getattr(order, "order_no", None) or f"AO{order.id}"
        unique_filename = f"{order_no}_field_{uuid.uuid4().hex[:8]}.txt"
        file_path = os.path.join(upload_dir, unique_filename)

        body = (
            f"confirmation_no={confirmation_no}\n"
            f"signer_name={signer_name}\n"
            f"signed_at={signed_at.isoformat()}\n"
            f"signature_digest={digest}\n"
            f"signature_image_present={bool(signature_image)}\n"
        )
        if signature_image:
            # 截断超长 data URL，避免单文件过大；摘要已足以审计
            body += f"signature_image_preview={signature_image[:500]}\n"

        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write(body)

        return os.path.relpath(file_path, settings.UPLOAD_DIR)

    @staticmethod
    def _digest(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
