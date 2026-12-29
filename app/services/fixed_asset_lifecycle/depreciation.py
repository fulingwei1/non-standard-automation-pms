# -*- coding: utf-8 -*-
"""月度折旧自动计提测算。"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import (
    FixedAsset,
    FixedAssetDepreciationLine,
    FixedAssetDepreciationRun,
)
from app.services.fixed_asset_lifecycle.asset import calc_nbv, money, monthly_depreciation
from app.services.fixed_asset_lifecycle.journal import depreciation_journal
from app.services.fixed_asset_lifecycle.numbers import build_no


def _next_run_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(FixedAssetDepreciationRun)
        .filter(FixedAssetDepreciationRun.tenant_id == tenant_id)
        .count()
    )
    return build_no("FDR", count + 1)


def run_monthly_depreciation(
    db: Session,
    tenant_id: int,
    user_id: int,
    period: str,
) -> FixedAssetDepreciationRun:
    existing = (
        db.query(FixedAssetDepreciationRun)
        .filter(
            FixedAssetDepreciationRun.tenant_id == tenant_id,
            FixedAssetDepreciationRun.period == period,
        )
        .first()
    )
    if existing and existing.status == "POSTED":
        raise ValueError(f"{period} 折旧已过账，不可重复计提")
    if existing:
        db.query(FixedAssetDepreciationLine).filter(
            FixedAssetDepreciationLine.run_id == existing.id
        ).delete()
        run = existing
    else:
        run = FixedAssetDepreciationRun(
            tenant_id=tenant_id,
            run_no=_next_run_no(db, tenant_id),
            period=period,
            status="DRAFT",
            created_by=user_id,
        )
        db.add(run)
        db.flush()

    assets = (
        db.query(FixedAsset)
        .filter(
            FixedAsset.tenant_id == tenant_id,
            FixedAsset.is_active.is_(True),
            FixedAsset.status.in_(("IN_USE", "IDLE")),
        )
        .all()
    )
    total = money(0)
    lines: list[FixedAssetDepreciationLine] = []
    for asset in assets:
        if asset.policy_deviation and not asset.deviation_approved:
            continue
        residual_value = money(asset.original_cost * asset.residual_rate)
        floor = residual_value
        opening = money(asset.net_book_value)
        if opening <= floor:
            continue
        amount = monthly_depreciation(
            asset.original_cost, asset.residual_rate, asset.useful_life_years
        )
        if opening - amount < floor:
            amount = money(opening - floor)
        if amount <= 0:
            continue
        closing = money(opening - amount)
        line = FixedAssetDepreciationLine(
            tenant_id=tenant_id,
            run_id=run.id,
            asset_id=asset.id,
            asset_code=asset.asset_code,
            amount=amount,
            opening_nbv=opening,
            closing_nbv=closing,
        )
        db.add(line)
        lines.append(line)
        total = money(total + amount)

    run.total_amount = total
    run.asset_count = len(lines)
    run.journal_draft = depreciation_journal(period, total)
    run.status = "DRAFT"
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def post_depreciation_run(
    db: Session,
    tenant_id: int | None,
    run_id: int,
) -> FixedAssetDepreciationRun:
    query = db.query(FixedAssetDepreciationRun).filter(
        FixedAssetDepreciationRun.id == run_id
    )
    if tenant_id is not None:
        query = query.filter(FixedAssetDepreciationRun.tenant_id == tenant_id)
    run = query.first()
    if not run:
        raise ValueError("折旧批次不存在或无权访问")
    if run.status == "POSTED":
        raise ValueError("折旧批次已过账")

    lines = (
        db.query(FixedAssetDepreciationLine)
        .filter(FixedAssetDepreciationLine.run_id == run.id)
        .all()
    )
    for line in lines:
        asset = (
            db.query(FixedAsset)
            .filter(FixedAsset.id == line.asset_id)
            .first()
        )
        if not asset:
            continue
        asset.accumulated_depreciation = money(
            asset.accumulated_depreciation + line.amount
        )
        asset.net_book_value = calc_nbv(
            asset.original_cost,
            asset.accumulated_depreciation,
            asset.impairment_provision,
        )
        db.add(asset)

    run.status = "POSTED"
    run.posted_at = datetime.now(timezone.utc)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_run_with_lines(
    db: Session, tenant_id: int | None, run_id: int
) -> tuple[FixedAssetDepreciationRun, list[FixedAssetDepreciationLine]]:
    query = db.query(FixedAssetDepreciationRun).filter(
        FixedAssetDepreciationRun.id == run_id
    )
    if tenant_id is not None:
        query = query.filter(FixedAssetDepreciationRun.tenant_id == tenant_id)
    run = query.first()
    if not run:
        raise ValueError("折旧批次不存在或无权访问")
    lines = (
        db.query(FixedAssetDepreciationLine)
        .filter(FixedAssetDepreciationLine.run_id == run.id)
        .order_by(FixedAssetDepreciationLine.id.asc())
        .all()
    )
    return run, lines


def list_runs(db: Session, tenant_id: int | None):
    query = db.query(FixedAssetDepreciationRun)
    if tenant_id is not None:
        query = query.filter(FixedAssetDepreciationRun.tenant_id == tenant_id)
    return query.order_by(FixedAssetDepreciationRun.id.desc())
