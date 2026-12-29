# -*- coding: utf-8 -*-
"""关账凭证会计口径：ACTUAL 过滤、终验切分、跨月收入不重复。"""

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.business_support.sales_order import SalesOrder
from app.models.project import Project, ProjectCost
from app.models.project.customer import Customer
from app.models.tenant import Tenant
from app.models.user import User
from app.services.period_closing.closing import PeriodClosingService
from app.services.period_closing.voucher import PeriodClosingVoucherService
from app.services.period_closing.voucher_accounting import VoucherAccountingHelper


@pytest.fixture
def tenant_actor(db_session):
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        tenant_code=f"PCV-{suffix}",
        tenant_name="凭证口径租户",
        status="ACTIVE",
    )
    db_session.add(tenant)
    db_session.flush()
    user = User(
        username=f"pcv_actor_{suffix}",
        password_hash="x",
        is_active=True,
        tenant_id=tenant.id,
        real_name="凭证经办",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _project(db, tenant_id, user_id, **extra):
    p = Project(
        tenant_id=tenant_id,
        project_name="凭证项目",
        project_code=f"PJV{uuid4().hex[:6]}",
        stage="S8",
        actual_cost=0,
        created_by=user_id,
        **extra,
    )
    db.add(p)
    db.flush()
    return p


def _cost(db, project, tenant_id, amount, cost_date, **extra):
    row = ProjectCost(
        project_id=project.id,
        tenant_id=tenant_id,
        amount=Decimal(str(amount)),
        cost_date=cost_date,
        created_by=project.created_by,
        **extra,
    )
    db.add(row)
    db.flush()
    return row


def _account_amounts(data):
    """汇总生成凭证中各科目借方金额。"""
    debits = {}
    for v in data["vouchers"]:
        for ln in v["lines"]:
            code = ln["account_code"]
            debits[code] = debits.get(code, Decimal("0")) + Decimal(str(ln["debit"]))
    return debits


class TestVoucherAccountingCutover:
    def test_non_actual_cost_excluded_from_5401(self, db_session, tenant_actor):
        tid = tenant_actor.tenant_id
        project = _project(db_session, tid, tenant_actor.id)
        _cost(
            db_session,
            project,
            tid,
            "800.00",
            date(2026, 5, 10),
            cost_basis="ACTUAL",
            cost_category="OTHER",
            cost_type="OTHER",
        )
        _cost(
            db_session,
            project,
            tid,
            "500.00",
            date(2026, 5, 11),
            cost_basis="PLAN",
            cost_category="OTHER",
            cost_type="OTHER",
        )
        db_session.commit()

        helper = VoucherAccountingHelper(db_session)
        material, labor, cogs, after_sales = helper.sum_split_costs(
            tid, date(2026, 5, 1), date(2026, 5, 31)
        )
        assert material == 0
        assert labor == 0
        assert cogs == Decimal("800.00")
        assert after_sales == 0

        PeriodClosingService(db_session).get_or_create(
            tid, "2026-05", actor=tenant_actor
        )
        db_session.commit()
        data = PeriodClosingVoucherService(db_session).generate(
            tid, "2026-05", tenant_actor
        )
        debits = _account_amounts(data)
        assert debits.get("5401", 0) == Decimal("800.00")
        # PLAN 500 不得进入任何成本结转
        total_cost_debit = (
            debits.get("5401", 0)
            + debits.get("5001", 0)
            + debits.get("6601", 0)
        )
        assert total_cost_debit == Decimal("800.00")

    def test_post_acceptance_after_sales_goes_to_6601_not_5401(
        self, db_session, tenant_actor
    ):
        tid = tenant_actor.tenant_id
        project = _project(
            db_session,
            tid,
            tenant_actor.id,
            warranty_start_date=date(2026, 4, 15),
        )
        # 终验前 → 5401
        _cost(
            db_session,
            project,
            tid,
            "1000.00",
            date(2026, 4, 10),
            cost_basis="ACTUAL",
            cost_category="OTHER",
        )
        # 终验后 → 6601
        _cost(
            db_session,
            project,
            tid,
            "300.00",
            date(2026, 4, 20),
            cost_basis="ACTUAL",
            cost_category="OTHER",
        )
        # 显式售后标记 → 6601
        _cost(
            db_session,
            project,
            tid,
            "200.00",
            date(2026, 4, 8),
            cost_basis="ACTUAL",
            source_module="after_sales",
            cost_type="WARRANTY",
        )
        db_session.commit()

        helper = VoucherAccountingHelper(db_session)
        _, _, cogs, after_sales = helper.sum_split_costs(
            tid, date(2026, 4, 1), date(2026, 4, 30)
        )
        assert cogs == Decimal("1000.00")
        assert after_sales == Decimal("500.00")

        PeriodClosingService(db_session).get_or_create(
            tid, "2026-04", actor=tenant_actor
        )
        db_session.commit()
        data = PeriodClosingVoucherService(db_session).generate(
            tid, "2026-04", tenant_actor
        )
        debits = _account_amounts(data)
        assert debits.get("5401", 0) == Decimal("1000.00")
        assert debits.get("6601", 0) == Decimal("500.00")
        assert data["balanced"] is True

    def test_cross_month_sales_order_not_double_booked(
        self, db_session, tenant_actor
    ):
        tid = tenant_actor.tenant_id
        suffix = uuid4().hex[:6]
        customer = Customer(
            tenant_id=tid,
            customer_code=f"CV{suffix}",
            customer_name="口径客户",
        )
        db_session.add(customer)
        db_session.flush()

        # 历史订单（上月确认）
        old = SalesOrder(
            tenant_id=tid,
            order_no=f"SO-OLD-{suffix}",
            customer_id=customer.id,
            order_amount=Decimal("113000.00"),
            order_status="confirmed",
            project_no_assigned_date=datetime(2026, 2, 10, 12, 0, 0),
        )
        # 当期订单
        cur = SalesOrder(
            tenant_id=tid,
            order_no=f"SO-CUR-{suffix}",
            customer_id=customer.id,
            order_amount=Decimal("11300.00"),
            order_status="confirmed",
            project_no_assigned_date=datetime(2026, 3, 5, 9, 0, 0),
        )
        db_session.add_all([old, cur])
        db_session.commit()

        helper = VoucherAccountingHelper(db_session)
        net_feb, tax_feb, _ = helper.sum_revenue_receipt(
            tid, date(2026, 2, 1), date(2026, 2, 28)
        )
        net_mar, tax_mar, _ = helper.sum_revenue_receipt(
            tid, date(2026, 3, 1), date(2026, 3, 31)
        )

        # 2 月只含历史单，3 月只含当期单，互不重复
        assert net_feb + tax_feb == Decimal("113000.00")
        assert net_mar + tax_mar == Decimal("11300.00")
        assert net_feb != net_mar

        PeriodClosingService(db_session).get_or_create(
            tid, "2026-03", actor=tenant_actor
        )
        db_session.commit()
        data = PeriodClosingVoucherService(db_session).generate(
            tid, "2026-03", tenant_actor
        )
        debits = _account_amounts(data)
        # 应收账款 = 当期含税，不应吞掉上月 113000
        assert debits.get("1122", 0) == Decimal("11300.00")
        # 6001 为不含税收入
        revenue_credit = Decimal("0")
        tax_credit = Decimal("0")
        for v in data["vouchers"]:
            for ln in v["lines"]:
                if ln["account_code"] == "6001":
                    revenue_credit += Decimal(str(ln["credit"]))
                if ln["account_code"] == "2221":
                    tax_credit += Decimal(str(ln["credit"]))
        assert revenue_credit + tax_credit == Decimal("11300.00")
        assert revenue_credit == net_mar
        assert tax_credit == tax_mar
        assert data["balanced"] is True
