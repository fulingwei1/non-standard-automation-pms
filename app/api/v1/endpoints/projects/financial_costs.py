# -*- coding: utf-8 -*-
"""财务项目成本兼容路由。

前端历史成本上传页使用 /projects/financial-costs；该静态路径必须在
/projects/{project_id} 动态路由之前注册。
"""

from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.project import FinancialProjectCost, Project
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.project import FinancialProjectCostResponse

router = APIRouter()


def _build_cost_response(cost: FinancialProjectCost) -> FinancialProjectCostResponse:
    data = {column.name: getattr(cost, column.name) for column in cost.__table__.columns}
    data["tax_amount"] = data.get("tax_amount") or Decimal("0")
    data["currency"] = data.get("currency") or "CNY"
    data["source_type"] = data.get("source_type") or "FINANCIAL_UPLOAD"
    data["is_verified"] = bool(data.get("is_verified"))
    data["uploaded_by_name"] = cost.uploader.real_name if cost.uploader else None
    data["verified_by_name"] = cost.verifier.real_name if cost.verifier else None
    return FinancialProjectCostResponse(**data)


@router.get("/financial-costs", response_model=PaginatedResponse[FinancialProjectCostResponse])
def list_financial_project_costs(
    db: Session = Depends(deps.get_db),
    pagination: PaginationParams = Depends(get_pagination_query),
    project_id: Optional[int] = Query(None, description="项目ID"),
    cost_type: Optional[str] = Query(None, description="成本类型"),
    cost_category: Optional[str] = Query(None, description="成本分类"),
    start_date: Optional[date] = Query(None, description="开始日期"),
    end_date: Optional[date] = Query(None, description="结束日期"),
    current_user: User = Depends(security.require_permission("finance:read")),
) -> Any:
    """获取财务手工录入的项目成本。"""
    from app.services.cost.controls import visible
    query=db.query(FinancialProjectCost).filter(FinancialProjectCost.tenant_id==current_user.tenant_id,FinancialProjectCost.source_type!="VOID_IMPORT",
        FinancialProjectCost.project_id.in_(visible(db,current_user).with_entities(Project.id)))
    from app.core.auth import check_permission
    if not check_permission(current_user,"hr:read_sensitive",db):
        query=query.filter(FinancialProjectCost.user_id.is_(None),FinancialProjectCost.hourly_rate.is_(None),
            FinancialProjectCost.cost_type!="LABOR")

    if project_id:
        query = query.filter(FinancialProjectCost.project_id == project_id)
    if cost_type:
        query = query.filter(FinancialProjectCost.cost_type == cost_type)
    if cost_category:
        query = query.filter(FinancialProjectCost.cost_category == cost_category)
    if start_date:
        query = query.filter(FinancialProjectCost.cost_date >= start_date)
    if end_date:
        query = query.filter(FinancialProjectCost.cost_date <= end_date)

    total = query.count()
    rows = apply_pagination(
        query.order_by(desc(FinancialProjectCost.cost_date), desc(FinancialProjectCost.id)),
        pagination.offset,
        pagination.limit,
    ).all()

    return PaginatedResponse(
        items=[_build_cost_response(row) for row in rows],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=pagination.pages_for_total(total),
    )


@router.get("/financial-costs/template")
def download_financial_cost_template(
    current_user: User = Depends(security.require_permission("finance:read")),
):
    """下载财务项目成本上传模板。"""
    try:
        from openpyxl import Workbook
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="Excel模板依赖未安装") from exc

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "财务项目成本"
    sheet.append(
        [
            "project_id",
            "project_code",
            "project_name",
            "cost_type",
            "cost_category",
            "cost_item",
            "amount",
            "tax_amount",
            "currency",
            "cost_date",
            "cost_month",
            "description",
            "location",
            "participants",
            "purpose",
            "user_name",
            "hours",
            "hourly_rate",
            "source_no",
            "invoice_no",
            "source_line",
        ]
    )
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="financial_cost_template.xlsx"'}
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


@router.post("/financial-costs/upload", response_model=ResponseModel)
async def upload_financial_project_costs(
    file: UploadFile = File(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("finance:create")),
) -> Any:
    from app.services.cost.importer import record
    if not file.filename or not file.filename.lower().endswith((".xlsx",".xlsm")):
        raise HTTPException(422,"请选择 Excel .xlsx 或 .xlsm 文件")
    result=record(db,current_user,await file.read(10*1024*1024+1))
    return ResponseModel(code=200,message="财务原单已核对",data=result)


@router.delete("/financial-costs/{cost_id}", response_model=ResponseModel)
def delete_financial_project_cost(
    cost_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("finance:delete")),
) -> Any:
    cost = db.query(FinancialProjectCost).filter(FinancialProjectCost.id == cost_id).first()
    if not cost:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="成本记录不存在")

    from app.services.cost.controls import require_project,check_delivery
    from app.services.cost.cost_basis import sync_project_actual_cost
    from app.models.project import ProjectCost
    if cost.tenant_id!=current_user.tenant_id:raise HTTPException(404,"未找到本公司成本")
    p=require_project(db,current_user,cost.project_id)
    check_delivery(db,p)
    if cost.source_type=="TIMESHEET" or cost.is_verified:raise HTTPException(409,"已核实或自动费用不能删除")
    if cost.source_type=="POSTED_IMPORT":
        record=db.query(ProjectCost).filter_by(source_type="FINANCIAL_IMPORT",source_id=cost.id,tenant_id=current_user.tenant_id).one()
        record.cost_basis="CANCELLED"
        cost.source_type="VOID_IMPORT"
        sync_project_actual_cost(db,cost.project_id)
    elif cost.source_type=="VOID_IMPORT":raise HTTPException(409,"该费用已经撤销")
    else:db.delete(cost)
    db.commit()
    return ResponseModel(code=200, message="删除成功")
