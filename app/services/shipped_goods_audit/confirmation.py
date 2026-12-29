# -*- coding: utf-8 -*-
"""IPO 发出商品函证服务。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.shipped_goods_audit import (
    ConfirmationCampaign,
    ConfirmationLetter,
    ShippedGoodsLedger,
)
from app.schemas.shipped_goods_audit import (
    ConfirmationCampaignCreate,
    ConfirmationLetterUpdate,
)
from app.services.shipped_goods_audit.ledger import OPEN_STATUSES
from app.services.shipped_goods_audit.numbers import build_no


def _next_campaign_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(ConfirmationCampaign)
        .filter(ConfirmationCampaign.tenant_id == tenant_id)
        .count()
    )
    return build_no("SGC", count + 1)


def _next_letter_no(db: Session, tenant_id: int, seq: int) -> str:
    return build_no("SGLT", seq)


def create_campaign(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: ConfirmationCampaignCreate,
) -> ConfirmationCampaign:
    row = ConfirmationCampaign(
        tenant_id=tenant_id,
        campaign_no=_next_campaign_no(db, tenant_id),
        title=payload.title,
        balance_sheet_date=payload.balance_sheet_date,
        status="DRAFT",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def generate_letters(
    db: Session,
    campaign: ConfirmationCampaign,
    send_date: date | None = None,
) -> list[ConfirmationLetter]:
    """按资产负债表日生成未终验发出商品函证任务。"""
    if campaign.status == "CLOSED":
        raise ValueError("已关闭的函证活动不可再生成函证")

    ledgers = (
        db.query(ShippedGoodsLedger)
        .filter(
            ShippedGoodsLedger.tenant_id == campaign.tenant_id,
            ShippedGoodsLedger.is_active.is_(True),
            ShippedGoodsLedger.status.in_(OPEN_STATUSES),
            ShippedGoodsLedger.ship_date <= campaign.balance_sheet_date,
        )
        .order_by(ShippedGoodsLedger.customer_name, ShippedGoodsLedger.id)
        .all()
    )

    existing = {
        letter.ledger_id
        for letter in db.query(ConfirmationLetter)
        .filter(ConfirmationLetter.campaign_id == campaign.id)
        .all()
        if letter.ledger_id
    }

    base_seq = (
        db.query(ConfirmationLetter)
        .filter(ConfirmationLetter.tenant_id == campaign.tenant_id)
        .count()
    )
    created: list[ConfirmationLetter] = []
    for idx, ledger in enumerate(ledgers, start=1):
        if ledger.id in existing:
            continue
        letter = ConfirmationLetter(
            tenant_id=campaign.tenant_id,
            campaign_id=campaign.id,
            ledger_id=ledger.id,
            customer_id=ledger.customer_id,
            customer_name=ledger.customer_name,
            letter_no=_next_letter_no(db, campaign.tenant_id, base_seq + idx),
            send_date=send_date,
            reply_status="PENDING",
            book_amount=ledger.book_amount or Decimal("0.00"),
        )
        db.add(letter)
        created.append(letter)

    if created:
        campaign.status = "ISSUED"
        db.commit()
        for letter in created:
            db.refresh(letter)
    return created


def update_letter(
    db: Session,
    letter: ConfirmationLetter,
    payload: ConfirmationLetterUpdate,
) -> ConfirmationLetter:
    data = payload.model_dump(exclude_unset=True)
    reply_status = data.get("reply_status")
    if reply_status and reply_status not in (
        "PENDING",
        "MATCHED",
        "MISMATCHED",
        "NO_REPLY",
    ):
        raise ValueError("无效的回函状态")
    for key, value in data.items():
        setattr(letter, key, value)
    if reply_status == "MISMATCHED" and not letter.mismatch_note:
        raise ValueError("不符回函必须填写差异说明")
    db.commit()
    db.refresh(letter)
    return letter


def close_campaign(db: Session, campaign: ConfirmationCampaign) -> ConfirmationCampaign:
    campaign.status = "CLOSED"
    db.commit()
    db.refresh(campaign)
    return campaign


def get_campaign(db: Session, campaign_id: int) -> ConfirmationCampaign | None:
    return (
        db.query(ConfirmationCampaign)
        .filter(ConfirmationCampaign.id == campaign_id)
        .first()
    )


def get_letter(db: Session, letter_id: int) -> ConfirmationLetter | None:
    return (
        db.query(ConfirmationLetter).filter(ConfirmationLetter.id == letter_id).first()
    )


def campaign_stats(db: Session, campaign_id: int) -> dict:
    letters = (
        db.query(ConfirmationLetter)
        .filter(ConfirmationLetter.campaign_id == campaign_id)
        .all()
    )
    pending = sum(1 for letter in letters if letter.reply_status == "PENDING")
    return {"letter_count": len(letters), "pending_count": pending}
