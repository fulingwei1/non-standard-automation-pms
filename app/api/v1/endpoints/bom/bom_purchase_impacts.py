# -*- coding: utf-8 -*-
"""BOM 换版影响在途采购清单 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.services.bom_version_control import list_purchase_impacts_for_bom

router = APIRouter()


@router.get("/{bom_id}/purchase-impacts", response_model=ResponseModel)
def get_bom_purchase_impacts(
    bom_id: int,
    status: Optional[str] = Query(None, description="OPEN/IN_PROGRESS/RESOLVED/IGNORED"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("bom:read")),
) -> Any:
    """查询 BOM 换版后生成的在途采购影响处理清单。"""
    items = list_purchase_impacts_for_bom(db, bom_id, status=status)
    return ResponseModel(
        code=200,
        message="ok",
        data={"items": items, "total": len(items)},
    )
