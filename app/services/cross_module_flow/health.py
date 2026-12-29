# -*- coding: utf-8 -*-
"""跨模块主干健康检查。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.business_support import DeliveryOrder
from app.models.material import BomHeader
from app.models.production import MaterialRequisition, WorkOrder
from app.models.project import Project
from app.models.purchase import PurchaseOrder, PurchaseRequest
from app.models.sales import Contract, Quote, QuoteVersion
from app.services.cross_module_flow.constants import INACTIVE_PURCHASE_STATUSES, STAGE_RANK
from app.services.sales.contract.status_service import normalize_contract_status


def resolve_chain_context(
    db: Session,
    *,
    project_id: Optional[int],
    contract_id: Optional[int],
    quote_id: Optional[int],
) -> Dict[str, Any]:
    project = db.query(Project).filter(Project.id == project_id).first() if project_id else None
    contract = db.query(Contract).filter(Contract.id == contract_id).first() if contract_id else None
    quote = db.query(Quote).filter(Quote.id == quote_id).first() if quote_id else None

    if project and not contract:
        if project.contract_id:
            contract = db.query(Contract).filter(Contract.id == project.contract_id).first()
        if not contract:
            contract = db.query(Contract).filter(Contract.project_id == project.id).first()

    if contract and not project and contract.project_id:
        project = db.query(Project).filter(Project.id == contract.project_id).first()

    quote_version = None
    if contract and contract.quote_id:
        quote_version = db.query(QuoteVersion).filter(QuoteVersion.id == contract.quote_id).first()
        if quote_version and not quote:
            quote = db.query(Quote).filter(Quote.id == quote_version.quote_id).first()
    elif quote and quote.current_version_id:
        quote_version = (
            db.query(QuoteVersion).filter(QuoteVersion.id == quote.current_version_id).first()
        )

    return {
        "project": project,
        "contract": contract,
        "quote": quote,
        "quote_version": quote_version,
    }


def check_quote_contract_link(
    db: Session,
    quote: Quote,
    quote_version: QuoteVersion,
    contract: Optional[Contract],
    breaks: List[Dict[str, Any]],
) -> None:
    existing = (
        db.query(Contract)
        .filter(Contract.quote_id == quote_version.id)
        .order_by(Contract.id.asc())
        .all()
    )
    if len(existing) > 1:
        breaks.append(
            {
                "hop": "QUOTE_TO_CONTRACT",
                "code": "DUPLICATE_CONTRACTS",
                "message": f"同一报价版本存在 {len(existing)} 份合同",
                "quote_version_id": quote_version.id,
                "contract_ids": [c.id for c in existing],
            }
        )
    if quote.status in ("APPROVED", "ACCEPTED") and not existing and not contract:
        breaks.append(
            {
                "hop": "QUOTE_TO_CONTRACT",
                "code": "MISSING_CONTRACT",
                "message": "已审定报价尚未转合同",
                "quote_id": quote.id,
            }
        )
    if contract and quote.status == "APPROVED":
        breaks.append(
            {
                "hop": "QUOTE_TO_CONTRACT",
                "code": "QUOTE_STATUS_NOT_SYNCED",
                "message": "合同已创建但报价仍为 APPROVED，应为 ACCEPTED",
                "quote_id": quote.id,
                "contract_id": contract.id,
            }
        )


def check_contract_project_link(
    contract: Contract,
    project: Optional[Project],
    breaks: List[Dict[str, Any]],
) -> None:
    normalized = normalize_contract_status(contract.status)
    if normalized in ("SIGNED", "EXECUTING", "COMPLETED") and not contract.project_id:
        breaks.append(
            {
                "hop": "CONTRACT_TO_PROJECT",
                "code": "MISSING_PROJECT",
                "message": "合同已签署但未关联项目",
                "contract_id": contract.id,
            }
        )
    if contract.project_id and not project:
        breaks.append(
            {
                "hop": "CONTRACT_TO_PROJECT",
                "code": "DANGLING_PROJECT_FK",
                "message": "合同.project_id 指向不存在的项目",
                "contract_id": contract.id,
                "project_id": contract.project_id,
            }
        )
    if project and contract.project_id == project.id and project.contract_id != contract.id:
        breaks.append(
            {
                "hop": "CONTRACT_TO_PROJECT",
                "code": "BIDIRECTIONAL_FK_DRIFT",
                "message": "合同↔项目双向外键不一致",
                "contract_id": contract.id,
                "project_id": project.id,
                "project_contract_id": project.contract_id,
            }
        )
    if project and contract.contract_amount is not None and project.contract_amount is not None:
        if float(contract.contract_amount or 0) != float(project.contract_amount or 0):
            breaks.append(
                {
                    "hop": "CONTRACT_TO_PROJECT",
                    "code": "AMOUNT_OUT_OF_SYNC",
                    "message": "合同金额与项目合同金额不同步",
                    "contract_id": contract.id,
                    "project_id": project.id,
                }
            )


def check_project_bom_purchase(
    db: Session, project: Project, breaks: List[Dict[str, Any]]
) -> None:
    released_boms = (
        db.query(BomHeader)
        .filter(BomHeader.project_id == project.id, BomHeader.status == "RELEASED")
        .all()
    )
    if STAGE_RANK.get(project.stage or "S1", 1) >= 5 and not released_boms:
        breaks.append(
            {
                "hop": "PROJECT_TO_BOM",
                "code": "MISSING_RELEASED_BOM",
                "message": "项目已进入采购/装配阶段但无已发布 BOM",
                "project_id": project.id,
            }
        )

    open_prs = (
        db.query(PurchaseRequest)
        .filter(
            PurchaseRequest.project_id == project.id,
            ~PurchaseRequest.status.in_(INACTIVE_PURCHASE_STATUSES),
        )
        .count()
    )
    if released_boms and open_prs == 0:
        open_pos = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.project_id == project.id,
                ~PurchaseOrder.status.in_(INACTIVE_PURCHASE_STATUSES),
            )
            .count()
        )
        if open_pos == 0:
            breaks.append(
                {
                    "hop": "BOM_TO_PURCHASE",
                    "code": "NO_PURCHASE_DOWNSTREAM",
                    "message": "已发布 BOM 但无活跃采购申请/采购单",
                    "project_id": project.id,
                    "released_bom_ids": [b.id for b in released_boms],
                }
            )

    if (project.status or "").upper() in ("CANCELLED", "CANCELED") or (
        getattr(project, "is_active", True) is False
    ):
        orphan_prs = (
            db.query(PurchaseRequest)
            .filter(
                PurchaseRequest.project_id == project.id,
                ~PurchaseRequest.status.in_(INACTIVE_PURCHASE_STATUSES),
            )
            .count()
        )
        if orphan_prs:
            breaks.append(
                {
                    "hop": "PROJECT_CANCEL_CASCADE",
                    "code": "ORPHAN_PURCHASE_REQUESTS",
                    "message": f"项目已取消但仍有 {orphan_prs} 个活跃采购申请",
                    "project_id": project.id,
                }
            )


def check_project_production(
    db: Session, project: Project, breaks: List[Dict[str, Any]]
) -> None:
    work_orders = db.query(WorkOrder).filter(WorkOrder.project_id == project.id).all()
    for order in work_orders:
        bom_id = getattr(order, "bom_id", None)
        if not bom_id:
            continue
        bom = db.query(BomHeader).filter(BomHeader.id == bom_id).first()
        if bom and bom.project_id and bom.project_id != project.id:
            breaks.append(
                {
                    "hop": "BOM_TO_WORK_ORDER",
                    "code": "BOM_PROJECT_MISMATCH",
                    "message": "工单关联 BOM 的项目与工单项目不一致",
                    "work_order_id": order.id,
                    "bom_id": bom.id,
                }
            )

    mismatched = (
        db.query(MaterialRequisition)
        .join(WorkOrder, MaterialRequisition.work_order_id == WorkOrder.id)
        .filter(
            MaterialRequisition.project_id.isnot(None),
            WorkOrder.project_id.isnot(None),
            MaterialRequisition.project_id != WorkOrder.project_id,
            MaterialRequisition.project_id == project.id,
        )
        .count()
    )
    if mismatched:
        breaks.append(
            {
                "hop": "WORK_ORDER_TO_REQUISITION",
                "code": "REQUISITION_PROJECT_MISMATCH",
                "message": f"存在 {mismatched} 张领料单与工单项目不一致",
                "project_id": project.id,
            }
        )


def check_delivery_acceptance(
    db: Session, project: Project, breaks: List[Dict[str, Any]]
) -> None:
    received = (
        db.query(DeliveryOrder)
        .filter(
            DeliveryOrder.project_id == project.id,
            DeliveryOrder.delivery_status == "received",
        )
        .count()
    )
    sat_orders = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.project_id == project.id,
            AcceptanceOrder.acceptance_type == "SAT",
        )
        .count()
    )
    if received and sat_orders == 0:
        breaks.append(
            {
                "hop": "DELIVERY_TO_ACCEPTANCE",
                "code": "MISSING_SAT_AFTER_RECEIVE",
                "message": "发货已签收但未生成 SAT 验收单",
                "project_id": project.id,
            }
        )

    if (project.status or "") in ("ST24", "ST25") and project.stage == "S8":
        fat_passed = (
            db.query(AcceptanceOrder)
            .filter(
                AcceptanceOrder.project_id == project.id,
                AcceptanceOrder.acceptance_type == "FAT",
                AcceptanceOrder.status == "COMPLETED",
                AcceptanceOrder.overall_result == "PASSED",
            )
            .count()
        )
        if fat_passed == 0 and (project.status or "") == "ST24":
            any_fat = (
                db.query(AcceptanceOrder)
                .filter(
                    AcceptanceOrder.project_id == project.id,
                    AcceptanceOrder.acceptance_type == "FAT",
                )
                .count()
            )
            if any_fat == 0:
                breaks.append(
                    {
                        "hop": "FAT_TO_SHIPMENT",
                        "code": "SHIPPED_WITHOUT_FAT",
                        "message": "项目已发货但无 FAT 验收记录",
                        "project_id": project.id,
                    }
                )


def check_chain_health(
    db: Session,
    *,
    project_id: Optional[int] = None,
    contract_id: Optional[int] = None,
    quote_id: Optional[int] = None,
) -> Dict[str, Any]:
    """检查一条业务主干的断链/状态不同步问题。"""
    breaks: List[Dict[str, Any]] = []
    context = resolve_chain_context(
        db, project_id=project_id, contract_id=contract_id, quote_id=quote_id
    )
    project = context.get("project")
    contract = context.get("contract")
    quote = context.get("quote")
    quote_version = context.get("quote_version")

    if quote and quote_version:
        check_quote_contract_link(db, quote, quote_version, contract, breaks)
    if contract:
        check_contract_project_link(contract, project, breaks)
    if project:
        check_project_bom_purchase(db, project, breaks)
        check_project_production(db, project, breaks)
        check_delivery_acceptance(db, project, breaks)

    return {
        "healthy": len(breaks) == 0,
        "break_count": len(breaks),
        "breaks": breaks,
        "context": {
            "project_id": project.id if project else None,
            "contract_id": contract.id if contract else None,
            "quote_id": quote.id if quote else None,
            "quote_version_id": quote_version.id if quote_version else None,
            "project_stage": getattr(project, "stage", None),
            "project_status": getattr(project, "status", None),
        },
    }
