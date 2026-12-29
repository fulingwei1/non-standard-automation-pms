# -*- coding: utf-8 -*-
"""ECN 责任复盘看板 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.ecn.services.responsibility_dashboard_service import (
    ResponsibilityDashboardService,
)
from app.schemas.common import ResponseModel

router = APIRouter()


@router.get(
    "/ecns/responsibility-dashboard",
    response_model=ResponseModel,
    summary="责任复盘看板（设计人员/部门/客户）",
)
def get_responsibility_dashboard(
    date_from: Optional[str] = Query(None, description="开始日期 YYYY-MM-DD"),
    date_to: Optional[str] = Query(None, description="结束日期 YYYY-MM-DD"),
    dimension: str = Query(
        "all", description="维度: all/designer/department/customer"
    ),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:dashboard:read")),
) -> Any:
    data = ResponsibilityDashboardService(db).get_dashboard(
        date_from=date_from,
        date_to=date_to,
        tenant_id=getattr(current_user, "tenant_id", None),
        dimension=dimension,
    )
    return ResponseModel(code=200, message="ok", data=data)
