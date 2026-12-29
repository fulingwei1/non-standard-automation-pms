# -*- coding: utf-8 -*-
"""外协闭环单元测试：CRUD、发料核销、不良扣款与 Decimal 精度。"""

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.common.pagination import get_pagination_params
from app.models.outsourcing import OutsourcingOrder, OutsourcingOrderItem
from app.models.outsourcing_closed_loop import OutsourcingMaterialIssueItem
from app.models.project.core import Project
from app.models.vendor import Vendor
from app.schemas.outsourcing_closed_loop import (
    IssueCreate,
    IssueItemCreate,
    QcInboundCreate,
    QcItemCreate,
    ReconciliationCreate,
    ReconciliationGenerate,
)
from app.services.outsourcing_closed_loop.decimal_utils import calc_tax, calc_total, money
from app.services.outsourcing_closed_loop.issue_service import IssueService
from app.services.outsourcing_closed_loop.qc_service import QcInboundService
from app.services.outsourcing_closed_loop.reconciliation_service import ReconciliationService

pytestmark = pytest.mark.unit


def _user(user_id=1, tenant_id=None):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=True)


def _pagination():
    return get_pagination_params(page=1, page_size=20)


def _uid(prefix):
    return f"{prefix}{uuid.uuid4().hex[:8].upper()}"


def _seed_order(
    db_session,
    *,
    tenant_id=None,
    order_date=None,
    total_amount=Decimal("1000.00"),
    tax_amount=Decimal("130.00"),
):
    vendor = Vendor(
        tenant_id=tenant_id,
        supplier_code=_uid("OSV"),
        supplier_name="闭环外协商",
        vendor_type="OUTSOURCING",
        status="ACTIVE",
    )
    project = Project(
        tenant_id=tenant_id,
        project_code=_uid("PJ"),
        project_name="闭环测试项目",
        actual_cost=Decimal("0"),
    )
    db_session.add_all([vendor, project])
    db_session.flush()

    order = OutsourcingOrder(
        tenant_id=tenant_id,
        order_no=_uid("OS"),
        vendor_id=vendor.id,
        project_id=project.id,
        order_type="MACHINING",
        order_title="闭环外协加工",
        order_date=order_date or date.today(),
        total_amount=total_amount,
        tax_amount=tax_amount,
        status="APPROVED",
    )
    db_session.add(order)
    db_session.flush()
    item = OutsourcingOrderItem(
        tenant_id=tenant_id,
        order_id=order.id,
        item_no=1,
        material_code="MAT-CL-001",
        material_name="闭环加工件",
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        amount=total_amount,
    )
    db_session.add(item)
    db_session.commit()
    return vendor, project, order


def _issue_payload(order, quantity=Decimal("10.0000")):
    return IssueCreate(
        order_id=order.id,
        project_id=order.project_id,
        vendor_id=order.vendor_id,
        process_type="MACHINING",
        issue_date=date.today(),
        items=[
            IssueItemCreate(
                material_code="MAT-CL-001",
                material_name="闭环加工件",
                quantity=quantity,
            )
        ],
    )


def _create_issued(db_session, user, order, quantity=Decimal("10.0000")):
    issue = IssueService(db_session).create_issue(_issue_payload(order, quantity), user)
    return IssueService(db_session).confirm_issue(issue.id, user)


def _qc_payload(order, issue, *, writeoff_qty, scrap_deduction=Decimal("0"), received_qty=None):
    issue_item = issue.items[0]
    received = received_qty if received_qty is not None else writeoff_qty
    return QcInboundCreate(
        order_id=order.id,
        project_id=order.project_id,
        vendor_id=order.vendor_id,
        issue_id=issue.id,
        actual_return_date=date.today(),
        inspect_result="PARTIAL",
        items=[
            QcItemCreate(
                issue_item_id=issue_item.id,
                material_code=issue_item.material_code,
                material_name=issue_item.material_name,
                received_qty=received,
                qualified_qty=received,
                scrap_deduction=scrap_deduction,
                writeoff_qty=writeoff_qty,
            )
        ],
    )


def test_create_and_get_material_issue(db_session):
    user = _user()
    _vendor, _project, order = _seed_order(db_session)
    service = IssueService(db_session)

    created = service.create_issue(_issue_payload(order), user)
    fetched = service.get_issue(created.id, user)
    listed = service.list_issues(user, _pagination(), order_id=order.id)

    assert created.status == "DRAFT"
    assert created.issue_no.startswith("OI-")
    assert fetched.id == created.id
    assert fetched.items[0].quantity == Decimal("10.0000")
    assert listed["total"] == 1
    assert listed["items"][0].id == created.id


def test_create_qc_inbound(db_session):
    user = _user()
    _vendor, _project, order = _seed_order(db_session)
    issue = _create_issued(db_session, user, order)
    inbound = QcInboundService(db_session).create_inbound(
        _qc_payload(order, issue, writeoff_qty=Decimal("4.0000")),
        user,
    )

    assert inbound.status == "DRAFT"
    assert inbound.inbound_no.startswith("OQ-")
    assert inbound.issue_id == issue.id
    assert inbound.items[0].writeoff_qty == Decimal("4.0000")
    fetched = QcInboundService(db_session).get_inbound(inbound.id, user)
    assert fetched.id == inbound.id


