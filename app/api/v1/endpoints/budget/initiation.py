# -*- coding: utf-8 -*-
"""立项分项预算核定 / 锁定 / 售前快照查询。"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.budget import ProjectBudget
from app.models.project import Project
from app.models.user import User
from app.schemas.presale_budget_baseline import (
    InitiationAdjustRequest,
    InitiationLockRequest,
)
from app.services.data_scope.data_scope_service import DataScopeService
from app.services.presale_budget_baseline import (
    adjust_initiation_items,
    get_initiation_budget,
    get_project_snapshot,
    lock_initiation_baseline,
    serialize_budget,
    serialize_snapshot,
)
from app.utils.permission_helpers import check_project_access_or_raise

from .utils import BUDGET_DATA_SCOPE_CONFIG

router = APIRouter()


def _scoped_budget(db: Session, budget_id: int, user: User) -> ProjectBudget:
    query = DataScopeService.filter_by_scope(
        db,
        db.query(ProjectBudget).filter(ProjectBudget.id == budget_id),
        ProjectBudget,
        user,
        BUDGET_DATA_SCOPE_CONFIG,
    )
    budget = query.first()
    if not budget:
        raise HTTPException(404, "预算不存在")
    if user.tenant_id is not None and budget.tenant_id not in (None, user.tenant_id):
        raise HTTPException(404, "预算不存在")
    return budget


@router.get("/projects/{project_id}/presale-snapshot")
def get_presale_snapshot(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("budget:read")),
) -> Any:
    """读取项目售前估算基线快照（只读）。"""
    check_project_access_or_raise(db, current_user, project_id)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project or (
        current_user.tenant_id is not None
        and project.tenant_id not in (None, current_user.tenant_id)
    ):
        raise HTTPException(404, "项目不存在")
    snapshot = get_project_snapshot(
        db, project_id=project_id, tenant_id=current_user.tenant_id
    )
    if not snapshot:
        raise HTTPException(404, "尚无售前估算快照")
    return serialize_snapshot(snapshot)


@router.get("/projects/{project_id}/initiation-budget")
def get_project_initiation_budget(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("budget:read")),
) -> Any:
    """读取立项分项预算（草稿或已锁定基线）。"""
    check_project_access_or_raise(db, current_user, project_id)
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project or (
        current_user.tenant_id is not None
        and project.tenant_id not in (None, current_user.tenant_id)
    ):
        raise HTTPException(404, "项目不存在")
    budget = get_initiation_budget(
        db, project_id=project_id, tenant_id=current_user.tenant_id
    )
    if not budget:
        raise HTTPException(404, "尚无立项分项预算")
    return serialize_budget(budget)


@router.put("/{budget_id}/initiation-adjust")
def adjust_initiation_budget(
    budget_id: int,
    body: InitiationAdjustRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("budget:update")),
) -> Any:
    """立项二次核定：调整分项金额，不覆盖售前快照。"""
    budget = _scoped_budget(db, budget_id, current_user)
    check_project_access_or_raise(db, current_user, budget.project_id)
    adjust_initiation_items(
        db,
        budget=budget,
        items=[item.model_dump() for item in body.items],
        user=current_user,
    )
    db.commit()
    db.refresh(budget)
    return serialize_budget(budget)


@router.post("/{budget_id}/lock-initiation")
def lock_initiation(
    budget_id: int,
    body: InitiationLockRequest | None = None,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("budget:approve")),
) -> Any:
    """锁定立项预算基线（售前快照保持不变）。"""
    budget = _scoped_budget(db, budget_id, current_user)
    check_project_access_or_raise(db, current_user, budget.project_id)
    project = db.query(Project).filter(Project.id == budget.project_id).first()
    if not project:
        raise HTTPException(404, "项目不存在")
    lock_initiation_baseline(
        db,
        budget=budget,
        project=project,
        user=current_user,
        note=(body.note if body else None),
    )
    db.commit()
    db.refresh(budget)
    return serialize_budget(budget)
