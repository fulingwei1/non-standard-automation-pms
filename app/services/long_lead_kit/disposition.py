# -*- coding: utf-8 -*-
"""缺料处置闭环：工程替代料评审 / 紧急加急审批。"""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.long_lead_kit import (
    LongLeadAlternativePlan,
    LongLeadBottleneckItem,
    LongLeadDisposition,
)
from app.models.material import BomItem, Material
from app.models.project.financial import ProjectCost
from app.services.long_lead_kit.helpers import tenant_filter, to_decimal

VALID_TYPES = ("SUBSTITUTE", "EXPEDITE")
VALID_STATUSES = ("PENDING", "APPROVED", "REJECTED", "APPLIED")


def _gen_disposition_no(db: Session, tenant_id: Optional[int], dtype: str) -> str:
    today = date.today().strftime("%Y%m%d")
    prefix = f"LD{dtype[:3]}{today}"
    query = db.query(LongLeadDisposition).filter(
        LongLeadDisposition.disposition_no.like(f"{prefix}%")
    )
    query = tenant_filter(query, LongLeadDisposition, tenant_id)
    return f"{prefix}{query.count() + 1:04d}"


def _get_bottleneck(
    db: Session, item_id: Optional[int], tenant_id: Optional[int]
) -> Optional[LongLeadBottleneckItem]:
    if not item_id:
        return None
    query = db.query(LongLeadBottleneckItem).filter(LongLeadBottleneckItem.id == item_id)
    query = tenant_filter(query, LongLeadBottleneckItem, tenant_id)
    item = query.first()
    if not item:
        raise HTTPException(status_code=404, detail="缺料项不存在")
    return item


def create_disposition(
    db: Session,
    *,
    disposition_type: str,
    project_id: int,
    material_id: int,
    bottleneck_item_id: Optional[int] = None,
    bom_item_id: Optional[int] = None,
    workstation_code: Optional[str] = None,
    traffic_light: Optional[str] = None,
    alternative_material_id: Optional[int] = None,
    alternative_material_code: Optional[str] = None,
    alternative_material_name: Optional[str] = None,
    tech_impact: Optional[str] = None,
    expedite_method: Optional[str] = None,
    expedite_fee: Optional[float] = None,
    new_eta: Optional[date] = None,
    reason: Optional[str] = None,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadDisposition:
    dtype = disposition_type.upper()
    if dtype not in VALID_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="处置类型须为 SUBSTITUTE 或 EXPEDITE",
        )

    bn = _get_bottleneck(db, bottleneck_item_id, tenant_id)
    if bn:
        project_id = bn.project_id
        material_id = bn.material_id
        bom_item_id = bom_item_id or bn.bom_item_id
        traffic_light = traffic_light or bn.traffic_light
        workstation_code = workstation_code or bn.assembly_stage_code

    material = db.query(Material).filter(Material.id == material_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="物料不存在")

    if dtype == "SUBSTITUTE":
        if alternative_material_id:
            alt = (
                db.query(Material)
                .filter(Material.id == alternative_material_id)
                .first()
            )
            if not alt:
                raise HTTPException(status_code=404, detail="替代物料不存在")
            alternative_material_code = alternative_material_code or alt.material_code
            alternative_material_name = alternative_material_name or alt.material_name
        if not (alternative_material_id or alternative_material_code or alternative_material_name):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="替代料评审需指定替代物料/品牌型号",
            )
    else:
        if not new_eta:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="紧急加急审批需填报提速后新 ETA",
            )

    disp = LongLeadDisposition(
        tenant_id=tenant_id,
        disposition_no=_gen_disposition_no(db, tenant_id, dtype),
        disposition_type=dtype,
        project_id=project_id,
        bottleneck_item_id=bottleneck_item_id,
        material_id=material_id,
        bom_item_id=bom_item_id,
        workstation_code=workstation_code,
        traffic_light=traffic_light,
        alternative_material_id=alternative_material_id,
        alternative_material_code=alternative_material_code,
        alternative_material_name=alternative_material_name,
        tech_impact=tech_impact,
        expedite_method=expedite_method,
        expedite_fee=to_decimal(expedite_fee or 0),
        new_eta=new_eta,
        status="PENDING",
        reason=reason,
        requested_by=user_id,
    )
    db.add(disp)

    # 同步起草替代方案记录，便于看板展示
    if dtype == "SUBSTITUTE" and bottleneck_item_id:
        plan = LongLeadAlternativePlan(
            tenant_id=tenant_id,
            bottleneck_item_id=bottleneck_item_id,
            project_id=project_id,
            original_material_id=material_id,
            alternative_material_id=alternative_material_id,
            alternative_material_code=alternative_material_code,
            alternative_material_name=alternative_material_name,
            expected_arrival_date=new_eta,
            status="PROPOSED",
            description=tech_impact or reason,
            created_by=user_id,
        )
        db.add(plan)
        db.flush()
        disp.alternative_plan_id = plan.id
        if bn:
            parts = [
                alternative_material_code or "",
                alternative_material_name or "",
            ]
            bn.alternative_plan = " / ".join([p for p in parts if p]) or reason

    db.commit()
    db.refresh(disp)
    return disp


