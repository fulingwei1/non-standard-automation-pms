# -*- coding: utf-8 -*-
"""
研发费用归集管理
"""
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.rd_project import RdCost, RdCostType, RdProject
from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.rd_project import (
    RdCostCalculateLaborRequest,
    RdCostCreate,
    RdCostResponse,
    RdCostSummaryResponse,
    RdCostUpdate,
)
from app.utils.db_helpers import get_or_404, save_obj

from .utils import generate_cost_no

router = APIRouter()

# ==================== 研发费用归集 ====================


@router.get("/rd-costs", response_model=PaginatedResponse)
def get_rd_costs(
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    rd_project_id: Optional[int] = Query(None, description="研发项目ID筛选"),
    cost_type_id: Optional[int] = Query(None, description="费用类型ID筛选"),
    start_date: Optional[date] = Query(None, description="开始日期筛选"),
    end_date: Optional[date] = Query(None, description="结束日期筛选"),
    cost_status: Optional[str] = Query(None, alias="status", description="状态筛选"),
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    获取研发费用列表（支持分页、筛选）
    """
    from app.core.auth import check_permission
    query = db.query(RdCost).filter(RdCost.tenant_id==current_user.tenant_id)
    if not check_permission(current_user,"hr:read_sensitive",db):
        from sqlalchemy import func
        query=query.filter(func.coalesce(RdCost.source_type,"").notin_(["CALCULATED","TIMESHEET"]),RdCost.user_id.is_(None))

    if rd_project_id:
        query = query.filter(RdCost.rd_project_id == rd_project_id)
    if cost_type_id:
        query = query.filter(RdCost.cost_type_id == cost_type_id)
    if start_date:
        query = query.filter(RdCost.cost_date >= start_date)
    if end_date:
        query = query.filter(RdCost.cost_date <= end_date)
    if cost_status:
        query = query.filter(RdCost.status == cost_status)

    # 总数
    total = query.count()

    # 分页
    costs = apply_pagination(
        query.order_by(desc(RdCost.cost_date), desc(RdCost.created_at)),
        pagination.offset,
        pagination.limit,
    ).all()

    items = [RdCostResponse.model_validate(cost) for cost in costs]

    return PaginatedResponse(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.post("/rd-costs", response_model=ResponseModel, status_code=status.HTTP_201_CREATED)
def create_rd_cost(
    *,
    db: Session = Depends(deps.get_db),
    cost_in: RdCostCreate,
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    录入研发费用
    """
    # 验证研发项目是否存在
    project=get_or_404(db, RdProject, cost_in.rd_project_id, "研发项目不存在")

    # 验证费用类型是否存在
    cost_type=get_or_404(db, RdCostType, cost_in.cost_type_id, "费用类型不存在")

    from app.core.auth import check_permission
    if not current_user.tenant_id or project.tenant_id!=current_user.tenant_id or cost_type.tenant_id not in (None,current_user.tenant_id):
        raise HTTPException(404,"未找到本公司研发项目或费用类型")
    if not check_permission(current_user,"cost:create",db):raise HTTPException(403,"没有成本登记权限")
    if (cost_in.source_type or "MANUAL").upper()!="MANUAL" or cost_in.is_allocated or cost_in.allocation_rule_id or cost_in.source_id:
        raise HTTPException(409,"自动人工分录不能手工录入")
    if cost_type.category=="LABOR" or any(v is not None for v in (cost_in.user_id,cost_in.hours,cost_in.hourly_rate)):
        raise HTTPException(409,"人工费用统一从已批工时和薪酬月结归集")
    # 生成费用编号
    cost_no = generate_cost_no(db)

    # 创建研发费用
    cost = RdCost(
        tenant_id=current_user.tenant_id,
        cost_no=cost_no,
        rd_project_id=cost_in.rd_project_id,
        cost_type_id=cost_in.cost_type_id,
        cost_date=cost_in.cost_date,
        cost_amount=cost_in.cost_amount,
        cost_description=cost_in.cost_description,
        user_id=cost_in.user_id,
        hours=cost_in.hours,
        hourly_rate=cost_in.hourly_rate,
        material_id=cost_in.material_id,
        material_qty=cost_in.material_qty,
        material_price=cost_in.material_price,
        equipment_id=cost_in.equipment_id,
        depreciation_period=cost_in.depreciation_period,
        source_type=cost_in.source_type or "MANUAL",
        source_id=cost_in.source_id,
        is_allocated=cost_in.is_allocated,
        allocation_rule_id=cost_in.allocation_rule_id,
        allocation_rate=cost_in.allocation_rate,
        deductible_amount=cost_in.deductible_amount,
        status="DRAFT",
        remark=cost_in.remark,
    )

    db.add(cost)

    # 草稿不计入已审核金额。

    db.commit()
    db.refresh(cost)

    return ResponseModel(
        code=201, message="研发费用录入成功", data=RdCostResponse.model_validate(cost)
    )


@router.put("/rd-costs/{cost_id}", response_model=ResponseModel)
def update_rd_cost(
    *,
    db: Session = Depends(deps.get_db),
    cost_id: int,
    cost_in: RdCostUpdate,
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    更新研发费用
    """
    cost = get_or_404(db, RdCost, cost_id, "研发费用不存在")

    from app.core.auth import check_permission
    if not check_permission(current_user,"cost:manage",db):raise HTTPException(403,"无成本管理权限")
    if not current_user.tenant_id or current_user.tenant_id!=cost.tenant_id:raise HTTPException(404,"未找到本公司费用")
    if cost.source_type in ("TIMESHEET","CALCULATED","PAYROLL","PAYROLL_REV"):
        raise HTTPException(409,"请在原始工时或月结流程更正")
    # 只有草稿状态才能更新
    if cost.status != "DRAFT":
        raise HTTPException(status_code=400, detail="只有草稿状态的研发费用才能更新")

    # 更新字段
    update_data = cost_in.model_dump(exclude_unset=True)

    if "cost_type_id" in update_data and not db.query(RdCostType).filter(RdCostType.id==update_data["cost_type_id"],
        (RdCostType.tenant_id==current_user.tenant_id)|RdCostType.tenant_id.is_(None),RdCostType.category!="LABOR").first():
        raise HTTPException(422,"请核实非人工费用类型")
    if set(update_data)&{"source_type","rd_project_id","source_id","user_id","hours","hourly_rate","is_allocated","allocation_rule_id","status"}:
        raise HTTPException(409,"不得伪造自动来源")
    for field, value in update_data.items():
        setattr(cost, field, value)

    save_obj(db, cost)

    return ResponseModel(
        code=200, message="研发费用更新成功", data=RdCostResponse.model_validate(cost)
    )


@router.get("/{project_id}/cost-summary", response_model=ResponseModel)
def get_rd_project_cost_summary(
    *,
    db: Session = Depends(deps.get_db),
    project_id: int,
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    获取项目费用汇总
    """
    project = get_or_404(db, RdProject, project_id, "研发项目不存在")
    if not current_user.tenant_id or project.tenant_id!=current_user.tenant_id:raise HTTPException(404,"研发项目不存在")

    # 查询所有费用
    costs = (
        db.query(RdCost)
        .filter(RdCost.rd_project_id == project_id,RdCost.tenant_id==current_user.tenant_id, RdCost.status == "APPROVED")
        .all()
    )

    # 按类型汇总
    total_cost = Decimal(0)
    labor_cost = Decimal(0)
    material_cost = Decimal(0)
    depreciation_cost = Decimal(0)
    other_cost = Decimal(0)
    deductible_amount = Decimal(0)

    cost_by_type = {}

    for cost in costs:
        total_cost += cost.cost_amount
        if cost.deductible_amount:
            deductible_amount += cost.deductible_amount

        # 获取费用类型
        cost_type = db.query(RdCostType).filter(RdCostType.id == cost.cost_type_id).first()
        if cost_type:
            category = cost_type.category
            if category == "LABOR":
                labor_cost += cost.cost_amount
            elif category == "MATERIAL":
                material_cost += cost.cost_amount
            elif category == "DEPRECIATION":
                depreciation_cost += cost.cost_amount
            else:
                other_cost += cost.cost_amount

            # 按类型汇总
            type_name = cost_type.type_name
            if type_name not in cost_by_type:
                cost_by_type[type_name] = {
                    "type_name": type_name,
                    "category": category,
                    "total_amount": Decimal(0),
                    "deductible_amount": Decimal(0),
                    "count": 0,
                }
            cost_by_type[type_name]["total_amount"] += cost.cost_amount
            if cost.deductible_amount:
                cost_by_type[type_name]["deductible_amount"] += cost.deductible_amount
            cost_by_type[type_name]["count"] += 1

    summary = RdCostSummaryResponse(
        rd_project_id=project_id,
        rd_project_name=project.project_name,
        total_cost=total_cost,
        labor_cost=labor_cost,
        material_cost=material_cost,
        depreciation_cost=depreciation_cost,
        other_cost=other_cost,
        deductible_amount=deductible_amount,
        cost_by_type=list(cost_by_type.values()),
    )

    return ResponseModel(code=200, message="success", data=summary)


@router.post("/rd-costs/calc-labor", response_model=ResponseModel)
def calculate_labor_cost(
    *,
    db: Session = Depends(deps.get_db),
    calc_request: RdCostCalculateLaborRequest,
    current_user: User = Depends(security.require_permission("rd_project:read")),
) -> Any:
    """
    人工费用自动计算（工时×时薪）
    """
    from app.services.payroll_cost.accrual import estimate
    from app.services.payroll_cost.rules import RATE, money
    from app.core.auth import check_permission
    if not current_user.tenant_id or not check_permission(current_user,"hr:read_sensitive",db):
        raise HTTPException(403,"研发人工明细需要薪酬查看权限")
    if calc_request.start_date>calc_request.end_date:raise HTTPException(422,"请核对日期范围")
    project=db.query(RdProject).filter_by(id=calc_request.rd_project_id,tenant_id=current_user.tenant_id).first()
    if not project:raise HTTPException(404,"研发项目不存在")
    selected=calc_request.user_id
    if selected and not db.query(User.id).filter_by(id=selected,tenant_id=current_user.tenant_id).first():
        raise HTTPException(404,"人员不存在")
    query=db.query(Timesheet).filter(Timesheet.tenant_id==current_user.tenant_id,
        Timesheet.rd_project_id==project.id,Timesheet.status=="APPROVED",
        Timesheet.work_date.between(calc_request.start_date,calc_request.end_date))
    if selected:query=query.filter(Timesheet.user_id==selected)
    if calc_request.hourly_rate is not None and (not selected or calc_request.hourly_rate<=0):
        raise HTTPException(422,"指定费率须大于零且仅可为单个员工试算")
    total=Decimal(0)
    hours=Decimal(0)
    rates=set()
    fallback=0
    for ts in query.order_by(Timesheet.work_date,Timesheet.id):
        try:value,rate,flag=estimate(db,ts)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        if calc_request.hourly_rate is not None:
            rate=calc_request.hourly_rate
            value=money(rate*ts.hours*RATE[ts.overtime_type])
            flag=False
        hours+=ts.hours
        total+=value
        rates.add(rate)
        fallback+=int(flag)
    kind=db.query(RdCostType).filter(RdCostType.category=="LABOR",RdCostType.is_active,
        (RdCostType.tenant_id==current_user.tenant_id)|RdCostType.tenant_id.is_(None)).first()
    return ResponseModel(code=200,message="仅为已批研发工时试算，正式金额按财务关账版本",data=dict(
        rd_project_id=project.id,user_id=selected,start_date=calc_request.start_date,end_date=calc_request.end_date,
        total_hours=hours,total_cost=total,cost_amount=total,hourly_rate=next(iter(rates)) if len(rates)==1 else None,
        fallback_count=fallback,estimate_only=True,deductible_amount=None,cost_type_id=kind.id if kind else None))
