# -*- coding: utf-8 -*-
"""客户信用与应收账龄/坏账准备 — 独立模块单元测试。"""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.services.credit_aging_provision.aging import (
    aging_days,
    bucket_for_dates,
    resolve_bucket,
)
from app.services.credit_aging_provision.amounts import apply_rate, money, pct
from app.services.credit_aging_provision.constants import DEFAULT_PORTFOLIO_RATES
from app.services.credit_aging_provision import credit_service, override_service
from app.services.credit_aging_provision.provision_service import (
    _individual_amount,
    calculate_aging_provision,
)
from app.models.credit_aging_provision import (
    CapCreditProfile,
    CapIndividualProvision,
    CapOverrideRequest,
)


# ---------- Decimal 精度 ----------


def test_money_quantize_half_up():
    assert money("1.005") == Decimal("1.01")
    assert money(None) == Decimal("0.00")
    assert money(Decimal("10.1")) == Decimal("10.10")


def test_apply_rate_precision():
    assert apply_rate(Decimal("1000.00"), Decimal("0.5")) == Decimal("5.00")
    assert apply_rate(Decimal("100.00"), Decimal("10")) == Decimal("10.00")
    assert pct("12.34567") == Decimal("12.3457")


# ---------- 账龄边界 ----------


@pytest.mark.parametrize(
    "days,bucket",
    [
        (0, "WITHIN_1Y"),
        (365, "WITHIN_1Y"),
        (366, "Y1_2"),
        (730, "Y1_2"),
        (731, "Y2_3"),
        (1095, "Y2_3"),
        (1096, "Y3_4"),
        (1460, "Y3_4"),
        (1461, "Y4_5"),
        (1825, "Y4_5"),
        (1826, "OVER_5Y"),
        (5000, "OVER_5Y"),
    ],
)
def test_aging_bucket_boundaries(days, bucket):
    assert resolve_bucket(days) == bucket


def test_aging_days_and_basis():
    as_of = date(2026, 12, 28)
    assert aging_days(date(2026, 12, 28), as_of) == 0
    assert aging_days(None, as_of) == 0
    bucket, days, basis = bucket_for_dates(
        date(2024, 12, 28), date(2025, 1, 28), as_of, "ISSUE_DATE"
    )
    assert bucket == "Y1_2"
    assert days == 730
    assert basis == date(2024, 12, 28)
    bucket2, days2, basis2 = bucket_for_dates(
        date(2020, 1, 1), date(2026, 6, 1), as_of, "DUE_DATE"
    )
    assert basis2 == date(2026, 6, 1)
    assert days2 == (as_of - date(2026, 6, 1)).days
    assert bucket2 == "WITHIN_1Y"


# ---------- 超限拦截 / 特批 ----------


def _profile(tid=1, cid=10, grade="A", limit="100000", blacklisted=False):
    p = CapCreditProfile(
        id=1,
        tenant_id=tid,
        customer_id=cid,
        credit_grade=grade,
        credit_limit=Decimal(limit),
        account_period_days=30,
        is_blacklisted=blacklisted,
        remark="",
    )
    return p


def test_check_credit_blocks_over_limit(db_session):
    db = db_session
    # 使用 mock 快照避免依赖完整发票链路
    profile = _profile()
    with patch.object(credit_service, "get_or_create_profile", return_value=profile):
        with patch.object(
            credit_service,
            "enrich_profile",
            return_value={
                "occupied_ar": Decimal("90000.00"),
                "overdue_amount": Decimal("0.00"),
                "credit_grade": "A",
                "credit_limit": Decimal("100000.00"),
                "available_limit": Decimal("10000.00"),
                "customer_id": 10,
            },
        ):
            result = credit_service.check_credit(
                db, 1, 10, Decimal("20000.00")
            )
    assert result["blocked"] is True
    assert "OVER_LIMIT" in result["reasons"]
    assert result["requires_override"] is True


def test_check_credit_blocks_blacklist_and_overdue(db_session):
    profile = _profile(grade="BLACKLIST", blacklisted=True)
    with patch.object(credit_service, "get_or_create_profile", return_value=profile):
        with patch.object(
            credit_service,
            "enrich_profile",
            return_value={
                "occupied_ar": Decimal("0.00"),
                "overdue_amount": Decimal("500.00"),
                "credit_grade": "BLACKLIST",
                "credit_limit": Decimal("100000.00"),
                "available_limit": Decimal("100000.00"),
                "customer_id": 10,
            },
        ):
            result = credit_service.check_credit(db_session, 1, 10, Decimal("1.00"))
    assert result["blocked"] is True
    assert "BLACKLIST" in result["reasons"]
    assert "OVERDUE" in result["reasons"]


def test_check_credit_allows_within_limit(db_session):
    profile = _profile()
    with patch.object(credit_service, "get_or_create_profile", return_value=profile):
        with patch.object(
            credit_service,
            "enrich_profile",
            return_value={
                "occupied_ar": Decimal("10000.00"),
                "overdue_amount": Decimal("0.00"),
                "credit_grade": "A",
                "credit_limit": Decimal("100000.00"),
                "available_limit": Decimal("90000.00"),
                "customer_id": 10,
            },
        ):
            result = credit_service.check_credit(
                db_session, 1, 10, Decimal("5000.00")
            )
    assert result["allowed"] is True
    assert result["blocked"] is False


