# -*- coding: utf-8 -*-
"""固定资产处置审批与入账。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import FixedAsset, FixedAssetDisposal
from app.schemas.fixed_asset_lifecycle import DisposalCreate
from app.services.fixed_asset_lifecycle.asset import get_asset, money
from app.services.fixed_asset_lifecycle.journal import disposal_journal
from app.services.fixed_asset_lifecycle.numbers import build_no


def _next_disposal_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(FixedAssetDisposal)
        .filter(FixedAssetDisposal.tenant_id == tenant_id)
        .count()
    )
    return build_no("FAD", count + 1)


def create_disposal(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: DisposalCreate,
) -> FixedAssetDisposal:
    asset = get_asset(db, tenant_id, payload.asset_id)
    if asset.status == "DISPOSED":
        raise ValueError("资产已处置，不可重复发起")
    proceeds = money(payload.disposal_proceeds or 0)
    nbv = money(asset.net_book_value)
    # 损益 = 净值 - 处置收入（正数表示损失）
    gain_or_loss = money(nbv - proceeds)
    row = FixedAssetDisposal(
        tenant_id=tenant_id,
        disposal_no=_next_disposal_no(db, tenant_id),
        asset_id=asset.id,
        asset_code=asset.asset_code,
        disposal_type=payload.disposal_type,
        disposal_date=payload.disposal_date,
        original_cost=money(asset.original_cost),
        accumulated_depreciation=money(asset.accumulated_depreciation),
        impairment_provision=money(asset.impairment_provision),
        net_book_value=nbv,
        disposal_proceeds=proceeds,
        gain_or_loss=gain_or_loss,
        status="PENDING",
        journal_draft=disposal_journal(
            payload.disposal_type,
            money(asset.original_cost),
            money(asset.accumulated_depreciation),
            money(asset.impairment_provision),
            nbv,
            proceeds,
            gain_or_loss,
        ),
        notes=payload.notes,
        created_by=user_id,
    )
    asset.status = "PENDING_SCRAP"
    db.add(asset)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_disposal(
    db: Session, tenant_id: int | None, disposal_id: int
) -> FixedAssetDisposal:
    query = db.query(FixedAssetDisposal).filter(FixedAssetDisposal.id == disposal_id)
    if tenant_id is not None:
        query = query.filter(FixedAssetDisposal.tenant_id == tenant_id)
    row = query.first()
    if not row:
        raise ValueError("处置单不存在或无权访问")
    return row


def decide_disposal(
    db: Session,
    row: FixedAssetDisposal,
    user_id: int,
    approved: bool,
) -> FixedAssetDisposal:
    if row.status not in ("DRAFT", "PENDING"):
        raise ValueError("处置单当前状态不可审批")
    row.approved_by = user_id
    row.approved_at = datetime.now(timezone.utc)
    if not approved:
        row.status = "REJECTED"
        asset = db.query(FixedAsset).filter(FixedAsset.id == row.asset_id).first()
        if asset and asset.status == "PENDING_SCRAP":
            asset.status = "IN_USE"
            db.add(asset)
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    row.status = "APPROVED"
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def post_disposal(
    db: Session, row: FixedAssetDisposal
) -> FixedAssetDisposal:
    if row.status != "APPROVED":
        raise ValueError("仅已审批处置单可入账")
    asset = db.query(FixedAsset).filter(FixedAsset.id == row.asset_id).first()
    if not asset:
        raise ValueError("关联资产不存在")
    asset.status = "DISPOSED"
    asset.net_book_value = money(0)
    asset.accumulated_depreciation = money(asset.original_cost - asset.impairment_provision)
    db.add(asset)
    row.status = "POSTED"
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_disposals(db: Session, tenant_id: int | None):
    query = db.query(FixedAssetDisposal)
    if tenant_id is not None:
        query = query.filter(FixedAssetDisposal.tenant_id == tenant_id)
    return query.order_by(FixedAssetDisposal.id.desc())
