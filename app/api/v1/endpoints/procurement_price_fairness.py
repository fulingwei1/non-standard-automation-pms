# -*- coding: utf-8 -*-
"""
采购三方比价门禁与历史价格公允性预警 API

端点前缀: /procurement-price-fairness
独立模块，最小化对共享路由的改动。
"""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.procurement_price_fairness import (
    PpfApprovalDecide,
    PpfAwardRequest,
    PpfConfigResponse,
    PpfConfigUpdate,
    PpfQuoteCreate,
    PpfRfqCreate,
    PpfSingleSourceSubmit,
)
from app.services.procurement_price_fairness import ProcurementPriceFairnessService
from app.services.procurement_price_fairness.helpers import require_tenant_id

router = APIRouter(
    prefix="/procurement-price-fairness",
    tags=["采购比价公允性"],
)


def _service(db: Session, user: User) -> ProcurementPriceFairnessService:
    return ProcurementPriceFairnessService(db, tenant_id=require_tenant_id(user))


@router.get("/config", response_model=ResponseModel, summary="获取比价公允性配置")
def get_config(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    config = svc.get_or_create_config(tid)
    return ResponseModel(
        code=200,
        message="ok",
        data=PpfConfigResponse.model_validate(config).model_dump(),
    )


@router.put("/config", response_model=ResponseModel, summary="更新比价公允性配置")
def update_config(
    body: PpfConfigUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    config = svc.update_config(
        comparison_threshold_amount=body.comparison_threshold_amount,
        min_quote_count=body.min_quote_count,
        deviation_ratio_threshold=body.deviation_ratio_threshold,
        require_premium_on_non_lowest=body.require_premium_on_non_lowest,
        user_id=current_user.id,
        tenant_id=tid,
    )
    return ResponseModel(
        code=200,
        message="配置已更新",
        data=PpfConfigResponse.model_validate(config).model_dump(),
    )


@router.post("/rfqs", response_model=ResponseModel, summary="创建采购询比价单")
def create_rfq(
    body: PpfRfqCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rfq = svc.create_rfq(
        material_code=body.material_code,
        material_name=body.material_name,
        specification=body.specification,
        material_id=body.material_id,
        project_id=body.project_id,
        quantity=body.quantity,
        estimated_amount=body.estimated_amount,
        remark=body.remark,
        user=current_user,
        tenant_id=tid,
    )
    return ResponseModel(code=200, message="询比价单已创建", data=svc.serialize_rfq(rfq))


@router.get("/rfqs", response_model=ResponseModel, summary="询比价单列表")
def list_rfqs(
    status: Optional[str] = Query(None),
    material_code: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rows = svc.list_rfqs(tenant_id=tid, status_filter=status, material_code=material_code)
    return ResponseModel(
        code=200,
        message="ok",
        data=[svc.serialize_rfq(r) for r in rows],
    )


@router.get("/rfqs/{rfq_id}", response_model=ResponseModel, summary="询比价单详情")
def get_rfq(
    rfq_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rfq = svc.get_rfq(rfq_id, tid)
    return ResponseModel(code=200, message="ok", data=svc.serialize_rfq(rfq))


@router.post(
    "/rfqs/{rfq_id}/quotes",
    response_model=ResponseModel,
    summary="登记供应商报价",
)
def add_quote(
    rfq_id: int,
    body: PpfQuoteCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    quote = svc.add_quote(
        rfq_id,
        supplier_name=body.supplier_name,
        supplier_id=body.supplier_id,
        unit_price_untaxed=body.unit_price_untaxed,
        unit_price_taxed=body.unit_price_taxed,
        tax_rate=body.tax_rate,
        delivery_days=body.delivery_days,
        payment_terms=body.payment_terms,
        brand_model=body.brand_model,
        is_valid=body.is_valid,
        quoted_at=body.quoted_at,
        valid_until=body.valid_until,
        remark=body.remark,
        user=current_user,
        tenant_id=tid,
    )
    rfq = svc.get_rfq(rfq_id, tid)
    return ResponseModel(
        code=200,
        message="报价已登记",
        data={"quote_id": quote.id, "rfq": svc.serialize_rfq(rfq)},
    )


@router.post(
    "/rfqs/{rfq_id}/single-source",
    response_model=ResponseModel,
    summary="提交单一来源/指定品牌特批",
)
def submit_single_source(
    rfq_id: int,
    body: PpfSingleSourceSubmit,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    approval = svc.submit_single_source(
        rfq_id, reason=body.reason, user=current_user, tenant_id=tid
    )
    return ResponseModel(
        code=200,
        message="单一来源特批已提交",
        data={
            "approval_id": approval.id,
            "status": approval.status,
            "approval_type": approval.approval_type,
        },
    )


@router.post(
    "/rfqs/{rfq_id}/award",
    response_model=ResponseModel,
    summary="定标（含三方比价门禁与公允性校验）",
)
def award_rfq(
    rfq_id: int,
    body: PpfAwardRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    result = svc.award(
        rfq_id,
        quote_id=body.quote_id,
        premium_reason=body.premium_reason,
        user=current_user,
        tenant_id=tid,
    )
    return ResponseModel(code=200, message="ok", data=result)


@router.get("/approvals", response_model=ResponseModel, summary="特批审批队列")
def list_approvals(
    status: Optional[str] = Query("PENDING"),
    approval_type: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rows = svc.list_approvals(
        tenant_id=tid, status_filter=status, approval_type=approval_type
    )
    data = [
        {
            "id": a.id,
            "rfq_id": a.rfq_id,
            "approval_type": a.approval_type,
            "status": a.status,
            "reason": a.reason,
            "requested_by": a.requested_by,
            "decided_by": a.decided_by,
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            "decision_note": a.decision_note,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/approvals/{approval_id}/decide",
    response_model=ResponseModel,
    summary="审批单一来源/溢价特批",
)
def decide_approval(
    approval_id: int,
    body: PpfApprovalDecide,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    approval = svc.decide_approval(
        approval_id,
        approve=body.approve,
        decision_note=body.decision_note,
        user=current_user,
        tenant_id=tid,
    )
    return ResponseModel(
        code=200,
        message="审批已完成",
        data={"id": approval.id, "status": approval.status},
    )


@router.get("/history-prices", response_model=ResponseModel, summary="历史价格库")
def list_history_prices(
    material_code: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rows = svc.list_history(tenant_id=tid, material_code=material_code)
    data = [
        {
            "id": r.id,
            "material_code": r.material_code,
            "material_name": r.material_name,
            "specification": r.specification,
            "min_unit_price": str(r.min_unit_price),
            "weighted_avg_price": str(r.weighted_avg_price),
            "latest_unit_price": str(r.latest_unit_price),
            "deal_count": r.deal_count,
            "total_quantity": str(r.total_quantity),
            "last_deal_date": r.last_deal_date.isoformat() if r.last_deal_date else None,
        }
        for r in rows
    ]
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/history-prices/rebuild",
    response_model=ResponseModel,
    summary="重建历史价格库",
)
def rebuild_history_prices(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:order:update")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    rows = svc.rebuild_history(tid)
    return ResponseModel(code=200, message="历史价格库已重建", data={"count": len(rows)})


@router.get(
    "/alerts",
    response_model=ResponseModel,
    summary="历史价偏离红线预警",
)
def list_alerts(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> Any:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    return ResponseModel(code=200, message="ok", data=svc.list_deviation_alerts(tenant_id=tid))


@router.get("/export", summary="导出 IPO 采购比价公允性核查 CSV 底稿")
def export_ipo_csv(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("purchase:read")),
) -> StreamingResponse:
    tid = require_tenant_id(current_user)
    svc = _service(db, current_user)
    headers, rows = svc.export_ipo_csv_rows(tenant_id=tid)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    payload = ("\ufeff" + buffer.getvalue()).encode("utf-8")
    filename = f"ipo-procurement-price-fairness-{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([payload]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"
        },
    )
