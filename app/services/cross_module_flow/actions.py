# -*- coding: utf-8 -*-
"""跨模块主干修复与编排动作。"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.business_support import DeliveryOrder
from app.models.production import MaterialRequisition, WorkOrder
from app.models.project import Machine, Project
from app.models.purchase import PurchaseOrder, PurchaseRequest
from app.models.sales import Contract
from app.services.cross_module_flow.constants import INACTIVE_PURCHASE_STATUSES, STAGE_RANK
from app.services.stage_transition_checks import check_s3_to_s4_transition

logger = logging.getLogger(__name__)


def repair_contract_project_links(db: Session, contract_id: int) -> Dict[str, Any]:
    """修复合同↔项目双向外键与金额/交期同步。"""
    contract = db.query(Contract).filter(Contract.id == contract_id).first()
    if not contract:
        return {"success": False, "message": "合同不存在"}

    repaired: list[str] = []
    project = None
    if contract.project_id:
        project = db.query(Project).filter(Project.id == contract.project_id).first()
    if not project:
        project = db.query(Project).filter(Project.contract_id == contract.id).first()
        if project and not contract.project_id:
            contract.project_id = project.id
            repaired.append("contract.project_id")

    if not project:
        return {"success": False, "message": "合同未关联项目"}

    if project.contract_id != contract.id:
        project.contract_id = contract.id
        repaired.append("project.contract_id")

    if contract.contract_amount is not None and project.contract_amount != contract.contract_amount:
        project.contract_amount = contract.contract_amount
        repaired.append("project.contract_amount")

    if contract.signing_date and project.contract_date != contract.signing_date:
        project.contract_date = contract.signing_date
        repaired.append("project.contract_date")

    if not project.contract_no and contract.contract_code:
        project.contract_no = contract.contract_code
        repaired.append("project.contract_no")

    if not project.customer_id and contract.customer_id:
        project.customer_id = contract.customer_id
        repaired.append("project.customer_id")

    return {
        "success": True,
        "repaired_fields": repaired,
        "project_id": project.id,
        "contract_id": contract.id,
    }


def ensure_project_ready_for_bom_release(db: Session, project_id: int) -> Dict[str, Any]:
    """BOM 发布前确保项目至少到达 S4（合同已签则可自动 S3→S4）。"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return {"success": False, "message": "项目不存在"}

    if STAGE_RANK.get(project.stage or "S1", 1) >= 4:
        return {"success": True, "stage": project.stage, "advanced": False}

    can_advance, target, missing = check_s3_to_s4_transition(db, project)
    if project.stage == "S3" and can_advance and target == "S4":
        project.stage = "S4"
        project.status = "ST09"
        db.flush()
        return {
            "success": True,
            "stage": project.stage,
            "advanced": True,
            "from_stage": "S3",
        }

    return {
        "success": False,
        "stage": project.stage,
        "advanced": False,
        "missing_items": missing or ["项目未达到 BOM 发布所需阶段"],
    }


def ensure_sat_draft_after_receive(
    db: Session,
    delivery_order: DeliveryOrder,
    *,
    created_by: Optional[int] = None,
) -> Optional[AcceptanceOrder]:
    """签收后幂等生成 SAT 草稿验收单，打通发货→验收。"""
    if not delivery_order or not delivery_order.project_id:
        return None

    existing = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.project_id == delivery_order.project_id,
            AcceptanceOrder.acceptance_type == "SAT",
        )
        .order_by(AcceptanceOrder.id.desc())
        .first()
    )
    if existing:
        return existing

    project = db.query(Project).filter(Project.id == delivery_order.project_id).first()
    if not project:
        return None

    machine = (
        db.query(Machine)
        .filter(Machine.project_id == project.id)
        .order_by(Machine.id.asc())
        .first()
    )
    project_code = project.project_code or f"P{project.id}"
    order_no = f"SAT-{project_code}-AUTO-{uuid4().hex[:6].upper()}"

    order = AcceptanceOrder(
        order_no=order_no,
        project_id=project.id,
        machine_id=machine.id if machine else None,
        acceptance_type="SAT",
        status="DRAFT",
        planned_date=date.today(),
        location=f"delivery:{delivery_order.delivery_no or delivery_order.id}",
        created_by=created_by,
        conditions=f"auto_created_from_delivery_id={delivery_order.id}",
    )
    db.add(order)
    db.flush()
    logger.info(
        "签收后自动创建 SAT 草稿验收单 %s (project=%s, delivery=%s)",
        order.order_no,
        project.id,
        delivery_order.id,
    )
    return order


def cancel_open_downstream_on_project_cancel(db: Session, project_id: int) -> Dict[str, Any]:
    """项目取消时收口未完结的采购申请/采购单，避免下游孤立流转。"""
    cancelled_prs = (
        db.query(PurchaseRequest)
        .filter(
            PurchaseRequest.project_id == project_id,
            ~PurchaseRequest.status.in_(INACTIVE_PURCHASE_STATUSES),
        )
        .all()
    )
    cancelled_pos = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.project_id == project_id,
            ~PurchaseOrder.status.in_(INACTIVE_PURCHASE_STATUSES),
        )
        .all()
    )
    for pr in cancelled_prs:
        pr.status = "CANCELLED"
    for po in cancelled_pos:
        po.status = "CANCELLED"

    open_wos = (
        db.query(WorkOrder)
        .filter(
            WorkOrder.project_id == project_id,
            ~WorkOrder.status.in_(("COMPLETED", "CANCELLED", "CLOSED")),
        )
        .all()
    )
    for wo in open_wos:
        wo.status = "CANCELLED"

    open_reqs = (
        db.query(MaterialRequisition)
        .filter(
            MaterialRequisition.project_id == project_id,
            ~MaterialRequisition.status.in_(("ISSUED", "COMPLETED", "CANCELLED", "CLOSED")),
        )
        .all()
    )
    for req in open_reqs:
        req.status = "CANCELLED"

    return {
        "success": True,
        "cancelled_purchase_requests": [pr.id for pr in cancelled_prs],
        "cancelled_purchase_orders": [po.id for po in cancelled_pos],
        "cancelled_work_orders": [wo.id for wo in open_wos],
        "cancelled_requisitions": [req.id for req in open_reqs],
    }
