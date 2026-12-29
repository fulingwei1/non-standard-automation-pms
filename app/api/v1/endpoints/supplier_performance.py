# -*- coding: utf-8 -*-
"""
供应商交期质量绩效与 IPO 集中度/关联方核查 API。

端点前缀：/supplier-performance
"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.payroll_cost import csv_file
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.supplier_performance import (
    EvaluateRequest,
    StatusActionRequest,
    SupplierPerfProfileUpsert,
    SupplierPerfWeightUpdate,
)
from app.services.supplier_performance import SupplierPerformanceService

router = APIRouter(
    prefix="/supplier-performance",
    tags=["供应商绩效与IPO核查"],
)


def _svc(db: Session, user: User) -> SupplierPerformanceService:
    return SupplierPerformanceService(db, user)


@router.get("/weights", response_model=ResponseModel, summary="获取绩效权重与红线配置")
def get_weights(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).get_weight_config()
    return ResponseModel(code=200, message="权重配置", data=data)


@router.put("/weights", response_model=ResponseModel, summary="更新绩效权重与红线配置")
def update_weights(
    body: SupplierPerfWeightUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).upsert_weight_config(body.model_dump(exclude_unset=True))
    return ResponseModel(code=200, message="权重配置已更新", data=data)


@router.get("/profiles", response_model=ResponseModel, summary="供应商准入与资质列表")
def list_profiles(
    cooperation_status: Optional[str] = Query(None),
    related_only: bool = Query(False),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).list_profiles(
        cooperation_status=cooperation_status,
        related_only=related_only,
        keyword=keyword,
    )
    return ResponseModel(code=200, message="供应商绩效档案", data=data)


@router.put(
    "/profiles/{vendor_id}",
    response_model=ResponseModel,
    summary="更新供应商准入/资质/关联方标记",
)
def upsert_profile(
    body: SupplierPerfProfileUpsert,
    vendor_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).upsert_profile(
        vendor_id, body.model_dump(exclude_unset=True)
    )
    return ResponseModel(code=200, message="档案已更新", data=data)


@router.post(
    "/profiles/{vendor_id}/approve",
    response_model=ResponseModel,
    summary="准入审批通过",
)
def approve_profile(
    body: StatusActionRequest,
    vendor_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).approve_admission(vendor_id, body.note)
    return ResponseModel(code=200, message="准入已批准", data=data)


@router.post(
    "/profiles/{vendor_id}/freeze",
    response_model=ResponseModel,
    summary="冻结供应商",
)
def freeze_profile(
    body: StatusActionRequest,
    vendor_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).set_cooperation_status(
        vendor_id, "FROZEN", body.note
    )
    return ResponseModel(code=200, message="已冻结", data=data)


@router.post(
    "/profiles/{vendor_id}/blacklist",
    response_model=ResponseModel,
    summary="拉入黑名单",
)
def blacklist_profile(
    body: StatusActionRequest,
    vendor_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).set_cooperation_status(
        vendor_id, "BLACKLISTED", body.note
    )
    return ResponseModel(code=200, message="已加入黑名单", data=data)


@router.get(
    "/qualification-alerts",
    response_model=ResponseModel,
    summary="资质/年审到期预警",
)
def qualification_alerts(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).qualification_alerts()
    return ResponseModel(code=200, message="资质到期提醒", data=data)


@router.post("/evaluate", response_model=ResponseModel, summary="按期间计算绩效评分")
def evaluate(
    body: EvaluateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
) -> Any:
    data = _svc(db, current_user).evaluate_period(
        period_type=body.period_type,
        period_key=body.period_key,
        vendor_ids=body.vendor_ids,
    )
    return ResponseModel(code=200, message="绩效评分完成", data=data)


@router.get("/leaderboard", response_model=ResponseModel, summary="绩效红黑榜")
def leaderboard(
    period_type: str = Query("MONTH"),
    period_key: str = Query(..., description="YYYY-MM 或 YYYY"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).leaderboard(
        period_type=period_type, period_key=period_key
    )
    return ResponseModel(code=200, message="绩效红黑榜", data=data)


@router.get(
    "/ipo/concentration",
    response_model=ResponseModel,
    summary="IPO 前五大/前十大集中度",
)
def ipo_concentration(
    period_type: str = Query("YEAR"),
    period_key: str = Query(..., description="会计年度 YYYY 或期间 YYYY-MM"),
    top_n: int = Query(10, ge=5, le=20),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).ipo_concentration(
        period_type=period_type, period_key=period_key, top_n=top_n
    )
    return ResponseModel(code=200, message="集中度核查", data=data)


@router.get(
    "/ipo/related-parties",
    response_model=ResponseModel,
    summary="关联方采购汇总",
)
def ipo_related_parties(
    period_type: str = Query("YEAR"),
    period_key: str = Query(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).ipo_related_parties(
        period_type=period_type, period_key=period_key
    )
    return ResponseModel(code=200, message="关联方采购", data=data)


@router.get(
    "/ipo/price-anomalies",
    response_model=ResponseModel,
    summary="同物料跨供应商单价异常",
)
def ipo_price_anomalies(
    period_type: str = Query("YEAR"),
    period_key: str = Query(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    data = _svc(db, current_user).ipo_price_anomalies(
        period_type=period_type, period_key=period_key
    )
    return ResponseModel(code=200, message="单价异常", data=data)


@router.get("/ipo/export-csv", summary="导出 IPO 尽调底稿 CSV")
def export_ipo_csv(
    period_type: str = Query("YEAR"),
    period_key: str = Query(...),
    top_n: int = Query(10, ge=5, le=20),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
) -> Any:
    rows = _svc(db, current_user).export_ipo_csv(
        period_type=period_type, period_key=period_key, top_n=top_n
    )
    filename = f"supplier_ipo_due_diligence_{period_key}_{date.today().isoformat()}"
    return csv_file(filename, rows)