def test_generate_reconciliation_statement(db_session):
    user = _user()
    vendor, project, order = _seed_order(db_session, total_amount=Decimal("1000.00"))
    today = date.today()
    statement = ReconciliationService(db_session).generate(
        ReconciliationGenerate(
            vendor_id=vendor.id,
            project_id=project.id,
            period_start=today,
            period_end=today,
            tax_rate=Decimal("13"),
        ),
        user,
    )

    assert statement.statement_no.startswith("OR-")
    assert statement.vendor_id == vendor.id
    assert statement.process_fee == Decimal("1000.00")
    assert statement.items[0].order_id == order.id
    fetched = ReconciliationService(db_session).get_statement(statement.id, user)
    assert fetched.id == statement.id


def test_qc_confirm_writes_off_issue_quantities(db_session):
    user = _user()
    _vendor, _project, order = _seed_order(db_session)
    issue = _create_issued(db_session, user, order, quantity=Decimal("10.0000"))
    inbound = QcInboundService(db_session).create_inbound(
        _qc_payload(order, issue, writeoff_qty=Decimal("6.0000")),
        user,
    )

    QcInboundService(db_session).confirm_inbound(inbound.id, user)
    issue_item = (
        db_session.query(OutsourcingMaterialIssueItem)
        .filter(OutsourcingMaterialIssueItem.id == issue.items[0].id)
        .one()
    )

    assert issue_item.consumed_qty == Decimal("6.0000")
    assert issue_item.balance_qty == Decimal("4.0000")


def test_qc_confirm_rejects_over_writeoff(db_session):
    user = _user()
    _vendor, _project, order = _seed_order(db_session)
    issue = _create_issued(db_session, user, order, quantity=Decimal("10.0000"))
    inbound = QcInboundService(db_session).create_inbound(
        _qc_payload(order, issue, writeoff_qty=Decimal("10.0001")),
        user,
    )

    with pytest.raises(HTTPException) as exc_info:
        QcInboundService(db_session).confirm_inbound(inbound.id, user)

    assert exc_info.value.status_code == 400
    issue_item = (
        db_session.query(OutsourcingMaterialIssueItem)
        .filter(OutsourcingMaterialIssueItem.id == issue.items[0].id)
        .one()
    )
    assert issue_item.consumed_qty == Decimal("0.0000")
    assert issue_item.balance_qty == Decimal("10.0000")


def test_scrap_deduction_enters_reconciliation_summary(db_session):
    user = _user()
    vendor, project, order = _seed_order(db_session, total_amount=Decimal("1000.00"))
    issue = _create_issued(db_session, user, order)
    inbound = QcInboundService(db_session).create_inbound(
        _qc_payload(
            order,
            issue,
            writeoff_qty=Decimal("10.0000"),
            scrap_deduction=Decimal("50.00"),
        ),
        user,
    )
    confirmed = QcInboundService(db_session).confirm_inbound(inbound.id, user)
    today = date.today()
    statement = ReconciliationService(db_session).generate(
        ReconciliationGenerate(
            vendor_id=vendor.id,
            project_id=project.id,
            period_start=today,
            period_end=today,
            tax_rate=Decimal("13"),
        ),
        user,
    )

    assert confirmed.scrap_deduction == Decimal("50.00")
    assert statement.defect_deduction == Decimal("50.00")
    assert statement.items[0].defect_deduction == Decimal("50.00")
    assert statement.process_fee == Decimal("1000.00")
    expected_tax = calc_tax(Decimal("950.00"), Decimal("13"))
    expected_total = calc_total(
        Decimal("1000.00"), Decimal("0.00"), Decimal("50.00"), expected_tax
    )
    assert statement.tax_amount == expected_tax
    assert statement.total_amount == expected_total


def test_reconciliation_amounts_use_decimal_not_float(db_session):
    user = _user()
    vendor, project, _order = _seed_order(db_session)
    process_fee = money(Decimal("0.10") + Decimal("0.20"))
    statement = ReconciliationService(db_session).create_statement(
        ReconciliationCreate(
            vendor_id=vendor.id,
            project_id=project.id,
            period_start=date.today(),
            period_end=date.today(),
            process_fee=process_fee,
            rush_fee=Decimal("0.00"),
            defect_deduction=Decimal("0.00"),
            tax_rate=Decimal("13"),
        ),
        user,
    )

    assert process_fee == Decimal("0.30")
    assert isinstance(statement.process_fee, Decimal)
    assert isinstance(statement.tax_amount, Decimal)
    assert isinstance(statement.total_amount, Decimal)
    assert not isinstance(statement.tax_amount, float)
    assert statement.process_fee == Decimal("0.30")
    assert statement.tax_amount == Decimal("0.04")
    assert statement.total_amount == Decimal("0.34")
    assert statement.tax_amount == calc_tax(Decimal("0.30"), Decimal("13"))
    assert statement.total_amount == calc_total(
        Decimal("0.30"), Decimal("0.00"), Decimal("0.00"), Decimal("0.04")
    )


def test_decimal_utils_avoid_float_rounding():
    summed = money(Decimal("0.1") + Decimal("0.2"))
    tax_amount = calc_tax(summed, Decimal("13"))
    total_amount = calc_total(summed, Decimal("0"), Decimal("0"), tax_amount)

    assert summed == Decimal("0.30")
    assert tax_amount == Decimal("0.04")
    assert total_amount == Decimal("0.34")
    assert isinstance(tax_amount, Decimal)
    assert isinstance(total_amount, Decimal)