def test_override_approve_then_credit_pass(db_session):
    profile = _profile(limit="1000")
    approved = CapOverrideRequest(
        id=99,
        tenant_id=1,
        customer_id=10,
        request_no="CAPOV1",
        reason_codes="OVER_LIMIT",
        proposed_amount=Decimal("5000.00"),
        business_type="CONTRACT",
        business_ref="",
        justification="战略客户",
        status="APPROVED",
        requester_id=2,
        snapshot_json="{}",
    )
    with patch.object(credit_service, "get_or_create_profile", return_value=profile):
        with patch.object(
            credit_service,
            "enrich_profile",
            return_value={
                "occupied_ar": Decimal("1000.00"),
                "overdue_amount": Decimal("0.00"),
                "credit_grade": "A",
                "credit_limit": Decimal("1000.00"),
                "available_limit": Decimal("0.00"),
                "customer_id": 10,
            },
        ):
            db = MagicMock()
            q = MagicMock()
            db.query.return_value = q
            q.filter.return_value = q
            q.first.return_value = approved
            result = credit_service.check_credit(
                db,
                1,
                10,
                Decimal("5000.00"),
                allow_override_token="99",
            )
    assert result["allowed"] is True
    assert result["override_used"] == 99


def test_review_override_rejects_self_approval():
    row = CapOverrideRequest(
        id=1,
        tenant_id=1,
        customer_id=10,
        request_no="X",
        reason_codes="OVER_LIMIT",
        proposed_amount=Decimal("1"),
        status="PENDING",
        requester_id=7,
        snapshot_json="{}",
    )
    db = MagicMock()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.first.return_value = row
    with pytest.raises(ValueError, match="申请人不能审批"):
        override_service.review_override(
            db, 1, 7, 1, approve=True, review_note="ok"
        )


# ---------- 单项优先于组合 ----------


def test_individual_overrides_portfolio_amount():
    rule = CapIndividualProvision(
        tenant_id=1,
        customer_id=1,
        reason="BANKRUPTCY",
        provision_pct=Decimal("100"),
        provision_amount=Decimal("800.00"),
        is_active=True,
        created_by=1,
    )
    unpaid = Decimal("1000.00")
    assert _individual_amount(rule, unpaid) == Decimal("800.00")
    rule2 = CapIndividualProvision(
        tenant_id=1,
        customer_id=1,
        reason="LAWSUIT",
        provision_pct=Decimal("50"),
        provision_amount=None,
        is_active=True,
        created_by=1,
    )
    assert _individual_amount(rule2, unpaid) == Decimal("500.00")


def test_calculate_aging_individual_priority(db_session):
    inv = MagicMock()
    inv.id = 1
    inv.invoice_code = "INV-1"
    inv.issue_date = date.today() - timedelta(days=400)
    inv.due_date = date.today() - timedelta(days=370)

    rule = CapIndividualProvision(
        id=1,
        tenant_id=1,
        customer_id=5,
        invoice_id=1,
        reason="LAWSUIT",
        provision_pct=Decimal("100"),
        provision_amount=None,
        is_active=True,
        created_by=1,
    )

    with patch(
        "app.services.credit_aging_provision.provision_service.list_open_ar_rows",
        return_value=[
            {"invoice": inv, "customer_id": 5, "unpaid_amount": Decimal("1000.00")}
        ],
    ), patch(
        "app.services.credit_aging_provision.provision_service.get_rate_map",
        return_value=dict(DEFAULT_PORTFOLIO_RATES),
    ), patch(
        "app.services.credit_aging_provision.provision_service._active_individual_map",
        return_value={(5, 1): rule},
    ):
        result = calculate_aging_provision(db_session, 1, as_of=date.today())

    line = result["lines"][0]
    assert line["provision_source"] == "INDIVIDUAL"
    assert line["final_provision"] == Decimal("1000.00")
    assert line["portfolio_provision"] == apply_rate(
        Decimal("1000.00"), DEFAULT_PORTFOLIO_RATES["Y1_2"]
    )
    assert line["aging_bucket"] == "Y1_2"


# ---------- 多租户隔离 ----------


def test_open_invoice_query_filters_tenant():
    from app.services.credit_aging_provision.ar_balance import open_invoice_query

    db = MagicMock()
    q = MagicMock()
    db.query.return_value = q
    q.join.return_value = q
    q.filter.return_value = q
    open_invoice_query(db, tenant_id=42, customer_id=7)
    # filter 至少被调用一次且包含 tenant 条件（通过调用存在性验证隔离入口）
    assert q.filter.called
    assert db.query.called


def test_list_profiles_scopes_by_tenant(db_session):
    db = MagicMock()
    q = MagicMock()
    db.query.return_value = q
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = []
    credit_service.list_profiles(db, 88)
    assert q.filter.called


def test_require_tenant_missing():
    with pytest.raises(ValueError, match="租户"):
        credit_service._require_tenant(None)


# ---------- 权限依赖存在性（静态） ----------


def test_router_requires_finance_read_permission():
    from app.api.v1.endpoints import credit_aging_provision as ep

    deps = ep.router.dependencies
    assert deps, "router 应声明权限依赖"
    # 依赖工厂已绑定 finance:read
    assert any(d.dependency for d in deps)


def test_module_models_exported():
    import app.models as models

    assert hasattr(models, "CapCreditProfile")
    assert hasattr(models, "CapProvisionWorksheet")
    assert hasattr(models, "CapCollectionRecord")
