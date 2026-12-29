# -*- coding: utf-8 -*-
"""外协来料检验（IQC）登记与不合格处置闭环。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.outsourcing_iqc import (
    OutsourcingIqcDisposition,
    OutsourcingIqcInspection,
)
from app.models.user import User
from app.services.outsourcing_iqc import codes, constants as C
from app.services.outsourcing_iqc.query_utils import (
    apply_tenant,
    load_order,
    tenant_id_of,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _money(value) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _derive_inspect_result(
    inspect_qty: Decimal, qualified: Decimal, rejected: Decimal
) -> str:
    """由已校验数量推导检验结论，避免显式 PASS 掩盖不合格。"""
    if rejected <= 0 and qualified >= inspect_qty:
        return C.RESULT_PASS
    if rejected >= inspect_qty:
        return C.RESULT_FAIL
    if rejected > 0:
        return C.RESULT_PARTIAL
    return C.RESULT_PENDING


class IqcService:
    """IQC 检验与处置服务。"""

    def __init__(self, db: Session):
        self.db = db

    def create_inspection(self, data: Any, user: User) -> OutsourcingIqcInspection:
        order = load_order(self.db, data.order_id, user)
        if order.project_id != data.project_id:
            raise HTTPException(400, "项目与外协订单不一致")
        if order.vendor_id != data.vendor_id:
            raise HTTPException(400, "外协商与订单不一致")

        inspect_qty = _money(data.inspect_qty)
        qualified = _money(data.qualified_qty)
        rejected = _money(data.rejected_qty)
        if inspect_qty <= 0:
            raise HTTPException(422, "检验数量必须大于 0")
        if qualified + rejected > inspect_qty:
            raise HTTPException(422, "合格数+不合格数不能超过检验数量")

        derived = _derive_inspect_result(inspect_qty, qualified, rejected)
        explicit = (getattr(data, "inspect_result", None) or "").upper()
        if explicit and explicit not in C.IQC_RESULTS:
            raise HTTPException(422, f"无效检验结论: {explicit}")
        if explicit and explicit != C.RESULT_PENDING and explicit != derived:
            raise HTTPException(422, "检验结论与合格/不合格数量不一致")
        result = derived

        defect = getattr(data, "defect_category", None)
        if rejected > 0 and defect and defect not in C.DEFECT_CATEGORIES:
            raise HTTPException(422, f"无效不良分类: {defect}")
        if rejected > 0 and not defect:
            raise HTTPException(422, "存在不合格数时必须填写不良原因分类")

        row = OutsourcingIqcInspection(
            tenant_id=tenant_id_of(user),
            inspection_no=codes.generate_iqc_no(self.db),
            order_id=order.id,
            delivery_id=getattr(data, "delivery_id", None),
            track_id=getattr(data, "track_id", None),
            project_id=order.project_id,
            vendor_id=order.vendor_id,
            drawing_no=getattr(data, "drawing_no", None),
            drawing_version=getattr(data, "drawing_version", None),
            inspect_qty=inspect_qty,
            qualified_qty=qualified,
            rejected_qty=rejected,
            defect_category=defect,
            defect_description=getattr(data, "defect_description", None),
            inspect_result=result,
            is_first_pass=bool(getattr(data, "is_first_pass", True)),
            inspector_id=user.id,
            inspected_at=_utcnow(),
            status=C.IQC_CONFIRMED,
            remark=getattr(data, "remark", None),
            created_by=user.id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_inspection(self, inspection_id: int, user: User) -> OutsourcingIqcInspection:
        row = (
            apply_tenant(
                self.db.query(OutsourcingIqcInspection),
                OutsourcingIqcInspection,
                user,
            )
            .filter(OutsourcingIqcInspection.id == inspection_id)
            .first()
        )
        if not row:
            raise HTTPException(404, "来料检验单不存在")
        return row

    def list_inspections(
        self,
        user: User,
        pagination,
        *,
        keyword: Optional[str] = None,
        vendor_id: Optional[int] = None,
        project_id: Optional[int] = None,
        order_id: Optional[int] = None,
        inspect_result: Optional[str] = None,
    ) -> Dict[str, Any]:
        query = apply_tenant(
            self.db.query(OutsourcingIqcInspection),
            OutsourcingIqcInspection,
            user,
        )
        if vendor_id is not None:
            query = query.filter(OutsourcingIqcInspection.vendor_id == vendor_id)
        if project_id is not None:
            query = query.filter(OutsourcingIqcInspection.project_id == project_id)
        if order_id is not None:
            query = query.filter(OutsourcingIqcInspection.order_id == order_id)
        if inspect_result:
            query = query.filter(OutsourcingIqcInspection.inspect_result == inspect_result)
        query = apply_keyword_filter(
            query,
            OutsourcingIqcInspection,
            keyword,
            ["inspection_no", "drawing_no", "drawing_version", "defect_category"],
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(desc(OutsourcingIqcInspection.id)),
            pagination.offset,
            pagination.limit,
        ).all()
        return {
            "items": rows,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        }

    def create_disposition(self, inspection_id: int, data: Any, user: User) -> OutsourcingIqcDisposition:
        inspection = self.get_inspection(inspection_id, user)
        if inspection.inspect_result == C.RESULT_PASS:
            raise HTTPException(400, "合格检验单无需不合格处置")
        if inspection.rejected_qty <= 0:
            raise HTTPException(400, "无不合格数量，不可创建处置")
        if inspection.disposition:
            raise HTTPException(409, "该检验单已存在处置记录")

        disp_type = (data.disposition_type or "").upper()
        if disp_type not in C.DISPOSITIONS:
            raise HTTPException(422, f"无效处置类型: {disp_type}")

        cost_party = (getattr(data, "cost_party", None) or "").upper() or None
        if cost_party and cost_party not in C.COST_PARTIES:
            raise HTTPException(422, f"无效责任方: {cost_party}")

        cost_amount = _money(getattr(data, "cost_amount", 0))
        rework_cost = _money(getattr(data, "rework_cost", 0))
        supplier_share = _money(getattr(data, "supplier_share_amount", None))
        if cost_party == C.PARTY_SUPPLIER:
            supplier_share = cost_amount if supplier_share <= 0 else supplier_share
        elif cost_party == C.PARTY_INTERNAL:
            supplier_share = Decimal("0.00")
        elif cost_party == C.PARTY_SHARED and supplier_share <= 0:
            supplier_share = (cost_amount / 2).quantize(Decimal("0.01"))

        disp = OutsourcingIqcDisposition(
            tenant_id=inspection.tenant_id,
            disposition_no=codes.generate_disposition_no(self.db),
            inspection_id=inspection.id,
            disposition_type=disp_type,
            deviation_note=getattr(data, "deviation_note", None),
            rework_requirement=getattr(data, "rework_requirement", None),
            rework_due_date=getattr(data, "rework_due_date", None),
            rework_cost=rework_cost,
            cost_amount=cost_amount,
            cost_party=cost_party,
            supplier_share_amount=supplier_share,
            status=C.DISP_PENDING,
            remark=getattr(data, "remark", None),
            created_by=user.id,
        )

        if disp_type == C.DISP_CONCESSION:
            if not (disp.deviation_note or "").strip():
                raise HTTPException(422, "让步接收必须填写偏离说明")
            # 待工程审批后方可放行
            disp.status = C.DISP_PENDING
        elif disp_type == C.DISP_SUPPLIER_REWORK:
            if not (disp.rework_requirement or "").strip():
                raise HTTPException(422, "供应商返工必须填写返工要求")
            if not disp.rework_due_date:
                raise HTTPException(422, "供应商返工必须填写预计返工交期")
            disp.status = C.DISP_EXECUTED
        elif disp_type == C.DISP_RETURN_REPLACE:
            disp.urgent_order_no = codes.generate_urgent_order_no(self.db)
            disp.urgent_priority = C.URGENT_HIGH
            disp.status = C.DISP_EXECUTED

        if not cost_party:
            raise HTTPException(422, "必须明确成本责任方")

        self.db.add(disp)
        self.db.commit()
        self.db.refresh(disp)
        return disp

    def approve_concession(
        self,
        disposition_id: int,
        user: User,
        *,
        engineering_sign: str,
        remark: Optional[str] = None,
    ) -> OutsourcingIqcDisposition:
        """让步接收工程技术审批放行。"""
        disp = (
            apply_tenant(
                self.db.query(OutsourcingIqcDisposition),
                OutsourcingIqcDisposition,
                user,
            )
            .filter(OutsourcingIqcDisposition.id == disposition_id)
            .first()
        )
        if not disp:
            raise HTTPException(404, "处置单不存在")
        if disp.disposition_type != C.DISP_CONCESSION:
            raise HTTPException(400, "仅让步接收需要工程审批")
        if disp.status != C.DISP_PENDING:
            raise HTTPException(400, "处置单状态不可审批")
        if not (engineering_sign or "").strip():
            raise HTTPException(422, "让步接收必须填写工程审批签字留痕")

        disp.engineering_approver_id = user.id
        disp.engineering_approved_at = _utcnow()
        disp.engineering_sign = engineering_sign.strip()
        disp.status = C.DISP_APPROVED
        if remark:
            disp.remark = remark
        self.db.commit()
        self.db.refresh(disp)
        return disp

    def serialize_inspection(self, row: OutsourcingIqcInspection) -> Dict[str, Any]:
        disp = row.disposition
        return {
            "id": row.id,
            "tenant_id": row.tenant_id,
            "inspection_no": row.inspection_no,
            "order_id": row.order_id,
            "delivery_id": row.delivery_id,
            "track_id": row.track_id,
            "project_id": row.project_id,
            "vendor_id": row.vendor_id,
            "drawing_no": row.drawing_no,
            "drawing_version": row.drawing_version,
            "inspect_qty": float(row.inspect_qty or 0),
            "qualified_qty": float(row.qualified_qty or 0),
            "rejected_qty": float(row.rejected_qty or 0),
            "defect_category": row.defect_category,
            "defect_description": row.defect_description,
            "inspect_result": row.inspect_result,
            "is_first_pass": bool(row.is_first_pass),
            "status": row.status,
            "remark": row.remark,
            "inspected_at": row.inspected_at.isoformat() if row.inspected_at else None,
            "disposition": self.serialize_disposition(disp) if disp else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    def serialize_disposition(self, disp: OutsourcingIqcDisposition) -> Dict[str, Any]:
        return {
            "id": disp.id,
            "disposition_no": disp.disposition_no,
            "inspection_id": disp.inspection_id,
            "disposition_type": disp.disposition_type,
            "deviation_note": disp.deviation_note,
            "engineering_approver_id": disp.engineering_approver_id,
            "engineering_approved_at": (
                disp.engineering_approved_at.isoformat()
                if disp.engineering_approved_at
                else None
            ),
            "engineering_sign": disp.engineering_sign,
            "rework_requirement": disp.rework_requirement,
            "rework_due_date": (
                disp.rework_due_date.isoformat() if disp.rework_due_date else None
            ),
            "rework_cost": float(disp.rework_cost or 0),
            "urgent_order_no": disp.urgent_order_no,
            "urgent_priority": disp.urgent_priority,
            "cost_amount": float(disp.cost_amount or 0),
            "cost_party": disp.cost_party,
            "supplier_share_amount": float(disp.supplier_share_amount or 0),
            "status": disp.status,
            "remark": disp.remark,
        }
