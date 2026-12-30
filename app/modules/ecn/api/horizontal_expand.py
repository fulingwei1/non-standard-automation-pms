# -*- coding: utf-8 -*-
"""共性缺陷跨项目横展 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.ecn.services.horizontal_expand_service import HorizontalExpandService
from app.schemas.common import ResponseModel
from app.schemas.ecn_advanced_loop import (
    HorizontalExpandBatchCreate,
    HorizontalExpandMark,
)

router = APIRouter()


def _svc(db: Session) -> HorizontalExpandService:
    return HorizontalExpandService(db)


@router.put(
    "/ecns/{ecn_id}/common-defect",
    response_model=ResponseModel,
    summary="标记/取消共性缺陷或平台级改进",
)
def mark_common_defect(
    ecn_id: int,
    req: HorizontalExpandMark,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:expand:write")),
) -> Any:
    try:
        data = _svc(db).mark_common_defect(
            ecn_id,
            is_common_defect=req.is_common_defect,
            platform_module_code=req.platform_module_code,
        )
        return ResponseModel(code=200, message="已更新", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/ecns/{ecn_id}/horizontal-expand/candidates",
    response_model=ResponseModel,
    summary="检索使用相同模块/物料的在制与已交付项目",
)
def find_expand_candidates(
    ecn_id: int,
    material_code: Optional[str] = Query(None),
    module_code: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:expand:read")),
) -> Any:
    try:
        data = _svc(db).find_related_projects(
            ecn_id,
            material_code=material_code,
            module_code=module_code,
            tenant_id=getattr(current_user, "tenant_id", None),
        )
        return ResponseModel(code=200, message="ok", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/ecns/{ecn_id}/horizontal-expand/batch-create",
    response_model=ResponseModel,
    status_code=status.HTTP_201_CREATED,
    summary="勾选目标项目一键批量发起关联 ECN",
)
def batch_create_expand_ecns(
    ecn_id: int,
    req: HorizontalExpandBatchCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("ecn:expand:write")),
) -> Any:
    try:
        data = _svc(db).batch_create_related_ecns(
            ecn_id,
            project_ids=req.project_ids,
            user_id=current_user.id,
            tenant_id=getattr(current_user, "tenant_id", None),
            include_delivered=req.include_delivered,
        )
        return ResponseModel(code=201, message="横展 ECN 已创建", data=data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
