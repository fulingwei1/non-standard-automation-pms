# -*- coding: utf-8 -*-
"""发出商品函证路由。"""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.endpoints.shipped_goods_audit.common import (
    Database,
    ReadUser,
    WriteUser,
    call,
    tenant_id,
)
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.shipped_goods_audit import ConfirmationCampaign, ConfirmationLetter
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.shipped_goods_audit import (
    ConfirmationCampaignCreate,
    ConfirmationCampaignResponse,
    ConfirmationLetterResponse,
    ConfirmationLetterUpdate,
)
from app.services.shipped_goods_audit import confirmation

router = APIRouter()


@router.get("/campaigns", response_model=ResponseModel)
def list_campaigns(
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = db.query(ConfirmationCampaign).order_by(ConfirmationCampaign.id.desc())
    total = query.count()
    rows = apply_pagination(query, pagination.offset, pagination.limit).all()
    items = []
    for row in rows:
        stats = confirmation.campaign_stats(db, row.id)
        data = ConfirmationCampaignResponse.model_validate(row).model_dump()
        data.update(stats)
        items.append(data)
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        },
    )


@router.post("/campaigns", response_model=ResponseModel[ConfirmationCampaignResponse])
def create_campaign(
    payload: ConfirmationCampaignCreate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    row = confirmation.create_campaign(
        db, tenant_id(current_user), current_user.id, payload
    )
    return ResponseModel(
        code=200,
        message="created",
        data=ConfirmationCampaignResponse.model_validate(row),
    )


@router.post("/campaigns/{campaign_id}/generate-letters", response_model=ResponseModel)
def generate_letters(
    campaign_id: int,
    send_date: Optional[date] = Query(None),
    db: Session = Database,
    current_user: User = WriteUser,
):
    campaign = confirmation.get_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(404, "函证活动不存在")
    created = call(confirmation.generate_letters, db, campaign, send_date)
    return ResponseModel(
        code=200,
        message="generated",
        data={
            "created_count": len(created),
            "items": [ConfirmationLetterResponse.model_validate(r) for r in created],
        },
    )


@router.post(
    "/campaigns/{campaign_id}/close",
    response_model=ResponseModel[ConfirmationCampaignResponse],
)
def close_campaign(
    campaign_id: int,
    db: Session = Database,
    current_user: User = WriteUser,
):
    campaign = confirmation.get_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(404, "函证活动不存在")
    row = confirmation.close_campaign(db, campaign)
    return ResponseModel(
        code=200,
        message="closed",
        data=ConfirmationCampaignResponse.model_validate(row),
    )


@router.get("/letters", response_model=ResponseModel)
def list_letters(
    campaign_id: Optional[int] = Query(None),
    reply_status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    current_user: User = ReadUser,
):
    query = db.query(ConfirmationLetter)
    if campaign_id:
        query = query.filter(ConfirmationLetter.campaign_id == campaign_id)
    if reply_status:
        query = query.filter(ConfirmationLetter.reply_status == reply_status)
    query = apply_keyword_filter(
        query, ConfirmationLetter, keyword, ["letter_no", "customer_name"]
    )
    total = query.count()
    rows = apply_pagination(
        query.order_by(ConfirmationLetter.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "items": [ConfirmationLetterResponse.model_validate(r) for r in rows],
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
        },
    )


@router.patch(
    "/letters/{letter_id}",
    response_model=ResponseModel[ConfirmationLetterResponse],
)
def update_letter(
    letter_id: int,
    payload: ConfirmationLetterUpdate,
    db: Session = Database,
    current_user: User = WriteUser,
):
    letter = confirmation.get_letter(db, letter_id)
    if not letter:
        raise HTTPException(404, "函证不存在")
    row = call(confirmation.update_letter, db, letter, payload)
    return ResponseModel(
        code=200,
        message="updated",
        data=ConfirmationLetterResponse.model_validate(row),
    )
