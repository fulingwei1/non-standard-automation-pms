# -*- coding: utf-8 -*-
"""
费用分摊规则管理
"""
from datetime import date
from decimal import Decimal
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.rd_project import RdCostAllocationRule, RdProject
from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.rd_project import RdCostAllocationRuleResponse
from app.utils.db_helpers import get_or_404

from .utils import generate_cost_no

router = APIRouter()

# ==================== 费用分摊规则 ====================


@router.get("/rd-cost-allocation-rules", response_model=ResponseModel)
def get_rd_cost_allocation_rules(
    db: Session = Depends(deps.get_db),
    is_active: Optional[bool] = Query(None, description="是否启用筛选"),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    获取费用分摊规则列表
    """
    query = db.query(RdCostAllocationRule).filter(RdCostAllocationRule.tenant_id==current_user.tenant_id)

    if is_active is not None:
        query = query.filter(RdCostAllocationRule.is_active == is_active)

    rules = query.order_by(desc(RdCostAllocationRule.created_at)).all()

    return ResponseModel(
        code=200,
        message="success",
        data=[RdCostAllocationRuleResponse.model_validate(rule) for rule in rules],
    )


@router.post("/rd-costs/apply-allocation", response_model=ResponseModel)
def apply_cost_allocation(
    *,
    db: Session = Depends(deps.get_db),
    rule_id: int = Query(..., description="分摊规则ID"),
    cost_ids: Optional[List[int]] = Query(
        None, description="费用ID列表（不提供则应用规则范围内的所有费用）"
    ),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    应用费用分摊规则
    根据分摊规则将共享费用分摊到多个研发项目
    """
    from app.core.auth import check_permission
    from app.services.cost.cost_allocation_service import allocate_shared_rd
    from sqlalchemy.exc import IntegrityError
    if not current_user.tenant_id or not check_permission(current_user,"cost:manage",db):
        raise HTTPException(403,"无权分配研发费用")
    try:
        result=allocate_shared_rd(db,current_user,rule_id,cost_ids,generate_cost_no)
        db.commit()
        return ResponseModel(code=200,message="已核对研发共享费用",data=result)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422,str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,"该费用已经处理，请刷新核对原单") from exc
    except Exception:
        db.rollback()
        raise


@router.get("/{project_id}/timesheet-summary", response_model=ResponseModel)
def get_rd_project_timesheet_summary(
    *,
    db: Session = Depends(deps.get_db),
    project_id: int,
    start_date: Optional[date] = Query(None, description="开始日期"),
    end_date: Optional[date] = Query(None, description="结束日期"),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    获取研发项目工时汇总
    """
    project = get_or_404(db, RdProject, project_id, "研发项目不存在")

    if project.tenant_id!=current_user.tenant_id or not current_user.tenant_id:
        raise HTTPException(404,"研发项目不存在")
    query=db.query(Timesheet).filter(Timesheet.tenant_id==current_user.tenant_id,Timesheet.rd_project_id==project.id,Timesheet.status=="APPROVED")
    if start_date:
        query = query.filter(Timesheet.work_date >= start_date)
    if end_date:
        query = query.filter(Timesheet.work_date <= end_date)

    timesheets = query.all()

    # 统计汇总
    total_hours = Decimal(0)
    by_user = {}
    by_date = {}
    participants = set()

    for ts in timesheets:
        hours = Decimal(str(ts.hours or 0))
        total_hours += hours
        participants.add(ts.user_id)

        # 按用户统计
        user = db.query(User).filter(User.id == ts.user_id).first()
        user_name = user.real_name or user.username if user else f"用户{ts.user_id}"
        if ts.user_id not in by_user:
            by_user[ts.user_id] = {
                "user_id": ts.user_id,
                "user_name": user_name,
                "total_hours": Decimal(0),
                "days": set(),
            }
        by_user[ts.user_id]["total_hours"] += hours
        by_user[ts.user_id]["days"].add(ts.work_date)

        # 按日期统计
        date_str = ts.work_date.isoformat()
        if date_str not in by_date:
            by_date[date_str] = Decimal(0)
        by_date[date_str] += hours

    for summary in by_user.values():
        summary["days"]=len(summary["days"])

    return ResponseModel(
        code=200,
        message="success",
        data={
            "rd_project_id": project_id,
            "rd_project_name": project.project_name,
            "total_hours": float(total_hours),
            "total_participants": len(participants),
            "by_user": list(by_user.values()),
            "by_date": {k: float(v) for k, v in by_date.items()},
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
    )
