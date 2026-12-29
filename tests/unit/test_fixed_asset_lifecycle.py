# -*- coding: utf-8 -*-
"""固定资产全生命周期单元测试（ZG-019/050/051/081/082/085~087/148）。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.fixed_asset_lifecycle import (
    ConversionCreate,
    DisposalCreate,
    FixedAssetCreate,
    FixedAssetPolicyCreate,
    FixedAssetUpdate,
    InventoryCreate,
    InventoryLineCreate,
)
from app.services.fixed_asset_lifecycle import (
    asset,
    audit,
    conversion,
    depreciation,
    disposal,
    inventory,
    policy,
)
from app.services.fixed_asset_lifecycle.asset import monthly_depreciation


@pytest.fixture
def fal_users(db_session):
    from app.core.security import get_password_hash

    t1 = Tenant(tenant_code="FAL-T1", tenant_name="固定资产租户A", status="ACTIVE")
    t2 = Tenant(tenant_code="FAL-T2", tenant_name="固定资产租户B", status="ACTIVE")
    db_session.add_all([t1, t2])
    db_session.flush()
    u1 = User(
        tenant_id=t1.id,
        username="fal_admin_a",
        password_hash=get_password_hash("pass123"),
        real_name="租户A管理员",
        is_active=True,
        is_superuser=False,
    )
    u2 = User(
        tenant_id=t2.id,
        username="fal_admin_b",
        password_hash=get_password_hash("pass123"),
        real_name="租户B管理员",
        is_active=True,
        is_superuser=False,
    )
    db_session.add_all([u1, u2])
    db_session.commit()
    db_session.refresh(u1)
    db_session.refresh(u2)
    return u1, u2


def _seed_policy(db, user, category="机器设备", years=10, residual="0.0500"):
    return policy.create_policy(
        db,
        user.tenant_id,
        user.id,
        FixedAssetPolicyCreate(
            asset_category=category,
            useful_life_years=years,
            residual_rate=Decimal(residual),
        ),
    )


def _seed_asset(db, user, **overrides):
    payload = dict(
        asset_name="EOL测试机",
        asset_category="机器设备",
        company_entity="新金玖",
        acceptance_attachment_url="/uploads/accept/FA-001.pdf",
        original_cost=Decimal("120000.00"),
        acquire_date=date(2026, 1, 15),
        custodian="张三",
        location="一号车间",
    )
    payload.update(overrides)
    return asset.create_asset(
        db, user.tenant_id, user.id, FixedAssetCreate(**payload)
    )


@pytest.mark.unit
def test_monthly_depreciation_formula():
    amount = monthly_depreciation(
        Decimal("120000.00"), Decimal("0.0500"), 10
    )
    # 120000 * 0.95 / 120 = 950
    assert amount == Decimal("950.00")


@pytest.mark.unit
def test_acceptance_attachment_gate(db_session, fal_users):
    user, _ = fal_users
    _seed_policy(db_session, user)
    with pytest.raises(ValueError, match="验收附件必传"):
        asset.create_asset(
            db_session,
            user.tenant_id,
            user.id,
            FixedAssetCreate(
                asset_name="无附件资产",
                asset_category="机器设备",
                company_entity="新金玖",
                acceptance_attachment_url="   ",
                original_cost=Decimal("10000.00"),
                acquire_date=date(2026, 1, 1),
            ),
        )


@pytest.mark.unit
def test_policy_deviation_requires_force_and_approval(db_session, fal_users):
    user, _ = fal_users
    _seed_policy(db_session, user, years=10, residual="0.0500")
    with pytest.raises(ValueError, match="偏离集团统一政策"):
        _seed_asset(
            db_session,
            user,
            useful_life_years=5,
            residual_rate=Decimal("0.1000"),
        )

    row = _seed_asset(
        db_session,
        user,
        useful_life_years=5,
        residual_rate=Decimal("0.1000"),
        force_deviation=True,
    )
    assert row.policy_deviation is True
    assert row.deviation_approved is False
    approved = asset.approve_deviation(db_session, row, True)
    assert approved.deviation_approved is True


@pytest.mark.unit
def test_depreciation_inventory_disposal_flow(db_session, fal_users):
    user, _ = fal_users
    _seed_policy(db_session, user)
    fa = _seed_asset(db_session, user)
    assert fa.net_book_value == Decimal("120000.00")

    run = depreciation.run_monthly_depreciation(
        db_session, user.tenant_id, user.id, "2026-02"
    )
    assert run.asset_count == 1
    assert run.total_amount == Decimal("950.00")
    assert run.journal_draft and "累计折旧" in run.journal_draft

    posted = depreciation.post_depreciation_run(db_session, user.tenant_id, run.id)
    assert posted.status == "POSTED"
    refreshed = asset.get_asset(db_session, user.tenant_id, fa.id)
    assert refreshed.accumulated_depreciation == Decimal("950.00")
    assert refreshed.net_book_value == Decimal("119050.00")

    inv = inventory.create_inventory(
        db_session,
        user.tenant_id,
        user.id,
        InventoryCreate(
            title="2026Q1盘点",
            inventory_date=date(2026, 3, 31),
            company_entity="新金玖",
        ),
    )
    inventory.add_lines(
        db_session,
        inv,
        [
            InventoryLineCreate(
                asset_id=fa.id,
                physical_found=False,
                note="现场未找到",
            ),
            InventoryLineCreate(
                asset_code="UNKNOWN-01",
                physical_found=True,
                physical_location="展厅",
                note="账外实物",
            ),
        ],
    )
    inv = inventory.get_inventory(db_session, user.tenant_id, inv.id)
    assert inv.deficit_count == 1
    assert inv.surplus_count == 1
    inventory.submit_inventory(db_session, inv)

    disp = disposal.create_disposal(
        db_session,
        user.tenant_id,
        user.id,
        DisposalCreate(
            asset_id=fa.id,
            disposal_type="SALE",
            disposal_date=date(2026, 4, 1),
            disposal_proceeds=Decimal("100000.00"),
        ),
    )
    assert disp.status == "PENDING"
    assert disp.journal_draft and "固定资产" in disp.journal_draft
    disp = disposal.decide_disposal(db_session, disp, user.id, True)
    assert disp.status == "APPROVED"
    disp = disposal.post_disposal(db_session, disp)
    assert disp.status == "POSTED"
    closed = asset.get_asset(db_session, user.tenant_id, fa.id)
    assert closed.status == "DISPOSED"
    assert closed.net_book_value == Decimal("0.00")


@pytest.mark.unit
def test_four_conversion_paths_and_journals(db_session, fal_users):
    user, _ = fal_users
    _seed_policy(db_session, user, category="样机转固")

    paths = [
        ConversionCreate(
            conversion_path="PROTOTYPE_TO_FIXED_ASSET",
            source_ref="RDP-001",
            source_name="演示样机A",
            company_entity="自动化",
            before_original_cost=Decimal("80000.00"),
            before_accumulated=Decimal("0.00"),
            asset_category="样机转固",
            acceptance_attachment_url="/uploads/proto/A.pdf",
        ),
        ConversionCreate(
            conversion_path="PROTOTYPE_TO_LONG_TERM_PREPAID",
            source_ref="RDP-002",
            source_name="研发样机B",
            company_entity="电子",
            before_original_cost=Decimal("50000.00"),
            before_accumulated=Decimal("10000.00"),
            amortization_months=36,
        ),
        ConversionCreate(
            conversion_path="PROTOTYPE_TO_INVENTORY_SALES",
            source_ref="RDP-003",
            source_name="演示样机C",
            company_entity="新金玖",
            before_original_cost=Decimal("60000.00"),
            sales_revenue=Decimal("90000.00"),
        ),
        ConversionCreate(
            conversion_path="INVENTORY_TO_FIXED_ASSET",
            source_ref="INV-100",
            source_name="库存商品转自用",
            company_entity="自动化",
            before_original_cost=Decimal("30000.00"),
            asset_category="样机转固",
            acceptance_attachment_url="/uploads/inv/100.pdf",
        ),
    ]

    for payload in paths:
        row = conversion.create_conversion(
            db_session, user.tenant_id, user.id, payload
        )
        assert row.status == "PENDING"
        assert row.journal_draft
        assert row.before_net_value == (
            payload.before_original_cost - (payload.before_accumulated or 0)
        )
        decided = conversion.decide_conversion(db_session, row, user.id, True)
        posted = conversion.post_conversion(db_session, decided)
        assert posted.status == "POSTED"
        if payload.conversion_path in (
            "PROTOTYPE_TO_FIXED_ASSET",
            "INVENTORY_TO_FIXED_ASSET",
        ):
            assert posted.target_asset_id is not None
        if payload.conversion_path == "PROTOTYPE_TO_INVENTORY_SALES":
            assert posted.cogs_amount == Decimal("60000.00")
            assert "主营业务收入" in posted.journal_draft
        if payload.conversion_path == "PROTOTYPE_TO_LONG_TERM_PREPAID":
            assert posted.amortization_months == 36
            assert "长期待摊" in posted.after_account


@pytest.mark.unit
def test_conversion_hard_controls(db_session, fal_users):
    user, _ = fal_users
    with pytest.raises(ValueError, match="amortization_months"):
        conversion.create_conversion(
            db_session,
            user.tenant_id,
            user.id,
            ConversionCreate(
                conversion_path="PROTOTYPE_TO_LONG_TERM_PREPAID",
                source_ref="X",
                source_name="Y",
                company_entity="新金玖",
                before_original_cost=Decimal("1.00"),
            ),
        )
    with pytest.raises(ValueError, match="sales_revenue"):
        conversion.create_conversion(
            db_session,
            user.tenant_id,
            user.id,
            ConversionCreate(
                conversion_path="PROTOTYPE_TO_INVENTORY_SALES",
                source_ref="X",
                source_name="Y",
                company_entity="新金玖",
                before_original_cost=Decimal("1.00"),
            ),
        )
    with pytest.raises(ValueError, match="验收附件"):
        conversion.create_conversion(
            db_session,
            user.tenant_id,
            user.id,
            ConversionCreate(
                conversion_path="PROTOTYPE_TO_FIXED_ASSET",
                source_ref="X",
                source_name="Y",
                company_entity="新金玖",
                before_original_cost=Decimal("1.00"),
                asset_category="机器设备",
            ),
        )


@pytest.mark.unit
def test_audit_scan_and_export(db_session, fal_users):
    user, _ = fal_users
    _seed_policy(db_session, user, category="机器设备", years=10, residual="0.0500")
    a1 = _seed_asset(db_session, user, company_entity="新金玖")
    a2 = _seed_asset(
        db_session,
        user,
        asset_name="电子主体同类资产",
        company_entity="电子",
        useful_life_years=5,
        residual_rate=Decimal("0.1000"),
        force_deviation=True,
    )
    idle = asset.update_asset(
        db_session,
        a1,
        FixedAssetUpdate(
            status="IDLE",
            idle_since=date.today() - timedelta(days=200),
        ),
    )
    assert idle.status == "IDLE"

    scan = audit.scan_audit(db_session, user.tenant_id)
    assert scan.total_findings >= 2
    assert any(f.finding_type == "POLICY_INCONSISTENCY" for f in scan.policy_inconsistency)
    assert any(
        f.finding_type == "LONG_IDLE_NO_IMPAIRMENT"
        for f in scan.long_idle_no_impairment
    )

    csv_content, csv_type, csv_name = audit.export_audit(
        db_session, user.tenant_id, fmt="csv"
    )
    assert "text/csv" in csv_type
    assert csv_name.endswith(".csv")
    assert "POLICY_INCONSISTENCY" in csv_content or "LONG_IDLE" in csv_content

    json_content, json_type, json_name = audit.export_audit(
        db_session, user.tenant_id, fmt="json"
    )
    assert "json" in json_type
    assert json_name.endswith(".json")
    assert "total_findings" in json_content
    _ = a2


@pytest.mark.unit
def test_tenant_isolation(db_session, fal_users):
    user_a, user_b = fal_users
    _seed_policy(db_session, user_a)
    _seed_policy(db_session, user_b)
    fa_a = _seed_asset(db_session, user_a)
    fa_b = _seed_asset(db_session, user_b, asset_name="租户B资产")

    with pytest.raises(ValueError, match="无权访问"):
        asset.get_asset(db_session, user_a.tenant_id, fa_b.id)

    rows_a = asset.list_assets(db_session, user_a.tenant_id).all()
    assert all(r.tenant_id == user_a.tenant_id for r in rows_a)
    assert fa_a.id in {r.id for r in rows_a}
    assert fa_b.id not in {r.id for r in rows_a}

    summary_a = audit.get_summary(db_session, user_a.tenant_id)
    summary_b = audit.get_summary(db_session, user_b.tenant_id)
    assert summary_a.asset_total >= 1
    assert summary_b.asset_total >= 1


@pytest.mark.unit
def test_endpoint_permission_codes_present():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    texts = []
    for rel in (
        "app/api/v1/endpoints/fixed_asset_lifecycle/common.py",
        "app/utils/init_permissions_data.py",
    ):
        texts.append((root / rel).read_text(encoding="utf-8"))
    blob = "\n".join(texts)
    for code in (
        "fixed_asset_lifecycle:read",
        "fixed_asset_lifecycle:write",
        "fixed_asset_lifecycle:approve",
        "fixed_asset_lifecycle:export",
    ):
        assert code in blob
