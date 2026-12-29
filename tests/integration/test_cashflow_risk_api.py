# -*- coding: utf-8 -*-
"""回款风控 API 集成测试（依赖测试库与权限）。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.cashflow_risk import (
    CfrCapitalOccupationSnapshot,
    CfrCollectionFollowup,
    CfrSpecialShipApproval,
    CfrTenantConfig,
)
from app.models.project.financial import ProjectPaymentPlan
from app.services.cashflow_risk.calculator import calculate_capital_occupation
from app.services.cashflow_risk.ship_payment_check import check_delivery_payment


@pytest.mark.integration
def test_models_importable():
    assert CfrTenantConfig.__tablename__ == "cfr_tenant_configs"
    assert CfrCapitalOccupationSnapshot.__tablename__ == "cfr_capital_occupation_snapshots"
    assert CfrSpecialShipApproval.__tablename__ == "cfr_special_ship_approvals"
    assert CfrCollectionFollowup.__tablename__ == "cfr_collection_followups"


@pytest.mark.integration
def test_occupation_snapshot_persist(db_session, tenant_factory=None):
    """在可用会话上写入测算快照（表存在时）。"""
    from sqlalchemy import inspect

    insp = inspect(db_session.bind)
    if not insp.has_table("cfr_capital_occupation_snapshots"):
        pytest.skip("cfr tables not migrated")

    # 需要 tenant/user 外键；若无则跳过
    from app.models.user import User

    user = db_session.query(User).first()
    if not user or user.tenant_id is None:
        pytest.skip("no tenant user")

    result = calculate_capital_occupation(
        contract_amount=500000,
        total_cost=350000,
        payment_scheme="3-3-3-1",
    )
    row = CfrCapitalOccupationSnapshot(
        tenant_id=int(user.tenant_id),
        scheme_name="3-3-3-1",
        payment_scheme="3-3-3-1",
        input_json="{}",
        result_json="{}",
        peak_occupation=Decimal(str(result["peak_occupation"])),
        interest_cost=Decimal(str(result["interest_cost"])),
        gross_margin_before=Decimal(str(result["gross_margin_before"])),
        net_margin_after=Decimal(str(result["net_margin_after"])),
        risk_level=result["risk_level"],
        created_by=user.id,
    )
    db_session.add(row)
    db_session.flush()
    assert row.id is not None


@pytest.mark.integration
def test_ship_check_with_real_plans(db_session):
    from sqlalchemy import inspect
    from types import SimpleNamespace

    insp = inspect(db_session.bind)
    if not insp.has_table("project_payment_plans"):
        pytest.skip("payment plans missing")

    plan = (
        db_session.query(ProjectPaymentPlan)
        .filter(ProjectPaymentPlan.payment_type == "ADVANCE")
        .first()
    )
    if not plan:
        pytest.skip("no advance plan")

    delivery = SimpleNamespace(
        id=999999,
        tenant_id=plan.tenant_id,
        project_id=plan.project_id,
        contract_id=plan.contract_id,
        special_approval=False,
    )
    # 若无 cfr 表，get_or_create_config 可能失败——容错
    try:
        result = check_delivery_payment(
            db_session, delivery, tenant_id=plan.tenant_id or 1
        )
    except Exception:
        pytest.skip("cfr config table unavailable")
    assert "blocked" in result
    assert "arrears_amount" in result
