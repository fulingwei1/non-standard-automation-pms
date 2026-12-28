# -*- coding: utf-8 -*-
"""售后备件领用与质保费用独立归集（会计口径）测试。"""

from datetime import date
from decimal import Decimal

from app.api.v1.endpoints import after_sales
from app.models.after_sales import AfterSalesCostEntry, AfterSalesFieldService, AfterSalesSpareIssue
from app.models.project import Customer, Project
from app.models.project.financial import ProjectCost
from app.models.user import User
from app.services.after_sales.warranty_cost_service import (
    ENTRY_TYPE_EXPENSE,
    ENTRY_TYPE_REVENUE,
    EXPENSE_CATEGORY_AFTER_SALES,
    EXPENSE_CATEGORY_WARRANTY,
    FIELD_SERVICE_PARTS_ESTIMATE_SOURCE,
    REVENUE_CATEGORY_AFTER_SALES,
)


def _seed_project(db_session):
    admin = User(
        username="as-cost-admin",
        password_hash="x",
        real_name="AS Cost Admin",
        is_active=True,
        is_superuser=True,
    )
    customer = Customer(customer_code="AS-COST-CUST", customer_name="成本客户")
    db_session.add_all([admin, customer])
    db_session.flush()
    project = Project(
        project_code="AS-COST-PROJ",
        project_name="售后成本项目",
        customer_id=customer.id,
        pm_id=admin.id,
        warranty_start_date=date(2026, 1, 1),
        warranty_end_date=date(2026, 12, 31),
        warranty_period_months=12,
    )
    db_session.add(project)
    db_session.commit()
    return admin, project


def test_spare_issue_posts_warranty_expense_not_project_cost(db_session, monkeypatch):
    admin, project = _seed_project(db_session)
    monkeypatch.setattr(after_sales, "_send_after_sales_notification", lambda *args, **kwargs: None)

    created = after_sales.create_spare_part(
        project_id=project.id,
        part_no="COST-PART-001",
        part_name="气缸",
        part_spec="CYL-01",
        quantity=10,
        min_stock=2,
        unit_price=Decimal("100.00"),
        supplier="供应商A",
        db=db_session,
        current_user=admin,
    )
    field_service = AfterSalesFieldService(
        project_id=project.id,
        service_no="COST-FS-001",
        service_type="REPAIR",
        service_content="质保内更换气缸",
        planned_date=date(2026, 7, 4),
        status="IN_PROGRESS",
        is_warranty=True,
        charge_required=False,
        parts_cost=Decimal("0.00"),
        travel_cost=Decimal("0.00"),
        service_fee=Decimal("0.00"),
        total_cost=Decimal("0.00"),
    )
    db_session.add(field_service)
    db_session.commit()

    result = after_sales.issue_spare_part(
        project_id=project.id,
        part_id=created["id"],
        quantity=2,
        field_service_id=field_service.id,
        db=db_session,
        current_user=admin,
    )

    assert result["is_warranty"] is True
    assert result["cost_bucket"] == "WARRANTY_PARTS"
    assert result["issued_amount"] == 200.0

    issue = db_session.get(AfterSalesSpareIssue, result["issue_id"])
    cost_entry = db_session.get(AfterSalesCostEntry, result["cost_entry_id"])
    project_costs = (
        db_session.query(ProjectCost)
        .filter(
            ProjectCost.project_id == project.id,
            ProjectCost.source_module == "after_sales",
        )
        .all()
    )

    assert issue.quantity == 2
    assert cost_entry.entry_type == ENTRY_TYPE_EXPENSE
    assert cost_entry.expense_category == EXPENSE_CATEGORY_WARRANTY
    assert cost_entry.cost_category == "WARRANTY_PARTS"
    assert project_costs == []


