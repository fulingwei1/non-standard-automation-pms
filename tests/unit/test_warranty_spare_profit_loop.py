# -*- coding: utf-8 -*-
"""终验后质保边界、有偿备件报价、易损件提醒与财务口径隔离测试。"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.after_sales import AfterSalesCostEntry
from app.models.base import Base
from app.models.project import Customer, Machine, Project
from app.models.project.financial import ProjectCost
from app.models.service import ServiceTicket
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.models.warranty_spare_profit import (
    AfterSalesPaidQuote,
    AfterSalesPaidQuoteLine,
    EquipmentWarrantyLedger,
    MachineWearPart,
    WearPartRepurchaseReminder,
)
from app.services.after_sales.constants import (
    CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE,
    CHARGE_BILLABLE_OUT_OF_WARRANTY,
    CHARGE_WARRANTY_FREE,
    STATUS_EXPIRING_SOON,
    STATUS_IN_WARRANTY,
    STATUS_OUT_OF_WARRANTY,
)
from app.services.after_sales.equipment_warranty_service import (
    EquipmentWarrantyService,
    classify_charge_boundary,
    classify_warranty_status,
)
from app.services.after_sales.paid_quote_service import PaidQuoteService
from app.services.after_sales.profit_dashboard_service import ProfitDashboardService
from app.services.after_sales.warranty_cost_service import (
    ENTRY_TYPE_EXPENSE,
    EXPENSE_CATEGORY_WARRANTY,
    post_after_sales_cost,
)
from app.services.after_sales.wear_part_service import WearPartService


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    tables = [
        Tenant.__table__,
        User.__table__,
        Customer.__table__,
        Project.__table__,
        Machine.__table__,
        ProjectCost.__table__,
        ServiceTicket.__table__,
        AfterSalesCostEntry.__table__,
        EquipmentWarrantyLedger.__table__,
        AfterSalesPaidQuote.__table__,
        AfterSalesPaidQuoteLine.__table__,
        MachineWearPart.__table__,
        WearPartRepurchaseReminder.__table__,
    ]
    Base.metadata.create_all(bind=engine, tables=tables)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def seeded(session):
    tenant = Tenant(
        tenant_code="t1",
        tenant_name="T1",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.STANDARD.value,
    )
    session.add(tenant)
    session.flush()

    user = User(
        username="ws-admin",
        password_hash="x",
        real_name="WS Admin",
        is_active=True,
        is_superuser=True,
        tenant_id=tenant.id,
    )
    customer = Customer(
        customer_code="WS-CUST",
        customer_name="质保客户",
        tenant_id=tenant.id,
    )
    session.add_all([user, customer])
    session.flush()
    project = Project(
        project_code="WS-PROJ-001",
        project_name="质保测试项目",
        customer_id=customer.id,
        pm_id=user.id,
        tenant_id=tenant.id,
        warranty_period_months=12,
        warranty_start_date=date(2026, 1, 1),
        warranty_end_date=date(2026, 12, 31),
    )
    session.add(project)
    session.flush()
    machine = Machine(
        project_id=project.id,
        customer_id=customer.id,
        tenant_id=tenant.id,
        machine_code="PN001",
        machine_name="EOL Tester",
        actual_end_date=date(2026, 1, 1),
        sat_date=date(2026, 1, 1),
    )
    session.add(machine)
    session.commit()
    return {
        "tenant": tenant,
        "user": user,
        "customer": customer,
        "project": project,
        "machine": machine,
    }


def test_classify_warranty_status_windows():
    today = date(2026, 6, 1)
    assert classify_warranty_status(date(2026, 12, 1), as_of=today)[0] == STATUS_IN_WARRANTY
    assert classify_warranty_status(date(2026, 6, 20), as_of=today)[0] == STATUS_EXPIRING_SOON
    assert classify_warranty_status(date(2026, 5, 1), as_of=today)[0] == STATUS_OUT_OF_WARRANTY


def test_charge_boundary_split():
    free = classify_charge_boundary(
        warranty_status=STATUS_IN_WARRANTY, problem_type="MECHANICAL"
    )
    assert free["charge_boundary"] == CHARGE_WARRANTY_FREE
    assert free["charge_required"] is False

    oow = classify_charge_boundary(
        warranty_status=STATUS_OUT_OF_WARRANTY, problem_type="MECHANICAL"
    )
    assert oow["charge_boundary"] == CHARGE_BILLABLE_OUT_OF_WARRANTY

    misuse = classify_charge_boundary(
        warranty_status=STATUS_IN_WARRANTY, problem_type="CUSTOMER_MISUSE"
    )
    assert misuse["charge_boundary"] == CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE

    consumable = classify_charge_boundary(
        warranty_status=STATUS_EXPIRING_SOON,
        problem_type="MECHANICAL",
        is_consumable=True,
    )
    assert consumable["charge_boundary"] == CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE


def test_sync_equipment_warranty_from_final_acceptance(session, seeded):
    svc = EquipmentWarrantyService(session, seeded["tenant"].id)
    ledgers = svc.sync_project_machines(
        seeded["project"].id, as_of=date(2026, 6, 1)
    )
    session.commit()
    assert len(ledgers) == 1
    ledger = ledgers[0]
    assert ledger.warranty_start == date(2026, 1, 1)
    assert ledger.warranty_end == date(2027, 1, 1)
    assert ledger.status == STATUS_IN_WARRANTY

    # 临期
    svc.refresh_status(ledger, as_of=date(2026, 12, 15))
    assert ledger.status == STATUS_EXPIRING_SOON

    # 过保
    svc.refresh_status(ledger, as_of=date(2027, 2, 1))
    assert ledger.status == STATUS_OUT_OF_WARRANTY


def test_ticket_boundary_evaluation(session, seeded):
    svc = EquipmentWarrantyService(session, seeded["tenant"].id)
    svc.sync_project_machines(seeded["project"].id, as_of=date(2026, 6, 1))
    session.commit()

    free = svc.evaluate_ticket_boundary(
        machine_id=seeded["machine"].id,
        project_id=seeded["project"].id,
        problem_type="ELECTRICAL",
        as_of=date(2026, 6, 1),
    )
    assert free["charge_boundary"] == CHARGE_WARRANTY_FREE

    billable = svc.evaluate_ticket_boundary(
        machine_id=seeded["machine"].id,
        project_id=seeded["project"].id,
        problem_type="MECHANICAL",
        as_of=date(2027, 2, 1),
    )
    assert billable["charge_boundary"] == CHARGE_BILLABLE_OUT_OF_WARRANTY


def test_free_warranty_cost_not_written_to_project_cost(session, seeded):
    """终验后免费质保成本进期间费用台账，绝不写入 ProjectCost / COGS。"""
    entry = post_after_sales_cost(
        session,
        project_id=seeded["project"].id,
        amount=Decimal("1200.00"),
        cost_category="WARRANTY_TRAVEL",
        is_warranty=True,
        source_type="field_service_travel",
        source_id=99,
        source_no="FS-99",
        description="质保差旅",
        cost_date=date(2026, 3, 1),
        tenant_id=seeded["tenant"].id,
        entry_type=ENTRY_TYPE_EXPENSE,
        expense_category=EXPENSE_CATEGORY_WARRANTY,
    )
    session.commit()
    assert entry.expense_category == EXPENSE_CATEGORY_WARRANTY
    project_costs = (
        session.query(ProjectCost)
        .filter(ProjectCost.project_id == seeded["project"].id)
        .count()
    )
    assert project_costs == 0


def test_paid_quote_margin_and_fulfillment_ledger(session, seeded):
    svc = PaidQuoteService(session, seeded["tenant"].id)
    quote = svc.create_quote(
        {
            "project_id": seeded["project"].id,
            "machine_id": seeded["machine"].id,
            "customer_id": seeded["customer"].id,
            "charge_boundary": CHARGE_BILLABLE_OUT_OF_WARRANTY,
            "title": "OOW repair",
        },
        [
            {
                "line_type": "SERVICE_DAY",
                "item_name": "Service",
                "quantity": 2,
                "unit_sale_price": 1500,
                "unit_cost": 800,
            },
            {
                "line_type": "TRAVEL",
                "item_name": "Travel",
                "quantity": 1,
                "unit_sale_price": 500,
                "unit_cost": 500,
            },
            {
                "line_type": "SPARE_PART",
                "item_name": "Belt",
                "quantity": 3,
                "unit_sale_price": 200,
                "unit_cost": 80,
            },
        ],
        created_by=seeded["user"].id,
    )
    session.commit()
    # sale = 3000 + 500 + 600 = 4100; cost = 1600 + 500 + 240 = 2340; gp = 1760
    assert quote.total_sale_amount == Decimal("4100.00")
    assert quote.total_cost_amount == Decimal("2340.00")
    assert quote.gross_profit == Decimal("1760.00")
    assert float(quote.gross_margin_pct) == pytest.approx(42.9268, rel=1e-3)

    svc.send(quote.id)
    svc.confirm(quote.id)
    svc.fulfill(quote.id, actor_id=seeded["user"].id)
    session.commit()

    revenue = (
        session.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.source_type == "after_sales_paid_quote",
            AfterSalesCostEntry.source_id == quote.id,
        )
        .one()
    )
    cost = (
        session.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.source_type == "after_sales_paid_quote_cost",
            AfterSalesCostEntry.source_id == quote.id,
        )
        .one()
    )
    assert revenue.entry_type == "REVENUE"
    assert Decimal(str(revenue.amount)) == Decimal("4100.00")
    assert cost.expense_category == "AFTER_SALES_EXPENSE"
    assert (
        session.query(ProjectCost)
        .filter(ProjectCost.project_id == seeded["project"].id)
        .count()
        == 0
    )

    svc.record_payment(quote.id, Decimal("4100.00"))
    session.commit()
    refreshed = svc.get(quote.id)
    assert refreshed.payment_status == "PAID"


def test_wear_part_30day_reminder(session, seeded):
    svc = WearPartService(session, seeded["tenant"].id)
    today = date(2026, 6, 1)
    part = svc.create_part(
        {
            "project_id": seeded["project"].id,
            "machine_id": seeded["machine"].id,
            "customer_id": seeded["customer"].id,
            "part_code": "NOZZLE-01",
            "part_name": "吸嘴",
            "part_category": "NOZZLE",
            "replace_cycle_days": 90,
            "last_replaced_at": today - timedelta(days=70),
            "unit_sale_price": 200,
            "unit_cost": 80,
        }
    )
    session.commit()
    assert part.next_due_date == today + timedelta(days=20)

    created = svc.generate_reminders(as_of=today, lead_days=30)
    session.commit()
    assert len(created) == 1
    assert created[0].status == "OPEN"
    assert created[0].due_date == part.next_due_date

    # 幂等
    again = svc.generate_reminders(as_of=today, lead_days=30)
    assert again == []


def test_dashboard_and_tenant_isolation(session, seeded):
    # tenant A data
    eq = EquipmentWarrantyService(session, seeded["tenant"].id)
    eq.sync_project_machines(seeded["project"].id, as_of=date(2026, 6, 1))
    post_after_sales_cost(
        session,
        project_id=seeded["project"].id,
        amount=Decimal("800"),
        cost_category="WARRANTY_PARTS",
        is_warranty=True,
        source_type="test_warranty",
        source_id=1,
        tenant_id=seeded["tenant"].id,
        entry_type=ENTRY_TYPE_EXPENSE,
        expense_category=EXPENSE_CATEGORY_WARRANTY,
    )
    session.commit()

    dash = ProfitDashboardService(session, seeded["tenant"].id).summary(
        project_id=seeded["project"].id
    )
    assert dash["warranty"]["in_warranty"] == 1
    assert dash["finance"]["free_warranty_expense"] == 800.0

    # 其他租户看不到
    other = ProfitDashboardService(session, tenant_id=999).summary()
    assert other["warranty"]["in_warranty"] == 0
    assert other["finance"]["free_warranty_expense"] == 0.0


def test_cannot_create_warranty_free_paid_quote(session, seeded):
    svc = PaidQuoteService(session, seeded["tenant"].id)
    with pytest.raises(ValueError):
        svc.create_quote(
            {
                "project_id": seeded["project"].id,
                "charge_boundary": CHARGE_WARRANTY_FREE,
                "title": "bad",
            },
            [{"line_type": "SERVICE_DAY", "item_name": "x", "quantity": 1}],
        )
