# -*- coding: utf-8 -*-
"""全面预算模块单元测试：编制锁定、占用核销、硬控、调剂原子性、滚动预测、Decimal、多租户。"""

from decimal import Decimal

import pytest

from app.models.enterprise_budget import (
    EnterpriseBudgetAuditLog,
    EnterpriseBudgetLine,
    EnterpriseBudgetPlan,
)
from app.services.enterprise_budget import (
    adjustment,
    availability,
    forecast,
    plan_service,
    reservation,
)
from app.services.enterprise_budget.constants import (
    ADJ_CROSS_ACCOUNT,
    ADJ_SUPPLEMENT,
    PLAN_ACTIVE,
    PLAN_ARCHIVED,
    PLAN_DRAFT,
    SIGNAL_RED,
    SIGNAL_YELLOW,
)
from app.services.enterprise_budget.errors import EnterpriseBudgetError
from app.services.enterprise_budget.money import money


def _lines(year: int = 2026, amount: str = "1000.00"):
    pools = [
        "SALES_EXPENSE",
        "RD_EXPENSE",
        "ADMIN_EXPENSE",
        "MFG_EXPENSE",
        "CAPEX",
    ]
    return [
        {
            "account_pool": p,
            "period_type": "YEAR",
            "period_key": str(year),
            "budget_amount": Decimal(amount),
        }
        for p in pools
    ]


def _make_active_plan(db, tenant_id=1, actor_id=1, amount="1000.00", year=2026):
    plan = plan_service.create_plan(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        fiscal_year=year,
        scope_level="COMPANY",
        title="测试预算",
        lines=_lines(year, amount),
    )
    plan_service.submit_plan(db, tenant_id=tenant_id, actor_id=actor_id, plan_id=plan.id)
    plan = plan_service.approve_plan(
        db, tenant_id=tenant_id, actor_id=actor_id, plan_id=plan.id, note="ok"
    )
    db.flush()
    return plan


@pytest.mark.unit
class TestEnterpriseBudgetPlans:
    def test_draft_lock_and_approve_archives_old(self, db_session):
        plan = plan_service.create_plan(
            db_session,
            tenant_id=1,
            actor_id=10,
            fiscal_year=2026,
            scope_level="COMPANY",
            title="V1",
            lines=_lines(),
        )
        assert plan.status == PLAN_DRAFT
        # 草稿可编辑
        plan_service.update_draft_lines(
            db_session,
            tenant_id=1,
            actor_id=10,
            plan_id=plan.id,
            lines=_lines(amount="2000.00"),
        )
        plan_service.submit_plan(db_session, tenant_id=1, actor_id=10, plan_id=plan.id)
        with pytest.raises(EnterpriseBudgetError) as exc:
            plan_service.update_draft_lines(
                db_session,
                tenant_id=1,
                actor_id=10,
                plan_id=plan.id,
                lines=_lines(amount="3000.00"),
            )
        assert exc.value.code == "EB_PLAN_LOCKED"

        plan = plan_service.approve_plan(
            db_session, tenant_id=1, actor_id=11, plan_id=plan.id
        )
        assert plan.status == PLAN_ACTIVE

        v2 = plan_service.create_adjustment_version(
            db_session, tenant_id=1, actor_id=10, source_plan_id=plan.id
        )
        assert v2.version_label == "V2"
        plan_service.submit_plan(db_session, tenant_id=1, actor_id=10, plan_id=v2.id)
        plan_service.approve_plan(db_session, tenant_id=1, actor_id=11, plan_id=v2.id)
        db_session.refresh(plan)
        assert plan.status == PLAN_ARCHIVED
        assert v2.status == PLAN_ACTIVE


@pytest.mark.unit
class TestEnterpriseBudgetExecution:
    def test_reserve_post_and_hard_block(self, db_session):
        plan = _make_active_plan(db_session, amount="100.00")
        line = plan.lines[0]
        availability.update_threshold(
            db_session, 1, yellow_pct=Decimal("80"), red_pct=Decimal("90"), hard_block=True
        )

        # 80% → yellow allowed
        r1 = reservation.reserve(
            db_session,
            tenant_id=1,
            actor_id=1,
            line_id=line.id,
            amount=Decimal("80.00"),
            ref_type="PO",
            ref_id="PO-1",
        )
        snap = availability.line_snapshot(
            line, availability.get_or_create_threshold(db_session, 1)
        )
        assert snap["signal"] == SIGNAL_YELLOW

        # 可用仍有 20，但 80+15=95% > 红灯 90% → 硬拦截
        with pytest.raises(EnterpriseBudgetError) as exc:
            reservation.reserve(
                db_session,
                tenant_id=1,
                actor_id=1,
                line_id=line.id,
                amount=Decimal("15.00"),
                ref_type="PO",
                ref_id="PO-2",
            )
        assert exc.value.code == "EB_BUDGET_HARD_BLOCK"
        assert exc.value.remaining == money("20.00")

        reservation.post(
            db_session, tenant_id=1, actor_id=1, reservation_id=r1.id
        )
        db_session.refresh(line)
        assert money(line.reserved_amount) == money("0")
        assert money(line.actual_amount) == money("80.00")

    def test_decimal_precision(self, db_session):
        plan = _make_active_plan(db_session, amount="100.10")
        line = plan.lines[0]
        reservation.reserve(
            db_session,
            tenant_id=1,
            actor_id=1,
            line_id=line.id,
            amount=Decimal("33.33"),
            ref_type="EXP",
            ref_id="E1",
        )
        db_session.refresh(line)
        assert money(line.reserved_amount) == Decimal("33.33")
        avail = availability.check_availability(
            db_session, 1, line.id, Decimal("66.77"), enforce_hard_block=False
        )
        assert avail["available_amount"] == Decimal("66.77")


