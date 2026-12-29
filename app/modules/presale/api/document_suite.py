# -*- coding: utf-8 -*-
"""售前五件套：技术协议 / 商务合同草稿 / 同源版本链 API。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.presale.models.document_suite import (
    PresaleCommercialRedlineConfig,
    PresaleContractDraft,
    PresaleTechnicalAgreement,
)
from app.modules.presale.services import document_suite as suite
from app.modules.presale.services.document_suite.redline_service import (
    get_or_create_redline_config,
    serialize_redline_config,
)

Current = Depends(security.get_current_active_user)
Database = Depends(deps.get_db)


def _ready(db: Session = Database):
    inspector = inspect(db.connection())
    required = (
        PresaleTechnicalAgreement.__tablename__,
        PresaleContractDraft.__tablename__,
        PresaleCommercialRedlineConfig.__tablename__,
    )
    missing = [name for name in required if not inspector.has_table(name)]
    if missing:
        raise HTTPException(
            503,
            "当前环境尚未安装售前五件套表，请先执行 20270102_presale_document_suite 迁移",
        )


router = APIRouter(
    prefix="/document-suite",
    tags=["售前五件套文档"],
    dependencies=[Depends(deps.require_module("presale")), Depends(_ready)],
)


class GenerateAgreementRequest(BaseModel):
    opportunity_id: int = Field(..., description="商机ID")
    force_new: bool = Field(False, description="强制生成新版本")


class UpdateAgreementContentRequest(BaseModel):
    content: Dict[str, Any] = Field(..., description="结构化条款内容")


class GenerateContractDraftRequest(BaseModel):
    opportunity_id: int
    quote_id: int
    quote_version_id: Optional[int] = None
    contract_template_id: Optional[int] = None
    payment_plan: Optional[List[Dict[str, Any]]] = None
    warranty_months: int = 12
    penalty_ratio: float = 10.0
    force_new: bool = False


class UpdateContractDraftRequest(BaseModel):
    content: Optional[Dict[str, Any]] = None
    payment_plan: Optional[List[Dict[str, Any]]] = None
    warranty_months: Optional[int] = None
    penalty_ratio: Optional[float] = None


class ConvertContractRequest(BaseModel):
    skip_g3_validation: bool = False
    allow_special_approval: bool = False


class RegenerateRequest(BaseModel):
    target: str = Field("all", description="all/technical_agreement/contract_draft")
    quote_id: Optional[int] = None
    contract_template_id: Optional[int] = None


class RedlineConfigUpdate(BaseModel):
    min_advance_ratio: Optional[float] = None
    min_pre_ship_collected_ratio: Optional[float] = None
    max_warranty_retention_ratio: Optional[float] = None
    max_warranty_months: Optional[int] = None
    min_gross_margin: Optional[float] = None
    max_penalty_ratio: Optional[float] = None


@router.post("/technical-agreements/generate")
def generate_agreement(
    body: GenerateAgreementRequest,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:write")),
):
    return suite.generate_technical_agreement(
        db, current_user, opportunity_id=body.opportunity_id, force_new=body.force_new
    )


@router.get("/technical-agreements")
def list_agreements(
    opportunity_id: int = Query(...),
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:read")),
):
    return suite.list_technical_agreements(
        db, current_user, opportunity_id=opportunity_id
    )


@router.get("/technical-agreements/{agreement_id}")
def get_agreement(
    agreement_id: int,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:read")),
):
    return suite.get_technical_agreement(db, current_user, agreement_id)


@router.put("/technical-agreements/{agreement_id}/content")
def update_agreement_content(
    agreement_id: int,
    body: UpdateAgreementContentRequest,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:write")),
):
    return suite.update_technical_agreement_content(
        db, current_user, agreement_id, body.content
    )


@router.post("/technical-agreements/{agreement_id}/submit-review")
def submit_agreement_review(
    agreement_id: int,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:write")),
):
    return suite.submit_technical_agreement_review(db, current_user, agreement_id)


@router.post("/technical-agreements/{agreement_id}/finalize")
def finalize_agreement(
    agreement_id: int,
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:agreement:approve")
    ),
):
    return suite.finalize_technical_agreement(db, current_user, agreement_id)


@router.post("/technical-agreements/{agreement_id}/sync-acceptance")
def sync_acceptance(
    agreement_id: int,
    project_id: Optional[int] = Query(None),
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:agreement:approve")
    ),
):
    return suite.sync_acceptance_baseline(
        db, current_user, agreement_id, project_id=project_id
    )


@router.get("/technical-agreements/{agreement_id}/export")
def export_agreement(
    agreement_id: int,
    fmt: str = Query("docx", pattern="^(docx|pdf)$"),
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:read")),
):
    data, media, filename = suite.export_technical_agreement(
        db, current_user, agreement_id, fmt
    )
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/contract-drafts/generate")
def generate_draft(
    body: GenerateContractDraftRequest,
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:write")
    ),
):
    return suite.generate_contract_draft(
        db,
        current_user,
        opportunity_id=body.opportunity_id,
        quote_id=body.quote_id,
        quote_version_id=body.quote_version_id,
        contract_template_id=body.contract_template_id,
        payment_plan=body.payment_plan,
        warranty_months=body.warranty_months,
        penalty_ratio=body.penalty_ratio,
        force_new=body.force_new,
    )


@router.get("/contract-drafts")
def list_drafts(
    opportunity_id: int = Query(...),
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:read")
    ),
):
    return suite.list_contract_drafts(db, current_user, opportunity_id=opportunity_id)


@router.get("/contract-drafts/{draft_id}")
def get_draft(
    draft_id: int,
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:read")
    ),
):
    return suite.get_contract_draft(db, current_user, draft_id)


@router.put("/contract-drafts/{draft_id}")
def update_draft(
    draft_id: int,
    body: UpdateContractDraftRequest,
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:write")
    ),
):
    return suite.update_contract_draft_content(
        db,
        current_user,
        draft_id,
        content=body.content,
        payment_plan=body.payment_plan,
        warranty_months=body.warranty_months,
        penalty_ratio=body.penalty_ratio,
    )


@router.post("/contract-drafts/{draft_id}/convert")
def convert_draft(
    draft_id: int,
    body: ConvertContractRequest = Body(default_factory=ConvertContractRequest),
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:approve")
    ),
):
    return suite.convert_draft_to_formal_contract(
        db,
        current_user,
        draft_id,
        skip_g3_validation=body.skip_g3_validation,
        allow_special_approval=body.allow_special_approval,
    )


@router.get("/contract-drafts/{draft_id}/export")
def export_draft(
    draft_id: int,
    fmt: str = Query("docx", pattern="^(docx|pdf)$"),
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:read")
    ),
):
    data, media, filename = suite.export_contract_draft(db, current_user, draft_id, fmt)
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/redline-config")
def get_redline_config(
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:read")
    ),
):
    if current_user.tenant_id is None:
        raise HTTPException(403, "当前用户未关联租户")
    row = get_or_create_redline_config(db, int(current_user.tenant_id))
    db.commit()
    return serialize_redline_config(row)


@router.put("/redline-config")
def update_redline_config(
    body: RedlineConfigUpdate,
    db: Session = Database,
    current_user: User = Depends(
        security.require_permission("presale:contract_draft:approve")
    ),
):
    if current_user.tenant_id is None:
        raise HTTPException(403, "当前用户未关联租户")
    row = get_or_create_redline_config(db, int(current_user.tenant_id))
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_redline_config(row)


@router.get("/opportunities/{opportunity_id}")
def get_suite(
    opportunity_id: int = Path(..., description="商机ID"),
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:read")),
):
    """五件套同源状态一屏查询。"""
    return suite.get_document_suite(db, current_user, opportunity_id)


@router.post("/opportunities/{opportunity_id}/detect-drift")
def detect_drift(
    opportunity_id: int,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:read")),
):
    """手动触发失步检测。"""
    return suite.mark_downstream_out_of_sync(db, current_user, opportunity_id)


@router.post("/opportunities/{opportunity_id}/regenerate")
def regenerate(
    opportunity_id: int,
    body: RegenerateRequest,
    db: Session = Database,
    current_user: User = Depends(security.require_permission("presale:agreement:write")),
):
    """按最新上游一键重拟（保留历史版本）。"""
    if body.target in {"all", "contract_draft"}:
        if not security.check_permission(
            current_user, "presale:contract_draft:write", db
        ):
            raise HTTPException(403, "缺少权限 presale:contract_draft:write")
    return suite.regenerate_from_upstream(
        db,
        current_user,
        opportunity_id,
        target=body.target,
        quote_id=body.quote_id,
        contract_template_id=body.contract_template_id,
    )
