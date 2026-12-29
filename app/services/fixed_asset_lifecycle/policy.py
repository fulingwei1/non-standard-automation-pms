# -*- coding: utf-8 -*-
"""集团统一折旧政策服务（ZG-050/051/087）。"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import FixedAssetPolicy
from app.schemas.fixed_asset_lifecycle import (
    FixedAssetPolicyCreate,
    FixedAssetPolicyUpdate,
)
from app.services.fixed_asset_lifecycle.numbers import build_no


def _next_policy_code(db: Session, tenant_id: int) -> str:
    count = (
        db.query(FixedAssetPolicy)
        .filter(FixedAssetPolicy.tenant_id == tenant_id)
        .count()
    )
    return build_no("FAP", count + 1)


def get_policy_by_category(
    db: Session, tenant_id: int, asset_category: str
) -> FixedAssetPolicy | None:
    return (
        db.query(FixedAssetPolicy)
        .filter(
            FixedAssetPolicy.tenant_id == tenant_id,
            FixedAssetPolicy.asset_category == asset_category,
            FixedAssetPolicy.is_active.is_(True),
        )
        .first()
    )


def create_policy(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: FixedAssetPolicyCreate,
) -> FixedAssetPolicy:
    existing = get_policy_by_category(db, tenant_id, payload.asset_category)
    if existing:
        raise ValueError(f"资产类别已存在集团政策: {payload.asset_category}")
    row = FixedAssetPolicy(
        tenant_id=tenant_id,
        policy_code=_next_policy_code(db, tenant_id),
        asset_category=payload.asset_category,
        useful_life_years=payload.useful_life_years,
        residual_rate=payload.residual_rate or Decimal("0.0500"),
        depreciation_method=payload.depreciation_method or "STRAIGHT_LINE",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_policy(
    db: Session,
    row: FixedAssetPolicy,
    payload: FixedAssetPolicyUpdate,
) -> FixedAssetPolicy:
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_policies(db: Session, tenant_id: int | None):
    query = db.query(FixedAssetPolicy).filter(FixedAssetPolicy.is_active.is_(True))
    if tenant_id is not None:
        query = query.filter(FixedAssetPolicy.tenant_id == tenant_id)
    return query.order_by(FixedAssetPolicy.id.desc())


def check_deviation(
    policy: FixedAssetPolicy | None,
    useful_life_years: int,
    residual_rate: Decimal,
) -> bool:
    if policy is None:
        return False
    return (
        int(useful_life_years) != int(policy.useful_life_years)
        or Decimal(residual_rate) != Decimal(policy.residual_rate)
    )