def test_out_of_warranty_splits_expense_and_revenue(db_session, monkeypatch):
    admin, project = _seed_project(db_session)
    project.warranty_start_date = date(2024, 1, 1)
    project.warranty_end_date = date(2024, 12, 31)
    db_session.commit()
    monkeypatch.setattr(after_sales, "_send_after_sales_notification", lambda *args, **kwargs: None)

    result = after_sales.create_field_service(
        project_id=project.id,
        service_type="REPAIR",
        service_content="过保收费维修",
        planned_date=date(2026, 7, 4),
        travel_cost=Decimal("80.00"),
        service_fee=Decimal("500.00"),
        parts_cost=Decimal("120.00"),
        db=db_session,
        current_user=admin,
    )

    assert result["is_warranty"] is False
    assert result["charge_required"] is True

    entries = (
        db_session.query(AfterSalesCostEntry)
        .filter(AfterSalesCostEntry.project_id == project.id)
        .all()
    )
    by_category = {item.cost_category: item for item in entries}
    assert "BILLABLE_TRAVEL" in by_category
    assert "BILLABLE_PARTS" in by_category
    assert "AFTER_SALES_REVENUE" in by_category
    assert by_category["AFTER_SALES_REVENUE"].entry_type == ENTRY_TYPE_REVENUE
    assert by_category["AFTER_SALES_REVENUE"].expense_category == REVENUE_CATEGORY_AFTER_SALES
    assert by_category["BILLABLE_TRAVEL"].expense_category == EXPENSE_CATEGORY_AFTER_SALES

    # service_fee 不得计入成本合计
    summary = after_sales.get_warranty_costs(
        project_id=project.id,
        db=db_session,
        current_user=admin,
    )
    assert summary["after_sales_expense_total"] == 200.0  # 80 travel + 120 parts
    assert summary["after_sales_revenue_total"] == 500.0
    assert summary["billable_revenue_or_charge_total"] == 500.0
    assert summary["warranty_expense_total"] == 0.0
    assert (
        db_session.query(ProjectCost)
        .filter(ProjectCost.project_id == project.id, ProjectCost.source_module == "after_sales")
        .count()
        == 0
    )


def test_spare_issue_supersedes_field_service_parts_estimate(db_session, monkeypatch):
    """现场服务预估 parts_cost + 真实出库不得重复入账。"""
    admin, project = _seed_project(db_session)
    monkeypatch.setattr(after_sales, "_send_after_sales_notification", lambda *args, **kwargs: None)

    created_part = after_sales.create_spare_part(
        project_id=project.id,
        part_no="COST-PART-DEDUP",
        part_name="传感器",
        part_spec="SEN-01",
        quantity=10,
        min_stock=1,
        unit_price=Decimal("50.00"),
        supplier="供应商B",
        db=db_session,
        current_user=admin,
    )
    fs = after_sales.create_field_service(
        project_id=project.id,
        service_type="REPAIR",
        service_content="质保内换件",
        planned_date=date(2026, 7, 4),
        parts_cost=Decimal("150.00"),  # 预估
        travel_cost=Decimal("0"),
        service_fee=Decimal("0"),
        db=db_session,
        current_user=admin,
    )

    estimate = (
        db_session.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.field_service_id == fs["id"],
            AfterSalesCostEntry.source_type == FIELD_SERVICE_PARTS_ESTIMATE_SOURCE,
        )
        .one()
    )
    assert estimate.amount == Decimal("150.00")

    issue_result = after_sales.issue_spare_part(
        project_id=project.id,
        part_id=created_part["id"],
        quantity=2,
        field_service_id=fs["id"],
        db=db_session,
        current_user=admin,
    )
    assert issue_result["voided_parts_estimates"] == 1

    db_session.refresh(estimate)
    assert estimate.amount == Decimal("0")
    assert "superseded_by_spare_issue" in (estimate.description or "")

    issue_entries = (
        db_session.query(AfterSalesCostEntry)
        .filter(
            AfterSalesCostEntry.project_id == project.id,
            AfterSalesCostEntry.source_type == "after_sales_spare_issue",
            AfterSalesCostEntry.entry_type == ENTRY_TYPE_EXPENSE,
        )
        .all()
    )
    assert len(issue_entries) == 1
    assert issue_entries[0].amount == Decimal("100.00")

    summary = after_sales.get_warranty_costs(
        project_id=project.id,
        db=db_session,
        current_user=admin,
    )
    # 仅真实出库 100，不含预估 150
    assert summary["warranty_expense_total"] == 100.0
    assert summary["expense_by_category"].get("WARRANTY_PARTS") == 100.0


def test_create_warranty_uses_acceptance_window_and_dedupes(db_session, monkeypatch):
    admin, project = _seed_project(db_session)
    monkeypatch.setattr(after_sales, "_send_after_sales_notification", lambda *args, **kwargs: None)

    first = after_sales.create_warranty(
        project_id=project.id,
        warranty_type="STANDARD",
        warranty_months=12,
        scope="首次创建",
        db=db_session,
        current_user=admin,
    )
    second = after_sales.create_warranty(
        project_id=project.id,
        warranty_type="EXTENDED",
        warranty_months=12,
        scope="重复创建应复用",
        db=db_session,
        current_user=admin,
    )

    assert first["reused_existing"] is False
    assert second["reused_existing"] is True
    assert first["id"] == second["id"]
    assert first["warranty_start"] == "2026-01-01"
    assert first["warranty_end"] == "2026-12-31"