@pytest.mark.unit
class TestEnterpriseBudgetAdjustment:
    def test_cross_account_atomic_and_audit(self, db_session):
        plan = _make_active_plan(db_session, amount="500.00")
        sales = next(ln for ln in plan.lines if ln.account_pool == "SALES_EXPENSE")
        rd = next(ln for ln in plan.lines if ln.account_pool == "RD_EXPENSE")

        adj = adjustment.create_adjustment(
            db_session,
            tenant_id=1,
            actor_id=1,
            adjustment_type=ADJ_CROSS_ACCOUNT,
            fiscal_year=2026,
            from_line_id=sales.id,
            to_line_id=rd.id,
            amount=Decimal("50.00"),
            reason="同部门跨科目调剂",
        )
        adjustment.submit_adjustment(
            db_session, tenant_id=1, actor_id=1, adjustment_id=adj.id
        )
        adjustment.approve_adjustment(
            db_session, tenant_id=1, actor_id=2, adjustment_id=adj.id, note="同意"
        )
        db_session.refresh(sales)
        db_session.refresh(rd)
        assert money(sales.budget_amount) == money("450.00")
        assert money(rd.budget_amount) == money("550.00")

        logs = (
            db_session.query(EnterpriseBudgetAuditLog)
            .filter(
                EnterpriseBudgetAuditLog.tenant_id == 1,
                EnterpriseBudgetAuditLog.entity_type == "ADJUSTMENT",
                EnterpriseBudgetAuditLog.entity_id == adj.id,
            )
            .all()
        )
        actions = {log.action for log in logs}
        assert "ADJ_CREATE" in actions
        assert "ADJ_APPROVE" in actions

    def test_supplement(self, db_session):
        plan = _make_active_plan(db_session, amount="200.00")
        line = plan.lines[0]
        adj = adjustment.create_adjustment(
            db_session,
            tenant_id=1,
            actor_id=1,
            adjustment_type=ADJ_SUPPLEMENT,
            fiscal_year=2026,
            to_line_id=line.id,
            amount=Decimal("30.00"),
            reason="年度追加",
        )
        adjustment.submit_adjustment(
            db_session, tenant_id=1, actor_id=1, adjustment_id=adj.id
        )
        adjustment.approve_adjustment(
            db_session, tenant_id=1, actor_id=2, adjustment_id=adj.id
        )
        db_session.refresh(line)
        assert money(line.budget_amount) == money("230.00")


@pytest.mark.unit
class TestEnterpriseBudgetForecastAndTenant:
    def test_rolling_forecast(self, db_session):
        plan = _make_active_plan(db_session, amount="1200.00")
        line = next(ln for ln in plan.lines if ln.account_pool == "SALES_EXPENSE")
        # simulate YTD actual via post path
        r = reservation.reserve(
            db_session,
            tenant_id=1,
            actor_id=1,
            line_id=line.id,
            amount=Decimal("300.00"),
            ref_type="ACT",
            ref_id="A1",
        )
        reservation.post(db_session, tenant_id=1, actor_id=1, reservation_id=r.id)
        data = forecast.rolling_forecast(
            db_session, 1, fiscal_year=2026, completed_months=3
        )
        assert data["summary"]["budget_total"] > 0
        sales_item = next(
            i for i in data["items"] if i["account_pool"] == "SALES_EXPENSE"
        )
        # 300 in 3 months → avg 100 → forecast 1200
        assert money(sales_item["forecast_annual"]) == money("1200.00")
        assert money(sales_item["variance"]) == money("0.00")

    def test_tenant_isolation(self, db_session):
        plan_a = _make_active_plan(db_session, tenant_id=1, actor_id=1)
        plan_b = _make_active_plan(db_session, tenant_id=2, actor_id=2)
        with pytest.raises(EnterpriseBudgetError) as exc:
            plan_service.get_plan(db_session, tenant_id=2, plan_id=plan_a.id)
        assert exc.value.code == "EB_TENANT_MISMATCH"

        line_a = plan_a.lines[0]
        with pytest.raises(EnterpriseBudgetError) as exc2:
            availability.get_line(db_session, tenant_id=2, line_id=line_a.id)
        assert exc2.value.code == "EB_TENANT_MISMATCH"

        listed = plan_service.list_plans(db_session, tenant_id=1)
        assert all(p.tenant_id == 1 for p in listed)
        assert plan_b.id not in {p.id for p in listed}


@pytest.mark.unit
def test_signal_red_at_threshold(db_session):
    plan = _make_active_plan(db_session, amount="100.00")
    line = plan.lines[0]
    availability.update_threshold(
        db_session, 1, yellow_pct=Decimal("80"), red_pct=Decimal("100"), hard_block=False
    )
    reservation.reserve(
        db_session,
        tenant_id=1,
        actor_id=1,
        line_id=line.id,
        amount=Decimal("100.00"),
        ref_type="PO",
        ref_id="FULL",
    )
    db_session.refresh(line)
    snap = availability.line_snapshot(
        line, availability.get_or_create_threshold(db_session, 1)
    )
    assert snap["signal"] == SIGNAL_RED
    assert isinstance(line, EnterpriseBudgetLine)
    assert isinstance(plan, EnterpriseBudgetPlan)
