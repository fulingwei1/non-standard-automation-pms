# -*- coding: utf-8 -*-
"""相似历史项目对标与报价校准 API（售前/报价模块独立端点）。"""

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.quote_similarity_calibration import (
    ApplyCalibrationRequest,
    CalibrateQuoteRequest,
    ReuseProjectTemplateRequest,
    SimilarProjectSearchRequest,
)
from app.modules.presale.services.quote_similarity_calibration_service import (
    QuoteSimilarityCalibrationService,
)

router = APIRouter(tags=["quote-similarity-calibration"])


def _svc(db: Session, user: User) -> QuoteSimilarityCalibrationService:
    return QuoteSimilarityCalibrationService(db, user)


def _resolve_criteria(svc: QuoteSimilarityCalibrationService, payload: dict) -> dict:
    criteria: dict = {}
    quote_id = payload.get("quote_id")
    opportunity_id = payload.get("opportunity_id")
    if quote_id:
        quote = svc.get_quote_for_user(int(quote_id))
        criteria = svc.criteria_from_quote(quote)
    elif opportunity_id:
        criteria = svc.criteria_from_opportunity(int(opportunity_id))
    return svc.merge_criteria(criteria, payload)


@router.post("/quotes/similar-projects/search", summary="检索相似历史项目")
def search_similar_projects(
    body: SimilarProjectSearchRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:read")),
) -> Any:
    svc = _svc(db, current_user)
    criteria = _resolve_criteria(svc, body.model_dump())
    items = svc.search_similar(
        criteria, top_n=body.top_n, min_similarity=body.min_similarity
    )
    return {
        "criteria": criteria,
        "total": len(items),
        "items": items,
        "data_source": "tenant_completed_projects",
    }


@router.get("/quotes/{quote_id}/similar-projects", summary="基于报价上下文检索相似项目")
def similar_projects_for_quote(
    quote_id: int = Path(..., description="报价ID"),
    top_n: int = Query(5, ge=1, le=20),
    min_similarity: float = Query(30.0, ge=0, le=100),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:read")),
) -> Any:
    svc = _svc(db, current_user)
    quote = svc.get_quote_for_user(quote_id)
    criteria = svc.criteria_from_quote(quote)
    items = svc.search_similar(criteria, top_n=top_n, min_similarity=min_similarity)
    return {
        "quote_id": quote_id,
        "criteria": criteria,
        "total": len(items),
        "items": items,
    }


@router.post("/quotes/calibrate", summary="报价偏差与风险校准")
def calibrate_quote(
    body: CalibrateQuoteRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:read")),
) -> Any:
    """对当前报价对标相似历史实际成本：漏项 / 偏低预警 / 毛利安全线。

    mode=auto 时优先尝试 AI 增强叙述；无外部 LLM Key 时自动回退本地确定性算法。
    """
    svc = _svc(db, current_user)
    quote = svc.get_quote_for_user(body.quote_id) if body.quote_id else None
    criteria = _resolve_criteria(svc, body.model_dump())
    items = svc.quote_items_payload(quote, body.items)
    total_price = body.total_price
    cost_total = body.cost_total
    if quote and quote.current_version:
        if total_price is None:
            total_price = float(quote.current_version.total_price or 0)
        if cost_total is None:
            cost_total = float(quote.current_version.cost_total or 0)
    result = svc.calibrate(
        criteria=criteria,
        items=items,
        total_price=float(total_price or 0),
        cost_total=float(cost_total or 0),
        top_n=body.top_n,
        mode=body.mode or "auto",
        underprice_threshold=body.underprice_threshold,
    )
    result["quote_id"] = body.quote_id
    return result


@router.post(
    "/quotes/reuse-from-project",
    summary="一键复用相似历史项目报价结构/工时/BOM模板",
)
def reuse_from_project(
    body: ReuseProjectTemplateRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:create")),
) -> Any:
    svc = _svc(db, current_user)
    # 成本敏感字段需要 cost:read
    if not security.check_permission(current_user, "cost:read", db):
        raise HTTPException(status_code=403, detail="需要 cost:read 权限以复用历史成本结构")
    return svc.apply_reuse_to_draft(
        project_id=body.project_id,
        quote_id=body.quote_id,
        include_structure=body.include_structure,
        include_baseline_hours=body.include_baseline_hours,
        include_bom=body.include_bom,
        merge_mode=body.merge_mode,
    )


@router.get(
    "/quotes/reuse-template/{project_id}",
    summary="预览历史项目复用模板（不落库）",
)
def preview_reuse_template(
    project_id: int = Path(..., description="历史项目ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:read")),
) -> Any:
    svc = _svc(db, current_user)
    if not security.check_permission(current_user, "cost:read", db):
        raise HTTPException(status_code=403, detail="需要 cost:read 权限")
    return svc.build_reuse_template(project_id)


@router.post("/quotes/apply-calibration", summary="一键采纳校准建议")
def apply_calibration(
    body: ApplyCalibrationRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("quote:create")),
) -> Any:
    svc = _svc(db, current_user)
    calibration = body.calibration
    if calibration is None:
        # 无快照时现场重算
        if not body.quote_id and not body.items:
            raise HTTPException(status_code=422, detail="请提供 calibration 或 quote_id/items")
        quote = svc.get_quote_for_user(body.quote_id) if body.quote_id else None
        criteria = svc.criteria_from_quote(quote) if quote else {}
        items = svc.quote_items_payload(quote, body.items)
        total_price = float(quote.current_version.total_price or 0) if quote and quote.current_version else 0
        cost_total = float(quote.current_version.cost_total or 0) if quote and quote.current_version else 0
        calibration = svc.calibrate(
            criteria=criteria,
            items=items,
            total_price=total_price,
            cost_total=cost_total,
            mode="local",
        )
    quote = svc.get_quote_for_user(body.quote_id) if body.quote_id else None
    working_items = svc.quote_items_payload(quote, body.items)
    return svc.apply_calibration_suggestions(
        calibration=calibration,
        items=working_items,
        quote_id=body.quote_id,
        add_missing_items=body.add_missing_items,
        adjust_underpriced=body.adjust_underpriced,
        missing_item_codes=body.missing_item_codes,
        underpriced_keys=body.underpriced_keys,
    )
