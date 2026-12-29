# -*- coding: utf-8 -*-
"""样机/报废汇总与导出 API。"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.services.rd_prototype import RdPrototypeService

from .export_helpers import csv_response, excel_response

router = APIRouter()


@router.get("/summary")
def get_summary(
    rd_project_id: Optional[int] = Query(None, gt=0),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:read")),
):
    """按研发项目汇总样机数量、成本、去向占比与残值回收率。"""
    service = RdPrototypeService(db)
    return {
        "items": service.summary(
            current_user,
            rd_project_id=rd_project_id,
            date_from=date_from,
            date_to=date_to,
        )
    }


@router.get("/summary/export/csv")
def export_summary_csv(
    rd_project_id: Optional[int] = Query(None, gt=0),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出汇总 CSV。"""
    service = RdPrototypeService(db)
    items = service.summary(
        current_user,
        rd_project_id=rd_project_id,
        date_from=date_from,
        date_to=date_to,
    )
    header = [
        "研发项目ID",
        "项目编号",
        "项目名称",
        "样机数量",
        "归集成本合计",
        "报废账面成本",
        "残值回款",
        "残值回收率",
        "去向占比",
    ]
    data = [
        [
            row.get("rd_project_id") or "",
            row.get("rd_project_no") or "",
            row.get("rd_project_name") or "",
            row.get("prototype_count", 0),
            str(row.get("total_material_cost") or 0),
            str(row.get("scrap_total_book_cost") or 0),
            str(row.get("scrap_residual_received") or 0),
            row.get("residual_recovery_rate")
            if row.get("residual_recovery_rate") is not None
            else "",
            str(row.get("disposition_ratio") or {}),
        ]
        for row in items
    ]
    return csv_response("rd_prototype_summary", [header, *data])


@router.get("/summary/export/excel")
def export_summary_excel(
    rd_project_id: Optional[int] = Query(None, gt=0),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("rd_prototype:export")),
):
    """导出汇总 Excel。"""
    service = RdPrototypeService(db)
    items = service.summary(
        current_user,
        rd_project_id=rd_project_id,
        date_from=date_from,
        date_to=date_to,
    )
    columns = [
        {"key": "rd_project_id", "label": "研发项目ID"},
        {"key": "rd_project_no", "label": "项目编号"},
        {"key": "rd_project_name", "label": "项目名称"},
        {"key": "prototype_count", "label": "样机数量"},
        {"key": "total_material_cost", "label": "归集成本合计"},
        {"key": "scrap_total_book_cost", "label": "报废账面成本"},
        {"key": "scrap_residual_received", "label": "残值回款"},
        {"key": "residual_recovery_rate", "label": "残值回收率"},
        {"key": "disposition_ratio", "label": "去向占比"},
    ]
    data = [
        {
            "rd_project_id": row.get("rd_project_id"),
            "rd_project_no": row.get("rd_project_no"),
            "rd_project_name": row.get("rd_project_name"),
            "prototype_count": row.get("prototype_count", 0),
            "total_material_cost": float(row.get("total_material_cost") or 0),
            "scrap_total_book_cost": float(row.get("scrap_total_book_cost") or 0),
            "scrap_residual_received": float(row.get("scrap_residual_received") or 0),
            "residual_recovery_rate": row.get("residual_recovery_rate"),
            "disposition_ratio": str(row.get("disposition_ratio") or {}),
        }
        for row in items
    ]
    return excel_response("rd_prototype_summary", data, columns, "样机报废汇总")
