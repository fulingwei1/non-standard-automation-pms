# -*- coding: utf-8 -*-
"""样机/存货用途转换闭环（ZG-019/081/082/148）。"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.fixed_asset_lifecycle import FixedAsset, PrototypeAssetConversion
from app.schemas.fixed_asset_lifecycle import CONVERSION_PATHS, ConversionCreate
from app.services.fixed_asset_lifecycle.asset import money
from app.services.fixed_asset_lifecycle.journal import conversion_journal
from app.services.fixed_asset_lifecycle.numbers import build_no
from app.services.fixed_asset_lifecycle.policy import get_policy_by_category

AFTER_ACCOUNTS = {
    "PROTOTYPE_TO_FIXED_ASSET": "固定资产",
    "PROTOTYPE_TO_LONG_TERM_PREPAID": "长期待摊费用",
    "PROTOTYPE_TO_INVENTORY_SALES": "库存商品/主营业务成本",
    "INVENTORY_TO_FIXED_ASSET": "固定资产",
}


def _next_conversion_no(db: Session, tenant_id: int) -> str:
    count = (
        db.query(PrototypeAssetConversion)
        .filter(PrototypeAssetConversion.tenant_id == tenant_id)
        .count()
    )
    return build_no("PAC", count + 1)


def _validate_payload(payload: ConversionCreate) -> None:
    if payload.conversion_path not in CONVERSION_PATHS:
        raise ValueError(
            f"非法转换路径，仅支持: {', '.join(CONVERSION_PATHS)}"
        )
    if payload.conversion_path == "PROTOTYPE_TO_LONG_TERM_PREPAID":
        if not payload.amortization_months:
            raise ValueError("转长期待摊必须指定 amortization_months（ZG-019）")
    if payload.conversion_path == "PROTOTYPE_TO_INVENTORY_SALES":
        if payload.sales_revenue is None:
            raise ValueError("转销售必须指定 sales_revenue（ZG-148）")
    if payload.conversion_path in (
        "PROTOTYPE_TO_FIXED_ASSET",
        "INVENTORY_TO_FIXED_ASSET",
    ):
        if not (payload.acceptance_attachment_url or "").strip():
            raise ValueError("转固须上传验收附件（ZG-085）")
        if not payload.asset_category:
            raise ValueError("转固须指定 asset_category")


def create_conversion(
    db: Session,
    tenant_id: int,
    user_id: int,
    payload: ConversionCreate,
) -> PrototypeAssetConversion:
    _validate_payload(payload)
    before_cost = money(payload.before_original_cost)
    before_accum = money(payload.before_accumulated or 0)
    before_nbv = money(before_cost - before_accum)
    if before_nbv < 0:
        raise ValueError("转换前净值不能为负")

    after_account = AFTER_ACCOUNTS[payload.conversion_path]
    after_value = before_nbv
    sales_revenue = (
        money(payload.sales_revenue)
        if payload.sales_revenue is not None
        else None
    )
    cogs = before_nbv if payload.conversion_path == "PROTOTYPE_TO_INVENTORY_SALES" else None

    row = PrototypeAssetConversion(
        tenant_id=tenant_id,
        conversion_no=_next_conversion_no(db, tenant_id),
        conversion_path=payload.conversion_path,
        source_ref=payload.source_ref,
        source_name=payload.source_name,
        company_entity=payload.company_entity,
        before_original_cost=before_cost,
        before_accumulated=before_accum,
        before_net_value=before_nbv,
        after_account=after_account,
        after_book_value=after_value,
        amortization_months=payload.amortization_months,
        sales_revenue=sales_revenue,
        cogs_amount=cogs,
        pending_asset_category=payload.asset_category,
        pending_acceptance_attachment_url=payload.acceptance_attachment_url,
        pending_custodian=payload.custodian,
        pending_location=payload.location,
        status="PENDING",
        journal_draft=conversion_journal(
            payload.conversion_path,
            before_cost,
            before_accum,
            before_nbv,
            after_account,
            after_value,
            sales_revenue,
            cogs,
        ),
        notes=payload.notes,
        created_by=user_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_conversion(
    db: Session, tenant_id: int | None, conversion_id: int
) -> PrototypeAssetConversion:
    query = db.query(PrototypeAssetConversion).filter(
        PrototypeAssetConversion.id == conversion_id
    )
    if tenant_id is not None:
        query = query.filter(PrototypeAssetConversion.tenant_id == tenant_id)
    row = query.first()
    if not row:
        raise ValueError("转换单不存在或无权访问")
    return row


def decide_conversion(
    db: Session,
    row: PrototypeAssetConversion,
    user_id: int,
    approved: bool,
) -> PrototypeAssetConversion:
    if row.status not in ("DRAFT", "PENDING"):
        raise ValueError("转换单当前状态不可审批")
    row.approved_by = user_id
    row.approved_at = datetime.now(timezone.utc)
    if not approved:
        row.status = "REJECTED"
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    row.status = "APPROVED"
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def post_conversion(
    db: Session, row: PrototypeAssetConversion
) -> PrototypeAssetConversion:
    if row.status != "APPROVED":
        raise ValueError("仅已审批转换单可入账")

    target_asset_id = None
    if row.conversion_path in (
        "PROTOTYPE_TO_FIXED_ASSET",
        "INVENTORY_TO_FIXED_ASSET",
    ):
        category = row.pending_asset_category or "样机转固"
        attach = row.pending_acceptance_attachment_url or "conversion-auto"
        policy = get_policy_by_category(db, row.tenant_id, category)
        useful_life = policy.useful_life_years if policy else 5
        residual = policy.residual_rate if policy else Decimal("0.0500")
        method = policy.depreciation_method if policy else "STRAIGHT_LINE"
        count = (
            db.query(FixedAsset)
            .filter(FixedAsset.tenant_id == row.tenant_id)
            .count()
        )
        asset_code = build_no("FA", count + 1)
        asset = FixedAsset(
            tenant_id=row.tenant_id,
            asset_code=asset_code,
            qr_code=f"QR-{asset_code}",
            asset_name=row.source_name,
            asset_category=category,
            company_entity=row.company_entity,
            policy_id=policy.id if policy else None,
            useful_life_years=useful_life,
            residual_rate=residual,
            depreciation_method=method,
            policy_deviation=False,
            deviation_approved=True,
            acceptance_no=row.conversion_no,
            acceptance_attachment_url=attach,
            custodian=row.pending_custodian,
            location=row.pending_location,
            original_cost=money(row.after_book_value),
            accumulated_depreciation=money(0),
            impairment_provision=money(0),
            net_book_value=money(row.after_book_value),
            status="IN_USE",
            acquire_date=date.today(),
            source_type=(
                "PROTOTYPE"
                if row.conversion_path == "PROTOTYPE_TO_FIXED_ASSET"
                else "INVENTORY"
            ),
            notes=f"由转换单 {row.conversion_no} 入账",
            created_by=row.created_by,
        )
        db.add(asset)
        db.flush()
        target_asset_id = asset.id

    row.target_asset_id = target_asset_id
    row.status = "POSTED"
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_conversions(db: Session, tenant_id: int | None):
    query = db.query(PrototypeAssetConversion)
    if tenant_id is not None:
        query = query.filter(PrototypeAssetConversion.tenant_id == tenant_id)
    return query.order_by(PrototypeAssetConversion.id.desc())
