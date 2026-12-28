# -*- coding: utf-8 -*-
"""
项目成本分摊模块

提供成本分摊到机台或项目的功能。
路由: /projects/{project_id}/costs/{cost_id}/allocate
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.services.cost.project_allocation import split
from sqlalchemy.exc import IntegrityError
from decimal import InvalidOperation
from app.models.user import User
from app.schemas.budget import ProjectCostAllocationRequest
from app.schemas.common import ResponseModel

router = APIRouter()


@router.post("/{cost_id}/allocate", response_model=ResponseModel)
def allocate_cost(
    *,
    db: Session = Depends(deps.get_db),
    project_id: int = Path(..., description="项目ID"),
    cost_id: int = Path(..., description="成本ID"),
    allocation_request: ProjectCostAllocationRequest,
    current_user: User = Depends(security.require_permission("cost:manage")),
) -> Any:
    """
    分摊成本到多个机台或项目
    验证成本记录属于指定项目
    """
    try:
        parts,replayed=split(db,current_user,project_id,cost_id,allocation_request)
        result=dict(allocated_count=len(parts),replayed=replayed,allocated_costs=[
            dict(id=p.id,project_id=p.project_id,machine_id=p.machine_id,amount=float(p.amount)) for p in parts])
        db.commit()
        return ResponseModel(code=200,message="已核对分摊记录",data=result)
    except (ValueError,InvalidOperation) as exc:
        db.rollback()
        raise HTTPException(422,str(exc) if isinstance(exc,ValueError) else "金额或权重无效") from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,"原始费用已被分配，请刷新核对") from exc
    except Exception:
        db.rollback()
        raise
