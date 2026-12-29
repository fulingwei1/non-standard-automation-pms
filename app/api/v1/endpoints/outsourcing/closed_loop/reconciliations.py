# -*- coding: utf-8 -*-
"""外协闭环：对账与 CSV 导出 API。"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.outsourcing_closed_loop import (
    ReconciliationCreate,
    ReconciliationGenerate,
    ReconciliationResponse,
)
from app.services.outsourcing_closed_loop.constants import PERM_APPROVE, PERM_CREATE, PERM_READ
from app.services.outsourcing_closed_loop.reconciliation_service import ReconciliationService

from .csv_export import csv_file

router = APIRouter()


@router.get("/reconciliations")
def list_reconciliations(
    keyword: Optional[str] = Query(None),
    vendor_id: Optional[int] = Query(None),
    project_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """对账单列表。"""
    data = ReconciliationService(db).list_statements(
        current_user, pagination, keyword, vendor_id, project_id, status
    )
    data["items"] = [ReconciliationResponse.model_validate(row) for row in data["items"]]
    return data


@router.post("/reconciliations", response_model=ReconciliationResponse)
def create_reconciliation(
    data: ReconciliationCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """手工创建对账单。"""
    return ReconciliationService(db).create_statement(data, current_user)


@router.post("/reconciliations/generate", response_model=ReconciliationResponse)
def generate_reconciliation(
    data: ReconciliationGenerate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_CREATE)),
):
    """按供应商/项目与账期生成对账单。"""
    return ReconciliationService(db).generate(data, current_user)


@router.get("/reconciliations/{statement_id}", response_model=ReconciliationResponse)
def get_reconciliation(
    statement_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """对账单详情。"""
    return ReconciliationService(db).get_statement(statement_id, current_user)


@router.post("/reconciliations/{statement_id}/confirm", response_model=ReconciliationResponse)
def confirm_reconciliation(
    statement_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_APPROVE)),
):
    """确认对账并锁定。"""
    return ReconciliationService(db).confirm_statement(statement_id, current_user)


@router.get("/reconciliations/{statement_id}/export.csv")
def export_reconciliation_csv(
    statement_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission(PERM_READ)),
):
    """导出对账单 CSV。"""
    service = ReconciliationService(db)
    statement = service.get_statement(statement_id, current_user)
    rows = service.csv_rows(statement_id, current_user)
    return csv_file(statement.statement_no, rows)
