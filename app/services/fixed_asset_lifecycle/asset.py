# -*- coding: utf-8 -*-
"""固定资产卡片服务（验收附件门禁 ZG-085、政策偏离预警）。"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import FixedAsset
from app.schemas.fixed_asset_lifecycle import FixedAssetCreate, FixedAssetUpdate
from app.services.fixed_asset_lifecycle.numbers import build_no
from app.services.fixed_asset_lifecycle.policy import check_deviation, get_policy_by_category

MONEY = Decimal("0.01")
ASSET_STATUSES = frozenset({"IN_USE", "IDLE", "PENDING_SCRAP", "DISPOSED"})


def money(value: Decimal | float | int | str) -> Decimal:
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def calc_nbv(
    original_cost: Decimal,
    accumulated_depreciation: Decimal,
    impairment_provision: Decimal = Decimal("0"),
) -> Decimal:
    return money(original_cost - accumulated_depreciation - impairment_provision)


def monthly_depreciation(
    original_cost: Decimal,
    residual_rate: Decimal,
    useful_life_years: int,
) -> Decimal:
    if useful_life_years <= 0:
        return money(0)
    depreciable = original_cost * (Decimal("1") - residual_rate)
    months = useful_life_years * 12
    return money(depreciable / Decimal(months))


def _next_asset_code(db: Session, tenant_id: int) -> str:
    count = db.query(FixedAsset).filter(FixedAsset.tenant_id == tenant_id).count()
    return build_no("FA", count + 1)


def get_asset(db: Session, tenant_id: int | None, asset_id: int) -> FixedAsset:
    query = db.query(FixedAsset).filter(
        FixedAsset.id == asset_id,
        FixedAsset.is_active.is_(True),
    )
    if tenant_id is not None:
        query = query.filter(FixedAsset.tenant_id == tenant_id)
    row = query.first()
    if not row:
        raise ValueError("固定资产不存在或无权访问")
    return row


def create_asset(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: FixedAssetCreate,
) -> FixedAsset:
    attachment = (payload.acceptance_attachment_url or "").strip()
    if not attachment:
        raise ValueError("验收附件必传（ZG-085）：缺少 acceptance_attachment_url")

    policy = get_policy_by_category(db, tenant_id, payload.asset_category)
    useful_life = payload.useful_life_years
    residual = payload.residual_rate
    method = payload.depreciation_method or "STRAIGHT_LINE"

    if policy is not None:
        if useful_life is None:
            useful_life = policy.useful_life_years
        if residual is None:
            residual = policy.residual_rate
        if not payload.depreciation_method:
            method = policy.depreciation_method
    else:
        if useful_life is None:
            raise ValueError("未配置集团折旧政策时必须显式指定 useful_life_years")
        if residual is None:
            residual = Decimal("0.0500")

    residual = Decimal(residual)
    deviation = check_deviation(policy, useful_life, residual)
    if deviation and not payload.force_deviation:
        raise ValueError(
            "资产折旧参数偏离集团统一政策（ZG-087），请确认后设置 force_deviation=true 并走审批"
        )

    original = money(payload.original_cost)
    asset_code = _next_asset_code(db, tenant_id)
    row = FixedAsset(
        tenant_id=tenant_id,
        asset_code=asset_code,
        qr_code=f"QR-{asset_code}",
        asset_name=payload.asset_name,
        asset_category=payload.asset_category,
        company_entity=payload.company_entity,
        policy_id=policy.id if policy else None,
        useful_life_years=useful_life,
        residual_rate=residual,
        depreciation_method=method,
        policy_deviation=deviation,
        deviation_approved=False if deviation else True,
        acceptance_no=payload.acceptance_no,
        acceptance_attachment_url=attachment,
        custodian=payload.custodian,
        location=payload.location,
        original_cost=original,
        accumulated_depreciation=money(0),
        impairment_provision=money(0),
        net_book_value=original,
        status="IN_USE",
        acquire_date=payload.acquire_date,
        source_type=payload.source_type or "PURCHASE",
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_asset(
    db: Session,
    row: FixedAsset,
    payload: FixedAssetUpdate,
) -> FixedAsset:
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in ASSET_STATUSES:
        raise ValueError(f"非法资产状态: {data['status']}")
    if data.get("status") == "IDLE" and not data.get("idle_since") and not row.idle_since:
        from datetime import date

        data["idle_since"] = date.today()
    if "impairment_provision" in data:
        data["impairment_provision"] = money(data["impairment_provision"])
        data["net_book_value"] = calc_nbv(
            row.original_cost,
            row.accumulated_depreciation,
            data["impairment_provision"],
        )
    for key, value in data.items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def approve_deviation(
    db: Session,
    row: FixedAsset,
    approved: bool,
) -> FixedAsset:
    if not row.policy_deviation:
        raise ValueError("该资产未偏离集团政策，无需审批")
    if not approved:
        raise ValueError("偏离集团政策未获批准，资产不可入账使用")
    row.deviation_approved = True
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_assets(db: Session, tenant_id: int | None):
    query = db.query(FixedAsset).filter(FixedAsset.is_active.is_(True))
    if tenant_id is not None:
        query = query.filter(FixedAsset.tenant_id == tenant_id)
    return query.order_by(FixedAsset.id.desc())
