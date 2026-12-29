# -*- coding: utf-8 -*-
"""看板、滚动预测与 CSV 导出 API。"""

from typing import Optional

from fastapi import Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.enterprise_budget.common import router, serialize_money, tenant_id
from app.core import security
from app.models.user import User
from app.services.enterprise_budget import export, forecast
from app.services.enterprise_budget.constants import ACCOUNT_POOL_LABELS


@router.get("/board")
def get_board(
    fiscal_year: int = Query(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    rows = forecast.department_board(db, tenant_id(current_user), fiscal_year=fiscal_year)
    return {
        "fiscal_year": fiscal_year,
        "items": [serialize_money(item) for item in rows],
    }


@router.get("/forecast")
def get_forecast(
    fiscal_year: int = Query(...),
    completed_months: int = Query(..., ge=0, le=12),
    department_id: Optional[int] = Query(None),
    account_pool: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    data = forecast.rolling_forecast(
        db,
        tenant_id(current_user),
        fiscal_year=fiscal_year,
        completed_months=completed_months,
        department_id=department_id,
        account_pool=account_pool,
    )
    return serialize_money(data)


@router.get("/export/execution.csv")
def export_csv(
    fiscal_year: int = Query(...),
    completed_months: int = Query(..., ge=0, le=12),
    department_id: Optional[int] = Query(None),
    account_pool: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    text = export.export_execution_csv(
        db,
        tenant_id(current_user),
        fiscal_year=fiscal_year,
        completed_months=completed_months,
        department_id=department_id,
        account_pool=account_pool,
    )
    return PlainTextResponse(
        content=text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="eb_execution_{fiscal_year}.csv"'},
    )


@router.get("/meta/account-pools")
def account_pools(
    current_user: User = Depends(security.require_permission("enterprise_budget:read")),
):
    _ = current_user
    return [{"code": k, "label": v} for k, v in ACCOUNT_POOL_LABELS.items()]
