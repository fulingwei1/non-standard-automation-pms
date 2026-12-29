# -*- coding: utf-8 -*-
"""外协/供应商换图签收确认服务。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.impact import EcnAffectedMaterial, EcnAffectedOrder
from app.models.ecn.supplier_notice import (
    NOTICE_ACKNOWLEDGED,
    NOTICE_CANCELLED,
    NOTICE_DRAFT,
    NOTICE_OVERDUE,
    NOTICE_SENT,
    EcnSupplierChangeNotice,
)
from app.models.purchase import PurchaseOrder
from app.utils.number_generator import generate_sequential_no


class SupplierNoticeService:
    """供应商换图签收确认闭环。"""

    DEFAULT_ACK_DAYS = 3

    def __init__(self, db: Session):
        self.db = db

    def _get_ecn(self, ecn_id: int) -> Ecn:
        ecn = self.db.query(Ecn).filter(Ecn.id == ecn_id).first()
        if not ecn:
            raise ValueError(f"ECN {ecn_id} 不存在")
        return ecn

    def _tenant_filter(self, query, tenant_id: Optional[int]):
        if tenant_id is None:
            return query
        return query.filter(
            (EcnSupplierChangeNotice.tenant_id == tenant_id)
            | (EcnSupplierChangeNotice.tenant_id.is_(None))
        )

    def _serialize(self, notice: EcnSupplierChangeNotice) -> Dict[str, Any]:
        return {
            "id": notice.id,
            "tenant_id": notice.tenant_id,
            "notice_no": notice.notice_no,
            "ecn_id": notice.ecn_id,
            "supplier_id": notice.supplier_id,
            "supplier_name": notice.supplier_name,
            "purchase_order_id": notice.purchase_order_id,
            "purchase_order_no": notice.purchase_order_no,
            "outsourcing_order_id": notice.outsourcing_order_id,
            "outsourcing_order_no": notice.outsourcing_order_no,
            "material_id": notice.material_id,
            "material_code": notice.material_code,
            "material_name": notice.material_name,
            "old_drawing_version": notice.old_drawing_version,
            "new_drawing_version": notice.new_drawing_version,
            "drawing_no": notice.drawing_no,
            "status": notice.status,
            "sent_at": notice.sent_at.isoformat() if notice.sent_at else None,
            "due_at": notice.due_at.isoformat() if notice.due_at else None,
            "acknowledged_at": (
                notice.acknowledged_at.isoformat() if notice.acknowledged_at else None
            ),
            "acknowledged_by_name": notice.acknowledged_by_name,
            "ack_remark": notice.ack_remark,
            "stop_old_effective_at": (
                notice.stop_old_effective_at.isoformat()
                if notice.stop_old_effective_at
                else None
            ),
            "start_new_effective_at": (
                notice.start_new_effective_at.isoformat()
                if notice.start_new_effective_at
                else None
            ),
            "created_by": notice.created_by,
            "remark": notice.remark,
        }

    def _refresh_overdue(self, notices: List[EcnSupplierChangeNotice]) -> None:
        now = datetime.now()
        changed = False
        for n in notices:
            if n.status == NOTICE_SENT and n.due_at and n.due_at < now:
                n.status = NOTICE_OVERDUE
                changed = True
        if changed:
            self.db.commit()

    def create_notice(
        self,
        ecn_id: int,
        *,
        user_id: int,
        tenant_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        supplier_name: Optional[str] = None,
        purchase_order_id: Optional[int] = None,
        purchase_order_no: Optional[str] = None,
        outsourcing_order_id: Optional[int] = None,
        outsourcing_order_no: Optional[str] = None,
        material_id: Optional[int] = None,
        material_code: Optional[str] = None,
        material_name: Optional[str] = None,
        old_drawing_version: Optional[str] = None,
        new_drawing_version: Optional[str] = None,
        drawing_no: Optional[str] = None,
        remark: Optional[str] = None,
        auto_send: bool = False,
        ack_days: int = DEFAULT_ACK_DAYS,
    ) -> Dict[str, Any]:
        ecn = self._get_ecn(ecn_id)
        notice_no = generate_sequential_no(
            self.db, EcnSupplierChangeNotice, "notice_no", "SCN", date_format="%y%m%d"
        )
        notice = EcnSupplierChangeNotice(
            tenant_id=tenant_id if tenant_id is not None else ecn.tenant_id,
            notice_no=notice_no,
            ecn_id=ecn_id,
            supplier_id=supplier_id,
            supplier_name=supplier_name,
            purchase_order_id=purchase_order_id,
            purchase_order_no=purchase_order_no,
            outsourcing_order_id=outsourcing_order_id,
            outsourcing_order_no=outsourcing_order_no,
            material_id=material_id,
            material_code=material_code,
            material_name=material_name,
            old_drawing_version=old_drawing_version,
            new_drawing_version=new_drawing_version,
            drawing_no=drawing_no,
            status=NOTICE_DRAFT,
            created_by=user_id,
            remark=remark,
        )
        self.db.add(notice)
        self.db.flush()
        if auto_send:
            self._mark_sent(notice, ack_days=ack_days)
        self.db.commit()
        self.db.refresh(notice)
        return self._serialize(notice)

    def _lookup_po(self, order_id: int) -> Optional[PurchaseOrder]:
        return self.db.query(PurchaseOrder).filter(PurchaseOrder.id == order_id).first()

    def auto_generate_from_ecn(
        self,
        ecn_id: int,
        *,
        user_id: int,
        tenant_id: Optional[int] = None,
        auto_send: bool = False,
    ) -> Dict[str, Any]:
        """按受影响采购/外协订单自动生成签收通知单。"""
        ecn = self._get_ecn(ecn_id)
        orders = (
            self.db.query(EcnAffectedOrder)
            .filter(EcnAffectedOrder.ecn_id == ecn_id)
            .all()
        )
        materials = (
            self.db.query(EcnAffectedMaterial)
            .filter(EcnAffectedMaterial.ecn_id == ecn_id)
            .all()
        )
        primary_mat = materials[0] if materials else None
        created: List[Dict[str, Any]] = []

        for order in orders:
            if order.order_type not in ("PURCHASE", "OUTSOURCING"):
                continue
            supplier_id = None
            supplier_name = None
            if order.order_type == "PURCHASE":
                po = self._lookup_po(order.order_id)
                if po:
                    supplier_id = getattr(po, "vendor_id", None) or getattr(
                        po, "supplier_id", None
                    )
                    supplier_name = getattr(po, "vendor_name", None) or getattr(
                        po, "supplier_name", None
                    )

            old_ver = (
                primary_mat.old_specification if primary_mat else None
            ) or "PREV"
            new_ver = (
                primary_mat.new_specification if primary_mat else None
            ) or "NEW"

            payload: Dict[str, Any] = {
                "supplier_id": supplier_id,
                "supplier_name": supplier_name,
                "material_id": primary_mat.material_id if primary_mat else None,
                "material_code": primary_mat.material_code if primary_mat else None,
                "material_name": primary_mat.material_name if primary_mat else None,
                "old_drawing_version": old_ver,
                "new_drawing_version": new_ver,
                "auto_send": auto_send,
            }
            if order.order_type == "PURCHASE":
                payload["purchase_order_id"] = order.order_id
                payload["purchase_order_no"] = order.order_no
            else:
                payload["outsourcing_order_id"] = order.order_id
                payload["outsourcing_order_no"] = order.order_no

            created.append(
                self.create_notice(
                    ecn_id,
                    user_id=user_id,
                    tenant_id=tenant_id if tenant_id is not None else ecn.tenant_id,
                    **payload,
                )
            )

        if not created and materials:
            for mat in materials:
                created.append(
                    self.create_notice(
                        ecn_id,
                        user_id=user_id,
                        tenant_id=tenant_id if tenant_id is not None else ecn.tenant_id,
                        material_id=mat.material_id,
                        material_code=mat.material_code,
                        material_name=mat.material_name,
                        old_drawing_version=mat.old_specification or "PREV",
                        new_drawing_version=mat.new_specification or "NEW",
                        auto_send=auto_send,
                    )
                )

        return {"ecn_id": ecn_id, "created_count": len(created), "items": created}

    def _mark_sent(self, notice: EcnSupplierChangeNotice, *, ack_days: int) -> None:
        now = datetime.now()
        notice.status = NOTICE_SENT
        notice.sent_at = now
        notice.due_at = now + timedelta(days=max(ack_days, 1))

    def send_notice(
        self, notice_id: int, *, ack_days: int = DEFAULT_ACK_DAYS
    ) -> Dict[str, Any]:
        notice = (
            self.db.query(EcnSupplierChangeNotice)
            .filter(EcnSupplierChangeNotice.id == notice_id)
            .first()
        )
        if not notice:
            raise ValueError(f"通知单 {notice_id} 不存在")
        if notice.status not in (NOTICE_DRAFT, NOTICE_OVERDUE, NOTICE_SENT):
            raise ValueError(f"当前状态 {notice.status} 不可发送")
        self._mark_sent(notice, ack_days=ack_days)
        self.db.commit()
        self.db.refresh(notice)
        return self._serialize(notice)

    def acknowledge(
        self,
        notice_id: int,
        *,
        acknowledged_by_name: str,
        ack_remark: Optional[str] = None,
        stop_old_effective_at: Optional[datetime] = None,
        start_new_effective_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        notice = (
            self.db.query(EcnSupplierChangeNotice)
            .filter(EcnSupplierChangeNotice.id == notice_id)
            .first()
        )
        if not notice:
            raise ValueError(f"通知单 {notice_id} 不存在")
        if notice.status not in (NOTICE_SENT, NOTICE_OVERDUE):
            raise ValueError(f"当前状态 {notice.status} 不可签收")
        now = datetime.now()
        notice.status = NOTICE_ACKNOWLEDGED
        notice.acknowledged_at = now
        notice.acknowledged_by_name = acknowledged_by_name
        notice.ack_remark = ack_remark
        notice.stop_old_effective_at = stop_old_effective_at or now
        notice.start_new_effective_at = start_new_effective_at or now
        self.db.commit()
        self.db.refresh(notice)
        return self._serialize(notice)

    def cancel_notice(
        self, notice_id: int, *, remark: Optional[str] = None
    ) -> Dict[str, Any]:
        notice = (
            self.db.query(EcnSupplierChangeNotice)
            .filter(EcnSupplierChangeNotice.id == notice_id)
            .first()
        )
        if not notice:
            raise ValueError(f"通知单 {notice_id} 不存在")
        if notice.status == NOTICE_ACKNOWLEDGED:
            raise ValueError("已签收的通知单不可取消")
        notice.status = NOTICE_CANCELLED
        if remark:
            notice.remark = remark
        self.db.commit()
        self.db.refresh(notice)
        return self._serialize(notice)

    def list_by_ecn(
        self, ecn_id: int, *, tenant_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        self._get_ecn(ecn_id)
        query = self.db.query(EcnSupplierChangeNotice).filter(
            EcnSupplierChangeNotice.ecn_id == ecn_id
        )
        query = self._tenant_filter(query, tenant_id)
        notices = query.order_by(EcnSupplierChangeNotice.id.desc()).all()
        self._refresh_overdue(notices)
        return [self._serialize(n) for n in notices]

    def list_pending_ack(
        self,
        *,
        tenant_id: Optional[int] = None,
        include_overdue: bool = True,
    ) -> Dict[str, Any]:
        statuses = [NOTICE_SENT]
        if include_overdue:
            statuses.append(NOTICE_OVERDUE)
        query = self.db.query(EcnSupplierChangeNotice).filter(
            EcnSupplierChangeNotice.status.in_(statuses)
        )
        query = self._tenant_filter(query, tenant_id)
        notices = query.order_by(EcnSupplierChangeNotice.due_at.asc()).all()
        self._refresh_overdue(notices)
        notices = query.order_by(EcnSupplierChangeNotice.due_at.asc()).all()
        items = [self._serialize(n) for n in notices]
        overdue_count = sum(1 for i in items if i["status"] == NOTICE_OVERDUE)
        return {
            "total": len(items),
            "overdue_count": overdue_count,
            "items": items,
        }
