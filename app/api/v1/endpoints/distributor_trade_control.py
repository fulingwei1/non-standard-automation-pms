# -*- coding: utf-8 -*-
"""
IPO 内控模块 4 API：经销商终端穿透核查 + 零配件/贸易业务收入确认
对应整改项 ZG-069 / ZG-075 / ZG-076 / ZG-084
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.distributor_trade_control import (
    DistributorCreate,
    DistributorResponse,
    DistributorUpdate,
    ExportPayload,
    RebateCreate,
    RebateResponse,
    SellthroughReportCreate,
    SellthroughReportResponse,
    SparePartConfirmRequest,
    SparePartOrderCreate,
    SparePartOrderResponse,
    SparePartOrderUpdate,
    TradeConfirmRequest,
    TradeTransactionCreate,
    TradeTransactionResponse,
    TradeTransactionUpdate,
)
from app.services.distributor_trade_control_service import DistributorTradeControlService

router = APIRouter()

PERM_READ = "distributor_trade:read"
PERM_WRITE = "distributor_trade:write"


def _svc(db: Session, user: User) -> DistributorTradeControlService:
    return DistributorTradeControlService(db, tenant_id=user.tenant_id)


# ==================== 经销商 ====================


@router.post("/distributors", response_model=DistributorResponse)
def create_distributor(
    data: DistributorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """创建经销商主数据与授信/返利政策（ZG-069）"""
    return _svc(db, current_user).create_distributor(data)


@router.get("/distributors", response_model=PaginatedResponse[DistributorResponse])
def list_distributors(
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """经销商列表"""
    items, total = _svc(db, current_user).list_distributors(
        keyword=keyword, skip=pagination.offset, limit=pagination.limit
    )
    return pagination.to_response(items, total)


@router.get("/distributors/{distributor_id}", response_model=DistributorResponse)
def get_distributor(
    distributor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """经销商详情"""
    return _svc(db, current_user).get_distributor(distributor_id)


@router.patch("/distributors/{distributor_id}", response_model=DistributorResponse)
def update_distributor(
    distributor_id: int,
    data: DistributorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """更新经销商"""
    return _svc(db, current_user).update_distributor(distributor_id, data)


# ==================== 终端穿透台账 ====================


@router.post("/sellthrough-reports", response_model=SellthroughReportResponse)
def create_sellthrough_report(
    data: SellthroughReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """录入终端穿透台账并自动计算穿透率/压货预警（ZG-069）"""
    return _svc(db, current_user).create_sellthrough_report(data)


@router.get(
    "/sellthrough-reports",
    response_model=PaginatedResponse[SellthroughReportResponse],
)
def list_sellthrough_reports(
    distributor_id: Optional[int] = Query(None),
    period_year: Optional[int] = Query(None),
    alert_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """终端穿透台账列表"""
    items, total = _svc(db, current_user).list_sellthrough_reports(
        distributor_id=distributor_id,
        period_year=period_year,
        alert_only=alert_only,
        skip=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


# ==================== 返利计提 ====================


@router.post("/rebates", response_model=RebateResponse)
def create_rebate(
    data: RebateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """计提销售返利并冲减当期营业收入（ZG-069）"""
    return _svc(db, current_user).create_rebate(data)


@router.get("/rebates", response_model=PaginatedResponse[RebateResponse])
def list_rebates(
    distributor_id: Optional[int] = Query(None),
    period_year: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """返利计提台账列表"""
    items, total = _svc(db, current_user).list_rebates(
        distributor_id=distributor_id,
        period_year=period_year,
        skip=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get("/rebates/net-revenue")
def get_net_revenue_after_rebate(
    gross_revenue: float = Query(..., description="冲减前营业收入"),
    period_year: int = Query(...),
    period_month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """计算冲减返利后的净营业收入"""
    from decimal import Decimal

    return _svc(db, current_user).revenue_after_rebate(
        Decimal(str(gross_revenue)), period_year, period_month
    )


# ==================== 零配件销售 ====================


@router.post("/spare-part-orders", response_model=SparePartOrderResponse)
def create_spare_part_order(
    data: SparePartOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """创建零配件销售订单（ZG-075）"""
    return _svc(db, current_user).create_spare_part_order(data)


@router.get(
    "/spare-part-orders",
    response_model=PaginatedResponse[SparePartOrderResponse],
)
def list_spare_part_orders(
    sale_type: Optional[str] = Query(None),
    revenue_status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """零配件销售订单列表"""
    items, total = _svc(db, current_user).list_spare_part_orders(
        sale_type=sale_type,
        revenue_status=revenue_status,
        skip=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get("/spare-part-orders/{order_id}", response_model=SparePartOrderResponse)
def get_spare_part_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """零配件销售订单详情"""
    return _svc(db, current_user).get_spare_part_order(order_id)


@router.patch("/spare-part-orders/{order_id}", response_model=SparePartOrderResponse)
def update_spare_part_order(
    order_id: int,
    data: SparePartOrderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """更新零配件签收/附件信息"""
    return _svc(db, current_user).update_spare_part_order(order_id, data)


@router.post(
    "/spare-part-orders/{order_id}/confirm-revenue",
    response_model=SparePartOrderResponse,
)
def confirm_spare_part_revenue(
    order_id: int,
    _body: SparePartConfirmRequest = SparePartConfirmRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """确认零配件收入（硬门禁：签收单据齐套；质保免费件禁止确收）"""
    return _svc(db, current_user).confirm_spare_part_revenue(order_id)


# ==================== 贸易业务 ====================


@router.post("/trade-transactions", response_model=TradeTransactionResponse)
def create_trade_transaction(
    data: TradeTransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """创建贸易业务单据并判定总额/净额法（ZG-076/ZG-084）"""
    return _svc(db, current_user).create_trade_transaction(data)


@router.get(
    "/trade-transactions",
    response_model=PaginatedResponse[TradeTransactionResponse],
)
def list_trade_transactions(
    alert_only: bool = Query(False),
    revenue_status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """贸易业务单据列表"""
    items, total = _svc(db, current_user).list_trade_transactions(
        alert_only=alert_only,
        revenue_status=revenue_status,
        skip=pagination.offset,
        limit=pagination.limit,
    )
    return pagination.to_response(items, total)


@router.get(
    "/trade-transactions/{txn_id}",
    response_model=TradeTransactionResponse,
)
def get_trade_transaction(
    txn_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """贸易业务单据详情"""
    return _svc(db, current_user).get_trade_transaction(txn_id)


@router.patch(
    "/trade-transactions/{txn_id}",
    response_model=TradeTransactionResponse,
)
def update_trade_transaction(
    txn_id: int,
    data: TradeTransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """更新贸易采销关联与判定字段"""
    return _svc(db, current_user).update_trade_transaction(txn_id, data)


@router.post(
    "/trade-transactions/{txn_id}/confirm-revenue",
    response_model=TradeTransactionResponse,
)
def confirm_trade_revenue(
    txn_id: int,
    data: TradeConfirmRequest = TradeConfirmRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_WRITE)),
):
    """确认贸易收入（硬门禁：采购关联+物流签收）"""
    return _svc(db, current_user).confirm_trade_revenue(txn_id, data)


# ==================== 审计证据导出 ====================


@router.get("/export", response_model=ExportPayload)
def export_audit_evidence(
    report_type: str = Query(
        ...,
        description="sellthrough_summary | spare_part_completeness | trade_method_worksheet",
    ),
    format: str = Query("json", pattern="^(json|csv)$"),
    period_year: Optional[int] = Query(None),
    period_month: Optional[int] = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """
    一键导出 IPO 审计证据：
    - 经销商进销存及终端穿透汇总表
    - 零配件收入确认单据齐套表
    - 贸易业务采销关联与总额/净额法判定底稿
    """
    payload = _svc(db, current_user).export_audit_evidence(
        report_type=report_type,
        fmt=format,
        period_year=period_year,
        period_month=period_month,
    )
    if format == "csv":
        return PlainTextResponse(
            content=payload.get("csv_content") or "",
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{report_type}.csv"'
            },
        )
    return payload
