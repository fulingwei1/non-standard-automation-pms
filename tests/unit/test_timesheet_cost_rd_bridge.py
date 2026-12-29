# -*- coding: utf-8 -*-
"""工时成本与研发归集联动：幂等入账、分流、红字冲销、超限、精度、租户隔离。"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.project import Project, ProjectCost
from app.models.rd_project import RdCost, RdProject
from app.models.tenant import Tenant
from app.models.timesheet import Timesheet
from app.models.timesheet_cost_rd_bridge import LaborBurdenRate, TimesheetCostLedger
from app.models.user import User
from app.services.timesheet_cost_rd_bridge import (
    check_daily_hours,
    export_ipo_csv,
    monthly_allocation,
    post_on_approval,
    reverse_on_void,
)
from app.services.timesheet_cost_rd_bridge.money import labor_amount, money


def _tid():
    return uuid4().hex[:8]


@pytest.fixture
def bridge_case(db_session, monkeypatch):
    """独立租户场景，不依赖全局 fixture 业务数据。"""
    monkeypatch.setattr(
        "app.services.timesheet_cost_rd_bridge.posting.sync_project_actual_cost",
        lambda db, pid: None,
    )
    monkeypatch.setattr(
        "app.services.timesheet_cost_rd_bridge.posting.rd_total",
        lambda db, pid: None,
    )
    monkeypatch.setattr(
        "app.services.timesheet_cost_rd_bridge.posting.rd_labor_type",
        lambda db, tid: type("T", (), {"id": 1})(),
    )

    k = _tid()
    t1 = Tenant(tenant_name=f"租户A-{k}", tenant_code=f"TA{k}", status="active")
    t2 = Tenant(tenant_name=f"租户B-{k}", tenant_code=f"TB{k}", status="active")
    db_session.add_all([t1, t2])
    db_session.flush()

    def user(tenant, name):
        u = User(
            tenant_id=tenant.id,
            username=f"{name}-{k}",
            password_hash="x",
            real_name=name,
            is_active=True,
        )
        db_session.add(u)
        db_session.flush()
        return u

    u1 = user(t1, "工程师甲")
    u2 = user(t2, "工程师乙")

    p1 = Project(
        tenant_id=t1.id,
        project_code=f"PJ{k}A",
        project_name="客户项目A",
        stage="S3",
        created_by=u1.id,
    )
    p_other = Project(
        tenant_id=t2.id,
        project_code=f"PJ{k}B",
        project_name="客户项目B",
        stage="S3",
        created_by=u2.id,
    )
    db_session.add_all([p1, p_other])
    db_session.flush()

    rd = RdProject(
        tenant_id=t1.id,
        project_no=f"RD{k}",
        project_name="算法课题",
        category_type="SELF",
        initiation_date=date(2026, 1, 1),
        status="IN_PROGRESS",
        approval_status="APPROVED",
    )
    db_session.add(rd)
    db_session.flush()

    # 确保 RdCost.cost_type_id 可写：插入一条 LABOR 类型
    from app.models.rd_project import RdCostType

    ctype = RdCostType(
        tenant_id=t1.id,
        type_code=f"LABOR-{k}",
        type_name="研发人工",
        category="LABOR",
        is_active=True,
        is_deductible=False,
        deduction_rate=0,
    )
    db_session.add(ctype)
    db_session.flush()
    monkeypatch.setattr(
        "app.services.timesheet_cost_rd_bridge.posting.rd_labor_type",
        lambda db, tid: ctype,
    )

    rate = LaborBurdenRate(
        tenant_id=t1.id,
        scope_type="DEFAULT",
        base_hourly_rate=Decimal("100.00"),
        burden_factor=Decimal("1.4000"),
        effective_from=date(2026, 1, 1),
        is_active=True,
        created_by=u1.id,
    )
    db_session.add(rate)
    db_session.flush()

    def make_ts(**kw):
        defaults = dict(
            tenant_id=t1.id,
            timesheet_no=f"TS-{uuid4().hex[:10]}",
            user_id=u1.id,
            user_name=u1.real_name,
            work_date=date(2026, 12, 10),
            hours=Decimal("8.00"),
            overtime_type="NORMAL",
            status="APPROVED",
            project_id=p1.id,
            rd_project_id=None,
        )
        defaults.update(kw)
        ts = Timesheet(**defaults)
        db_session.add(ts)
        db_session.flush()
        return ts

    db_session.commit()
    return dict(
        db=db_session,
        t1=t1,
        t2=t2,
        u1=u1,
        u2=u2,
        p1=p1,
        p_other=p_other,
        rd=rd,
        rate=rate,
        make_ts=make_ts,
    )


class TestMoneyPrecision:
    def test_labor_amount_decimal(self):
        amt = labor_amount(Decimal("8"), Decimal("100"), Decimal("1.4"), "NORMAL")
        assert amt == Decimal("1120.00")
        assert money("1120.005") == Decimal("1120.01")


class TestDailyHoursGuard:
    def test_hard_limit_blocks(self, bridge_case):
        c = bridge_case
        c["make_ts"](hours=Decimal("20.00"), status="APPROVED")
        with pytest.raises(HTTPException) as ei:
            check_daily_hours(
                c["db"],
                c["t1"].id,
                c["u1"].id,
                date(2026, 12, 10),
                extra_hours=Decimal("5"),
                hard_block=True,
            )
        assert ei.value.status_code == 422

    def test_warn_not_block_under_24(self, bridge_case):
        c = bridge_case
        result = check_daily_hours(
            c["db"],
            c["t1"].id,
            c["u1"].id,
            date(2026, 12, 10),
            extra_hours=Decimal("13"),
            hard_block=False,
        )
        assert result["warning"] is True
        assert result["blocked"] is False


class TestPostingIdempotentAndSplit:
    def test_project_post_idempotent(self, bridge_case):
        c = bridge_case
        ts = c["make_ts"](project_id=c["p1"].id, rd_project_id=None)
        first = post_on_approval(c["db"], ts.id, tenant_id=c["t1"].id, actor_id=c["u1"].id)
        second = post_on_approval(c["db"], ts.id, tenant_id=c["t1"].id, actor_id=c["u1"].id)
        c["db"].commit()
        assert first["success"] and not first["idempotent"]
        assert second["idempotent"] is True
        assert first["amount"] == Decimal("1120.00")
        costs = (
            c["db"]
            .query(ProjectCost)
            .filter(
                ProjectCost.tenant_id == c["t1"].id,
                ProjectCost.source_type == "TCRB_LABOR",
                ProjectCost.source_id == ts.id,
            )
            .all()
        )
        assert len(costs) == 1
        ledgers = (
            c["db"]
            .query(TimesheetCostLedger)
            .filter(
                TimesheetCostLedger.timesheet_id == ts.id,
                TimesheetCostLedger.entry_kind == "POST",
                TimesheetCostLedger.status == "ACTIVE",
            )
            .all()
        )
        assert len(ledgers) == 1
        assert ledgers[0].destination == "PROJECT"

    def test_rd_split_precise(self, bridge_case):
        c = bridge_case
        ts = c["make_ts"](project_id=None, rd_project_id=c["rd"].id, hours=Decimal("4.00"))
        result = post_on_approval(c["db"], ts.id, tenant_id=c["t1"].id)
        c["db"].commit()
        assert result["destination"] == "RD"
        assert result["amount"] == Decimal("560.00")
        rows = (
            c["db"]
            .query(RdCost)
            .filter(RdCost.tenant_id == c["t1"].id, RdCost.source_id == ts.id)
            .all()
        )
        assert len(rows) == 1
        assert rows[0].source_type == "TIMESHEET"
        assert rows[0].cost_amount == Decimal("560.00")
        assert (
            c["db"]
            .query(ProjectCost)
            .filter(ProjectCost.source_id == ts.id, ProjectCost.source_type == "TCRB_LABOR")
            .count()
            == 0
        )


class TestRedInkReversal:
    def test_reverse_creates_negative_entry(self, bridge_case):
        c = bridge_case
        ts = c["make_ts"]()
        post_on_approval(c["db"], ts.id, tenant_id=c["t1"].id)
        rev = reverse_on_void(c["db"], ts.id, tenant_id=c["t1"].id, remark="反审冲销")
        c["db"].commit()
        assert rev["reversed"] is True
        assert rev["amount"] == Decimal("-1120.00")
        posts = (
            c["db"]
            .query(TimesheetCostLedger)
            .filter(
                TimesheetCostLedger.timesheet_id == ts.id,
                TimesheetCostLedger.entry_kind == "POST",
            )
            .all()
        )
        assert posts[0].status == "REVERSED"
        reds = (
            c["db"]
            .query(ProjectCost)
            .filter(
                ProjectCost.tenant_id == c["t1"].id,
                ProjectCost.source_type == "TCRB_LABOR_REV",
                ProjectCost.source_id == ts.id,
            )
            .all()
        )
        assert len(reds) == 1
        assert reds[0].amount == Decimal("-1120.00")
        # 物理行保留：原入账 + 红字
        assert (
            c["db"]
            .query(ProjectCost)
            .filter(ProjectCost.tenant_id == c["t1"].id, ProjectCost.source_id == ts.id)
            .count()
            == 2
        )


class TestTenantIsolation:
    def test_cross_tenant_forbidden(self, bridge_case):
        c = bridge_case
        ts = c["make_ts"]()
        with pytest.raises(HTTPException) as ei:
            post_on_approval(c["db"], ts.id, tenant_id=c["t2"].id)
        assert ei.value.status_code == 403

    def test_other_tenant_rate_not_used(self, bridge_case):
        c = bridge_case
        # 租户2无费率
        ts = c["make_ts"](
            tenant_id=c["t2"].id,
            user_id=c["u2"].id,
            project_id=c["p_other"].id,
            user_name=c["u2"].real_name,
        )
        with pytest.raises(HTTPException) as ei:
            post_on_approval(c["db"], ts.id, tenant_id=c["t2"].id)
        assert ei.value.status_code == 422


class TestMonthlyExport:
    def test_allocation_and_csv(self, bridge_case):
        c = bridge_case
        ts_p = c["make_ts"](hours=Decimal("8.00"))
        ts_r = c["make_ts"](
            hours=Decimal("8.00"),
            project_id=None,
            rd_project_id=c["rd"].id,
            work_date=date(2026, 12, 11),
        )
        post_on_approval(c["db"], ts_p.id, tenant_id=c["t1"].id)
        post_on_approval(c["db"], ts_r.id, tenant_id=c["t1"].id)
        c["db"].commit()
        data = monthly_allocation(c["db"], c["t1"].id, "2026-12")
        assert data["people_count"] == 1
        assert data["rd_amount"] == Decimal("1120.00")
        assert data["project_amount"] == Decimal("1120.00")
        csv_text = export_ipo_csv(c["db"], c["t1"].id, "2026-12")
        assert "研发课题" in csv_text
        assert "客户项目" in csv_text
        assert "1120.00" in csv_text
