# -*- coding: utf-8 -*-
"""IPO 监盘底稿导出路由。"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.v1.endpoints.shipped_goods_audit.common import Database, ReadUser
from app.models.user import User
from app.services.shipped_goods_audit import export

router = APIRouter()


@router.get("/export/ipo-workpaper")
def export_ipo_workpaper(
    fmt: str = Query("zip", pattern="^(zip|json|csv)$"),
    db: Session = Database,
    current_user: User = ReadUser,
):
    tid = None if current_user.is_superuser else current_user.tenant_id
    if fmt == "json":
        content = export.export_json(db, tid)
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="ipo_shipped_goods_workpaper.json"'
            },
        )
    if fmt == "csv":
        payload = export.build_workpaper_payload(db, tid)
        content = export.to_csv_bytes(
            payload["ledgers"],
            [
                "ledger_no",
                "equipment_name",
                "customer_name",
                "book_amount",
                "status",
                "ship_date",
                "overdue_level",
                "site_address",
                "site_keeper",
            ],
        )
        return Response(
            content=content,
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="ipo_shipped_goods_ledgers.csv"'
            },
        )
    content = export.export_csv_bundle(db, tid)
    return StreamingResponse(
        iter([content]),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="ipo_shipped_goods_workpaper.zip"'
        },
    )
