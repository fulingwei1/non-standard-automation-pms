# -*- coding: utf-8 -*-
"""
BOM发布 - 从 bom.py 拆分
"""

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.material import BomHeader, BomItem
from app.models.project import Project
from app.models.user import User
from app.schemas.material import BomResponse
from app.utils.db_helpers import get_or_404

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/{bom_id}/release", response_model=BomResponse)
def release_bom(
    *,
    db: Session = Depends(deps.get_db),
    bom_id: int,
    change_note: Optional[str] = Query(None, description="变更说明"),
    current_user: User = Depends(security.get_current_active_user),
) -> BomResponse:
    """发布BOM版本
    将BOM状态从DRAFT改为RELEASED，并标记为最新版本
    """
    bom = get_or_404(db, BomHeader, bom_id, "BOM不存在")

    # 只有草稿状态才能发布
    if bom.status != "DRAFT":
        raise HTTPException(status_code=400, detail="只有草稿状态的BOM才能发布")

    # 检查是否有明细
    item_count = bom.items.count()
    if item_count == 0:
        raise HTTPException(status_code=400, detail="BOM没有明细，无法发布")

    # IPO 内控：设计评审通过门禁（租户/项目未启用时兼容放行）
    from app.services.ipo_entry_gates import assert_bom_release_allowed

    assert_bom_release_allowed(
        db,
        tenant_id=getattr(current_user, "tenant_id", None),
        actor=current_user,
        bom=bom,
        design_review_id=None,
    )

    # F06: 唯一生效版本 — 发布时自动作废同编号旧生效版并记录替换链路
    from app.services.bom_version_control import (
        release_and_supersede_previous,
        scan_and_record_in_transit_impacts,
    )

    bom, obsoleted = release_and_supersede_previous(
        db,
        bom,
        approved_by=current_user.id,
        change_note=change_note,
        now=datetime.now(),
    )

    # 换版后扫描在途采购影响清单（无旧版则跳过）
    purchase_impacts = []
    for old_bom in obsoleted:
        try:
            impacts = scan_and_record_in_transit_impacts(
                db,
                old_bom=old_bom,
                new_bom=bom,
                user_id=current_user.id,
                tenant_id=getattr(current_user, "tenant_id", None),
                notify=True,
            )
            purchase_impacts.extend(impacts)
        except Exception as e:
            logging.warning(f"BOM换版在途采购扫描失败：{str(e)}")

    # BOM发布时自动归集材料成本
    try:
        from app.services.cost.cost_collection_service import CostCollectionService

        CostCollectionService.collect_from_bom(db, bom_id, created_by=current_user.id)
    except Exception as e:
        # 成本归集失败不影响BOM发布，只记录错误
        logging.warning(f"BOM发布后成本归集失败：{str(e)}")

    # BOM审核通过后自动生成采购需求（复用统一预览/创建逻辑，避免重复生成）
    try:
        from app.api.v1.endpoints.purchase import generate_request_no
        from app.services.purchase_request_from_bom_service import (
            create_purchase_requests_from_bom,
            preview_purchase_requests_from_bom,
        )

        preview = preview_purchase_requests_from_bom(db=db, bom=bom, supplier_id=None)
        if preview["purchase_requests"]:
            result = create_purchase_requests_from_bom(
                db=db,
                bom=bom,
                current_user_id=current_user.id,
                supplier_id=None,
                generate_request_no=generate_request_no,
            )
            if result["created_requests"]:
                logger.info(
                    f"BOM审核通过，已自动创建 {len(result['created_requests'])} 个采购需求。BOM ID: {bom_id}"
                )
        else:
            logger.info(f"BOM审核通过，但无剩余采购需求需要生成。BOM ID: {bom_id}")
    except Exception as e:
        # 自动生成采购需求失败不影响BOM发布，记录日志
        logging.warning(f"BOM审核通过后自动生成采购需求失败：{str(e)}")

    # BOM发布后自动触发阶段流转检查（S4→S5）
    if bom.project_id:
        try:
            from app.services.cross_module_flow_service import CrossModuleFlowService
            from app.services.status_transition_service import StatusTransitionService

            # 若仍停在 S3 且合同已签，先补齐 S3→S4，避免 BOM 发布后阶段写回失败
            CrossModuleFlowService(db).ensure_project_ready_for_bom_release(bom.project_id)

            transition_service = StatusTransitionService(db)

            # 调用BOM发布完成处理
            transition_service.handle_bom_published(bom.project_id, bom.machine_id)

            # 检查是否可以自动推进阶段
            project = db.query(Project).filter(Project.id == bom.project_id).first()
            if project and project.stage == "S4":
                auto_transition_result = transition_service.check_auto_stage_transition(
                    bom.project_id, auto_advance=True
                )

                if auto_transition_result.get("auto_advanced"):
                    transition_logger = logging.getLogger(__name__)
                    transition_logger.info(
                        f"BOM发布后自动推进项目 {bom.project_id} 至 {auto_transition_result.get('target_stage')} 阶段"
                    )
        except Exception as e:
            # 自动流转失败不影响BOM发布，记录日志
            logging.warning(f"BOM发布后自动阶段流转失败：{str(e)}")

    db.commit()
    db.refresh(bom)

    # 获取 BOM 明细
    items = []
    for item in bom.items.order_by(BomItem.item_no).all():
        items.append({
            "id": item.id,
            "bom_id": item.bom_id,
            "item_no": item.item_no,
            "material_id": item.material_id,
            "material_code": item.material_code,
            "material_name": item.material_name,
            "specification": item.specification,
            "unit": item.unit,
            "quantity": item.quantity,
            "unit_price": item.unit_price or 0,
            "amount": item.amount or 0,
            "source_type": item.source_type,
            "required_date": item.required_date,
            "purchased_qty": item.purchased_qty or 0,
            "received_qty": item.received_qty or 0,
            "is_key_item": item.is_key_item,
        })

    return BomResponse(
        id=bom.id,
        bom_no=bom.bom_no,
        bom_name=bom.bom_name,
        project_id=bom.project_id,
        project_name=bom.project.project_name if bom.project else None,
        machine_id=bom.machine_id,
        machine_name=bom.machine.machine_name if bom.machine else None,
        version=bom.version,
        is_latest=bom.is_latest,
        status=bom.status,
        total_items=bom.total_items,
        total_amount=bom.total_amount or 0,
        effective_at=bom.effective_at.isoformat() if getattr(bom, "effective_at", None) else None,
        superseded_by_id=getattr(bom, "superseded_by_id", None),
        superseded_at=bom.superseded_at.isoformat() if getattr(bom, "superseded_at", None) else None,
        replaced_from_id=getattr(bom, "replaced_from_id", None),
        is_unique_active=bool(bom.is_latest and bom.status in ("RELEASED", "ACTIVE")),
        purchase_impact_count=len(purchase_impacts),
        items=items,
        created_at=bom.created_at,
        updated_at=bom.updated_at,
    )