def get_disposition(
    db: Session, disposition_id: int, tenant_id: Optional[int] = None
) -> LongLeadDisposition:
    query = db.query(LongLeadDisposition).filter(LongLeadDisposition.id == disposition_id)
    query = tenant_filter(query, LongLeadDisposition, tenant_id)
    disp = query.first()
    if not disp:
        raise HTTPException(status_code=404, detail="处置单不存在")
    return disp


def list_dispositions(
    db: Session,
    *,
    tenant_id: Optional[int] = None,
    project_id: Optional[int] = None,
    disposition_type: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> List[LongLeadDisposition]:
    query = db.query(LongLeadDisposition)
    query = tenant_filter(query, LongLeadDisposition, tenant_id)
    if project_id:
        query = query.filter(LongLeadDisposition.project_id == project_id)
    if disposition_type:
        query = query.filter(
            LongLeadDisposition.disposition_type == disposition_type.upper()
        )
    if status_filter:
        query = query.filter(LongLeadDisposition.status == status_filter.upper())
    return query.order_by(LongLeadDisposition.id.desc()).all()


def _apply_substitute(db: Session, disp: LongLeadDisposition) -> None:
    """审批通过后：更新 BOM 需求物料，标记替代方案已应用。"""
    if disp.bom_item_id and disp.alternative_material_id:
        bom_item = db.query(BomItem).filter(BomItem.id == disp.bom_item_id).first()
        alt = (
            db.query(Material)
            .filter(Material.id == disp.alternative_material_id)
            .first()
        )
        if bom_item and alt:
            bom_item.material_id = alt.id
            bom_item.material_code = alt.material_code
            bom_item.material_name = alt.material_name
            if getattr(alt, "specification", None):
                bom_item.specification = alt.specification

    if disp.alternative_plan_id:
        plan = (
            db.query(LongLeadAlternativePlan)
            .filter(LongLeadAlternativePlan.id == disp.alternative_plan_id)
            .first()
        )
        if plan:
            plan.status = "APPLIED"

    if disp.bottleneck_item_id:
        bn = (
            db.query(LongLeadBottleneckItem)
            .filter(LongLeadBottleneckItem.id == disp.bottleneck_item_id)
            .first()
        )
        if bn and disp.alternative_material_id:
            bn.material_id = disp.alternative_material_id
            bn.material_code = disp.alternative_material_code or bn.material_code
            bn.material_name = disp.alternative_material_name or bn.material_name
            bn.alternative_plan = (
                f"已应用替代: {disp.alternative_material_code or ''} "
                f"{disp.alternative_material_name or ''}"
            ).strip()


def _apply_expedite(db: Session, disp: LongLeadDisposition) -> Optional[int]:
    """审批通过后：回写 ETA，并把加急费记入项目采购成本。"""
    if disp.bottleneck_item_id and disp.new_eta:
        bn = (
            db.query(LongLeadBottleneckItem)
            .filter(LongLeadBottleneckItem.id == disp.bottleneck_item_id)
            .first()
        )
        if bn:
            bn.eta = disp.new_eta
            bn.promised_date = disp.new_eta

    if disp.bom_item_id and disp.new_eta:
        bom_item = db.query(BomItem).filter(BomItem.id == disp.bom_item_id).first()
        if bom_item:
            bom_item.expected_arrival_date = disp.new_eta

    fee = to_decimal(disp.expedite_fee)
    if fee <= 0:
        return None

    cost = ProjectCost(
        tenant_id=disp.tenant_id,
        project_id=disp.project_id,
        cost_type="PURCHASE",
        cost_category="EXPEDITE",
        cost_basis="ACTUAL",
        source_module="long_lead_kit",
        source_type="LONG_LEAD_EXPEDITE",
        source_id=disp.id,
        source_no=disp.disposition_no,
        amount=fee,
        cost_date=date.today(),
        description=(
            f"长交期加急费({disp.expedite_method or '加急'}): "
            f"{disp.reason or disp.disposition_no}"
        ),
        created_by=disp.approved_by or disp.requested_by,
    )
    db.add(cost)
    db.flush()
    return cost.id


def decide_disposition(
    db: Session,
    disposition_id: int,
    *,
    approve: bool,
    comment: Optional[str] = None,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
) -> LongLeadDisposition:
    disp = get_disposition(db, disposition_id, tenant_id)
    if disp.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"处置单状态为 {disp.status}，不可审批",
        )

    disp.approved_by = user_id
    disp.approved_at = datetime.utcnow()
    disp.approval_comment = comment

    if not approve:
        disp.status = "REJECTED"
        if disp.alternative_plan_id:
            plan = (
                db.query(LongLeadAlternativePlan)
                .filter(LongLeadAlternativePlan.id == disp.alternative_plan_id)
                .first()
            )
            if plan:
                plan.status = "REJECTED"
        db.commit()
        db.refresh(disp)
        return disp

    if disp.disposition_type == "SUBSTITUTE":
        _apply_substitute(db, disp)
    else:
        cost_id = _apply_expedite(db, disp)
        if cost_id:
            disp.project_cost_id = cost_id

    disp.status = "APPLIED"
    db.commit()
    db.refresh(disp)
    return disp
