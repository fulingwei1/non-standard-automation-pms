# -*- coding: utf-8 -*-
"""扫码报缺料 → 一键催采购"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.kitting_optimization import ExpediteRecord
from app.models.material import Material
from app.models.mobile_workshop import MobileWorkshopExpediteRequest
from app.models.notification import Notification
from app.models.production.work_order import WorkOrder
from app.models.project import Project
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.models.shortage import ShortageReport
from app.models.user import User
from app.schemas.mobile_workshop import (
    ExpediteProgressItem,
    ShortageExpediteRequest,
    ShortageExpediteResponse,
)
from app.utils.db_helpers import get_or_404
from app.utils.number_generator import generate_sequential_no

_OPEN_PO_STATUSES = {
    "SUBMITTED",
    "APPROVED",
    "ORDERED",
    "CONFIRMED",
    "PARTIAL",
    "PARTIAL_RECEIVED",
    "IN_TRANSIT",
}


class MobileShortageExpediteService:
    """缺料上报并联动采购催料"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id

    def expedite(
        self, payload: ShortageExpediteRequest, current_user: User
    ) -> ShortageExpediteResponse:
        project = get_or_404(self.db, Project, payload.project_id, "项目不存在")
        self._assert_tenant(project.tenant_id if hasattr(project, "tenant_id") else None)

        material = get_or_404(self.db, Material, payload.material_id, "物料不存在")
        self._assert_tenant(getattr(material, "tenant_id", None))

        work_order = None
        if payload.work_order_id:
            work_order = get_or_404(
                self.db, WorkOrder, payload.work_order_id, "工单不存在"
            )
            self._assert_tenant(getattr(work_order, "tenant_id", None))
            if work_order.project_id and work_order.project_id != payload.project_id:
                raise HTTPException(
                    status_code=400, detail="工单不属于指定项目"
                )

        urgent = self._normalize_urgent(payload.urgent_level)
        required_qty = payload.required_qty or payload.shortage_qty

        report = ShortageReport(
            report_no=self._gen_shortage_no(),
            project_id=payload.project_id,
            machine_id=payload.machine_id,
            work_order_id=payload.work_order_id,
            material_id=material.id,
            material_code=material.material_code,
            material_name=material.material_name,
            required_qty=required_qty,
            shortage_qty=payload.shortage_qty,
            urgent_level=urgent,
            status="REPORTED",
            reporter_id=current_user.id,
            report_time=datetime.now(),
            report_location=payload.report_location,
            remark=payload.remark,
            tenant_id=self.tenant_id or getattr(current_user, "tenant_id", None),
        )
        self.db.add(report)
        self.db.flush()

        po, purchaser = self._resolve_open_purchase_order(
            material_id=material.id,
            project_id=payload.project_id,
            purchase_order_id=payload.purchase_order_id,
        )

        expedite_record = ExpediteRecord(
            tenant_id=self.tenant_id or getattr(current_user, "tenant_id", None),
            material_id=material.id,
            material_code=material.material_code,
            material_name=material.material_name,
            supplier_id=po.supplier_id if po else None,
            purchase_order_id=po.id if po else None,
            project_id=payload.project_id,
            expedite_type="AUTO",
            urgency_level=self._to_expedite_urgency(urgent),
            shortage_qty=payload.shortage_qty,
            required_date=payload.expected_arrival_date or date.today(),
            notify_method="SYSTEM",
            notify_content=self._build_notify_content(
                material, payload.shortage_qty, work_order, po
            ),
            notify_status="PENDING",
            status="PENDING",
            created_by=current_user.id,
            remark=payload.remark,
        )
        self.db.add(expedite_record)
        self.db.flush()

        request = MobileWorkshopExpediteRequest(
            tenant_id=self.tenant_id or getattr(current_user, "tenant_id", None),
            request_no=self._gen_expedite_no(),
            shortage_report_id=report.id,
            expedite_record_id=expedite_record.id,
            work_order_id=payload.work_order_id,
            project_id=payload.project_id,
            material_id=material.id,
            material_code=material.material_code,
            material_name=material.material_name,
            shortage_qty=payload.shortage_qty,
            expected_arrival_date=payload.expected_arrival_date,
            purchase_order_id=po.id if po else None,
            purchase_order_no=po.order_no if po else None,
            purchaser_id=purchaser.id if purchaser else None,
            purchaser_name=(
                (purchaser.real_name or purchaser.username) if purchaser else None
            ),
            urgency_level=urgent,
            status="PENDING",
            notify_status="PENDING",
            remark=payload.remark,
            created_by=current_user.id,
        )
        self.db.add(request)
        self.db.flush()

        notify_status = self._notify_purchaser(
            purchaser=purchaser,
            current_user=current_user,
            material=material,
            shortage_qty=payload.shortage_qty,
            work_order=work_order,
            po=po,
            request_no=request.request_no,
        )
        request.notify_status = notify_status
        request.status = "NOTIFIED" if notify_status == "SENT" else "PENDING"
        expedite_record.notify_status = notify_status
        if notify_status == "SENT":
            expedite_record.notify_sent_at = datetime.now()
            expedite_record.status = "IN_PROGRESS"

        self.db.commit()
        self.db.refresh(report)
        self.db.refresh(request)
        self.db.refresh(expedite_record)

        return ShortageExpediteResponse(
            shortage_report_id=report.id,
            shortage_report_no=report.report_no,
            expedite_request_id=request.id,
            expedite_request_no=request.request_no,
            expedite_record_id=expedite_record.id,
            status=request.status,
            notify_status=request.notify_status,
            material_code=request.material_code,
            material_name=request.material_name,
            shortage_qty=Decimal(str(request.shortage_qty)),
            expected_arrival_date=request.expected_arrival_date,
            purchase_order_id=request.purchase_order_id,
            purchase_order_no=request.purchase_order_no,
            purchaser_id=request.purchaser_id,
            purchaser_name=request.purchaser_name,
            work_order_id=request.work_order_id,
            project_id=request.project_id,
        )

    def list_my_expedites(
        self, current_user: User, status_filter: Optional[str] = None
    ) -> List[ExpediteProgressItem]:
        query = self.db.query(MobileWorkshopExpediteRequest).filter(
            MobileWorkshopExpediteRequest.created_by == current_user.id
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    MobileWorkshopExpediteRequest.tenant_id == self.tenant_id,
                    MobileWorkshopExpediteRequest.tenant_id.is_(None),
                )
            )
        if status_filter:
            query = query.filter(MobileWorkshopExpediteRequest.status == status_filter)
        rows = query.order_by(MobileWorkshopExpediteRequest.id.desc()).all()
        items: List[ExpediteProgressItem] = []
        for row in rows:
            report = (
                self.db.query(ShortageReport)
                .filter(ShortageReport.id == row.shortage_report_id)
                .first()
            )
            items.append(
                ExpediteProgressItem(
                    id=row.id,
                    request_no=row.request_no,
                    shortage_report_id=row.shortage_report_id,
                    shortage_report_no=report.report_no if report else None,
                    material_code=row.material_code,
                    material_name=row.material_name,
                    shortage_qty=Decimal(str(row.shortage_qty)),
                    expected_arrival_date=row.expected_arrival_date,
                    purchase_order_no=row.purchase_order_no,
                    purchaser_name=row.purchaser_name,
                    status=row.status,
                    notify_status=row.notify_status,
                    work_order_id=row.work_order_id,
                    project_id=row.project_id,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                )
            )
        return items

    def get_expedite(self, request_id: int, current_user: User) -> ExpediteProgressItem:
        query = self.db.query(MobileWorkshopExpediteRequest).filter(
            MobileWorkshopExpediteRequest.id == request_id
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    MobileWorkshopExpediteRequest.tenant_id == self.tenant_id,
                    MobileWorkshopExpediteRequest.tenant_id.is_(None),
                )
            )
        row = query.first()
        if not row:
            raise HTTPException(status_code=404, detail="催料记录不存在")
        if (
            row.created_by != current_user.id
            and not getattr(current_user, "is_superuser", False)
        ):
            raise HTTPException(status_code=403, detail="无权查看该催料记录")
        report = (
            self.db.query(ShortageReport)
            .filter(ShortageReport.id == row.shortage_report_id)
            .first()
        )
        return ExpediteProgressItem(
            id=row.id,
            request_no=row.request_no,
            shortage_report_id=row.shortage_report_id,
            shortage_report_no=report.report_no if report else None,
            material_code=row.material_code,
            material_name=row.material_name,
            shortage_qty=Decimal(str(row.shortage_qty)),
            expected_arrival_date=row.expected_arrival_date,
            purchase_order_no=row.purchase_order_no,
            purchaser_name=row.purchaser_name,
            status=row.status,
            notify_status=row.notify_status,
            work_order_id=row.work_order_id,
            project_id=row.project_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _assert_tenant(self, entity_tenant_id: Optional[int]) -> None:
        if self.tenant_id is None or entity_tenant_id is None:
            return
        if entity_tenant_id != self.tenant_id:
            raise HTTPException(status_code=403, detail="跨租户访问被拒绝")

    def _gen_shortage_no(self) -> str:
        return generate_sequential_no(
            db=self.db,
            model_class=ShortageReport,
            no_field="report_no",
            prefix="SR",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
        )

    def _gen_expedite_no(self) -> str:
        return generate_sequential_no(
            db=self.db,
            model_class=MobileWorkshopExpediteRequest,
            no_field="request_no",
            prefix="MX",
            date_format="%y%m%d",
            separator="-",
            seq_length=3,
        )

    def _normalize_urgent(self, value: Optional[str]) -> str:
        mapping = {
            "LOW": "NORMAL",
            "MEDIUM": "NORMAL",
            "HIGH": "URGENT",
            "URGENT": "URGENT",
            "CRITICAL": "CRITICAL",
            "NORMAL": "NORMAL",
        }
        return mapping.get((value or "URGENT").upper(), "URGENT")

    def _to_expedite_urgency(self, urgent: str) -> str:
        return {
            "CRITICAL": "CRITICAL",
            "URGENT": "HIGH",
            "NORMAL": "NORMAL",
        }.get(urgent, "HIGH")

    def _resolve_open_purchase_order(
        self,
        material_id: int,
        project_id: int,
        purchase_order_id: Optional[int],
    ):
        if purchase_order_id:
            po = (
                self.db.query(PurchaseOrder)
                .filter(PurchaseOrder.id == purchase_order_id)
                .first()
            )
            if not po:
                raise HTTPException(status_code=404, detail="采购订单不存在")
            self._assert_tenant(getattr(po, "tenant_id", None))
            purchaser = (
                self.db.query(User).filter(User.id == po.created_by).first()
                if po.created_by
                else None
            )
            return po, purchaser

        query = (
            self.db.query(PurchaseOrder)
            .join(PurchaseOrderItem, PurchaseOrderItem.order_id == PurchaseOrder.id)
            .filter(
                PurchaseOrderItem.material_id == material_id,
                PurchaseOrder.status.in_(list(_OPEN_PO_STATUSES)),
            )
            .order_by(PurchaseOrder.id.desc())
        )
        if self.tenant_id is not None:
            query = query.filter(
                or_(
                    PurchaseOrder.tenant_id == self.tenant_id,
                    PurchaseOrder.tenant_id.is_(None),
                )
            )
        # Prefer same project
        po = query.filter(PurchaseOrder.project_id == project_id).first()
        if not po:
            po = query.first()
        purchaser = None
        if po and po.created_by:
            purchaser = self.db.query(User).filter(User.id == po.created_by).first()
        return po, purchaser

    def _build_notify_content(self, material, shortage_qty, work_order, po) -> str:
        parts = [
            f"移动端缺料催采：{material.material_code} {material.material_name}",
            f"急需数量={shortage_qty}",
        ]
        if work_order:
            parts.append(f"工单={work_order.work_order_no}")
        if po:
            parts.append(f"未清采购订单={po.order_no}")
        return "；".join(parts)

    def _notify_purchaser(
        self,
        purchaser: Optional[User],
        current_user: User,
        material: Material,
        shortage_qty,
        work_order: Optional[WorkOrder],
        po: Optional[PurchaseOrder],
        request_no: str,
    ) -> str:
        if not purchaser:
            return "SKIPPED"
        try:
            content = self._build_notify_content(
                material, shortage_qty, work_order, po
            )
            notification = Notification(
                tenant_id=self.tenant_id or getattr(current_user, "tenant_id", None),
                user_id=purchaser.id,
                notification_type="ALERT",
                source_type="mobile_workshop_expedite",
                title=f"车间催料 {request_no}",
                content=content,
                priority="HIGH",
                is_read=False,
            )
            self.db.add(notification)
            self.db.flush()
            return "SENT"
        except Exception:
            return "FAILED"
