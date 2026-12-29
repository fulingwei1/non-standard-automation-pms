# -*- coding: utf-8 -*-
"""标准模块 Phase 3 M5：知识资产看板与复用激励 API。"""

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.standard_module import IncentiveRulesUpdateRequest
from app.services.standard_module.analytics_service import ModuleAnalyticsService
from app.services.standard_module.incentive_service import ModuleIncentiveService
from app.services.standard_module.tenant import require_tenant_id

router = APIRouter(prefix="/ai-modules", tags=["AI标准模块库-看板与激励"])


def _analytics(db: Session, user: User) -> ModuleAnalyticsService:
    return ModuleAnalyticsService(db, require_tenant_id(user))


def _incentive(db: Session, user: User) -> ModuleIncentiveService:
    return ModuleIncentiveService(db, require_tenant_id(user))


@router.get(
    "/analytics/overview",
    response_model=ResponseModel,
    summary="模块库资产盘点与核心 KPI",
)
def analytics_overview(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    department_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    data = _analytics(db, current_user).overview(
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        category=category,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/analytics/reuse-comparison",
    response_model=ResponseModel,
    summary="高复用 vs 低复用项目效益对比",
)
def analytics_reuse_comparison(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    department_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    data = _analytics(db, current_user).reuse_comparison(
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        category=category,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/analytics/rankings",
    response_model=ResponseModel,
    summary="模块红黑榜（复用明星 + 故障/返工）",
)
def analytics_rankings(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    department_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    top_n: int = Query(10, ge=1, le=50),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    data = _analytics(db, current_user).rankings(
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        category=category,
        top_n=top_n,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/incentive/rules",
    response_model=ResponseModel,
    summary="查询复用激励积分规则",
)
def get_incentive_rules(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    svc = _incentive(db, current_user)
    return ResponseModel(code=200, message="ok", data=svc.rules_dict())


@router.put(
    "/incentive/rules",
    response_model=ResponseModel,
    summary="更新复用激励积分规则",
)
def update_incentive_rules(
    body: IncentiveRulesUpdateRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:incentive:manage")
    ),
) -> Any:
    svc = _incentive(db, current_user)
    row = svc.update_rules(body.model_dump(exclude_unset=True))
    return ResponseModel(code=200, message="规则已更新", data=svc.rules_dict(row))


@router.get(
    "/incentive/leaderboard",
    response_model=ResponseModel,
    summary="工程师贡献积分排行榜",
)
def incentive_leaderboard(
    period: str = Query("month", pattern="^(month|quarter|year)$"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=1, le=12),
    quarter: Optional[int] = Query(None, ge=1, le=4),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    data = _incentive(db, current_user).leaderboard(
        period=period, year=year, month=month, quarter=quarter, limit=limit
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/incentive/ledger",
    response_model=ResponseModel,
    summary="贡献积分明细流水（可审计）",
)
def incentive_ledger(
    period: str = Query("month", pattern="^(month|quarter|year)$"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=1, le=12),
    quarter: Optional[int] = Query(None, ge=1, le=4),
    engineer_id: Optional[int] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Any:
    data = _incentive(db, current_user).ledger_entries(
        period=period,
        year=year,
        month=month,
        quarter=quarter,
        engineer_id=engineer_id,
        pagination=pagination,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get(
    "/incentive/export.csv",
    summary="导出贡献积分台账 CSV（仅台账，不改薪资）",
)
def incentive_export_csv(
    period: str = Query("month", pattern="^(month|quarter|year)$"),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None, ge=1, le=12),
    quarter: Optional[int] = Query(None, ge=1, le=4),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("standard_module:analytics:read")
    ),
) -> Response:
    filename, content = _incentive(db, current_user).export_csv(
        period=period, year=year, month=month, quarter=quarter
    )
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
