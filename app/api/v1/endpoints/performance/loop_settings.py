# -*- coding: utf-8 -*-
"""绩效闭环增强模块 - 启停配置 API。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import deps
from app.core.security import require_permission
from app.models.user import User
from app.schemas.performance_loop import (
    PerformanceLoopSettingsResponse,
    PerformanceLoopSettingsUpdate,
)
from app.services.performance_loop import PerformanceLoopSettingsService

router = APIRouter(prefix="/performance/loop", tags=["绩效闭环-开关"])


def _tenant_id(user: User) -> int | None:
    return None if user.is_superuser else user.tenant_id


@router.get("/settings", response_model=PerformanceLoopSettingsResponse)
def get_loop_settings(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    """只读查询当前租户绩效闭环开关（前端实时判断入口显隐）。"""
    tenant_id = current_user.tenant_id
    svc = PerformanceLoopSettingsService(db)
    return PerformanceLoopSettingsResponse.model_validate(svc.get_or_default(tenant_id))


@router.put("/settings", response_model=PerformanceLoopSettingsResponse)
def update_loop_settings(
    payload: PerformanceLoopSettingsUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("performance:loop:config")),
):
    """更新绩效闭环开关（管理员 / HR / 高管）。"""
    tenant_id = current_user.tenant_id
    if tenant_id is None and not current_user.is_superuser:
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户未关联租户")
    # 超管无 tenant 时用 0 作为系统默认配置键（一般由租户管理员配置）
    effective_tenant = tenant_id if tenant_id is not None else 0
    svc = PerformanceLoopSettingsService(db)
    row = svc.update(effective_tenant, payload, operator_id=current_user.id)
    return PerformanceLoopSettingsResponse.model_validate(row)
