"""售前多档配置方案只读/导出接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.presale.models.lifecycle import (
    PresaleEvent,
    PresaleFlow,
    PresaleFlowConfigTier,
    PresaleSource,
)
from app.modules.presale.services.lifecycle import access, config_tiers
from app.modules.presale.services.project_library import require_modules as _modules
from app.modules.presale.services.quotation_pdf_service import QuotationPDFService

Current = Depends(security.get_current_active_user)
Database = Depends(deps.get_db)


def _ready(db: Session = Database):
    inspector = inspect(db.connection())
    if not all(
        inspector.has_table(m.__tablename__)
        for m in (PresaleFlow, PresaleSource, PresaleEvent)
    ):
        raise HTTPException(
            503, "当前环境尚未安装售前流程表，请先执行 20261221_presale_flow 迁移"
        )
    if not inspector.has_table(PresaleFlowConfigTier.__tablename__):
        raise HTTPException(
            503,
            "当前环境尚未安装多档配置表，请先执行 20270101_presale_config_tiers 迁移",
        )


router = APIRouter(
    prefix="/flows",
    tags=["售前多档配置报价"],
    dependencies=[Depends(deps.require_module("sales")), Depends(_ready)],
)


def _context(db, user, ticket_id):
    ticket = access.ticket_for(db, user, ticket_id)
    flow = access.workflow_for(db, user, ticket_id)
    if not flow:
        raise HTTPException(404, "当前工单尚未提取需求")
    return ticket, flow


@router.get("/{ticket_id}/config-tiers")
def list_config_tiers(
    ticket_id: int,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("quote_tier:read")),
):
    """并排查看同工单多档配置方案（有 cost:read 才含成本/毛利）。"""
    ticket, flow = _context(db, current_user, ticket_id)
    del ticket
    access.demand(db, current_user, "quote_tier:read")
    _modules(db, current_user, "project", "cost-finance", "bom-material")
    config_tiers.ensure_legacy_tier(db, flow)
    include_cost = access.allowed(db, current_user, "cost:read")
    return config_tiers.comparison_view(db, flow, include_cost=include_cost)


@router.get("/{ticket_id}/comparison-pdf")
def export_comparison_pdf(
    ticket_id: int,
    include_margin: bool = Query(False),
    revision: int = Query(ge=1),
    db: Session = Database,
    current_user: User = Depends(security.require_permission("quote_tier:export")),
):
    """
    导出多档对比 PDF。
    客户版（默认）需 quote_tier:export，不含成本底价/毛利；
    内部评审版另需 quote_tier:export_internal + cost:read。
    """
    ticket, flow = _context(db, current_user, ticket_id)
    if revision != flow.revision:
        raise HTTPException(409, "工单版本已变化，请先刷新确认")
    if include_margin:
        if not security.check_permission(
            current_user, "quote_tier:export_internal", db
        ):
            raise HTTPException(403, "权限不足: quote_tier:export_internal")
        access.demand(db, current_user, "cost:read")
        _modules(db, current_user, "cost-finance")
    try:
        payload = config_tiers.build_comparison_payload(
            db, flow, include_cost=include_margin
        )
        if not include_margin:
            for row in payload:
                row.pop("cost_total", None)
                row.pop("gross_margin", None)
                row.pop("margin_policy", None)
                for item in row.get("items") or []:
                    item.pop("unit_cost", None)
                    item.pop("source_price", None)
                    item.pop("cost_total", None)
                    item.pop("evidence", None)
        path = QuotationPDFService().generate_comparison_pdf(
            tiers=payload, include_margin=include_margin
        )
        with open(path, "rb") as handle:
            contents = handle.read()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    suffix = "internal" if include_margin else "customer"
    return Response(
        content=contents,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="tier-compare-{ticket.id}-r{flow.revision}-{suffix}.pdf"'
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
