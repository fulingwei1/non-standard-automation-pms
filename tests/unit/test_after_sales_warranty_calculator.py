# -*- coding: utf-8 -*-
"""售后质保起算与判定单元测试。"""

from datetime import date

from app.models.after_sales import AfterSalesWarranty
from app.models.project import Customer, Project
from app.models.user import User
from app.services.after_sales.warranty_calculator import (
    add_months,
    compute_warranty_window,
    evaluate_project_warranty,
    expire_outdated_warranties,
    format_date_safe,
)


def _seed_project(db_session, **project_kwargs):
    admin = User(
        username="wr-calc-admin",
        password_hash="x",
        real_name="Warranty Calc",
        is_active=True,
        is_superuser=True,
    )
    customer = Customer(customer_code="WR-CALC-CUST", customer_name="质保客户")
    db_session.add_all([admin, customer])
    db_session.flush()
    project = Project(
        project_code="WR-CALC-PROJ",
        project_name="质保计算项目",
        customer_id=customer.id,
        pm_id=admin.id,
        **project_kwargs,
    )
    db_session.add(project)
    db_session.commit()
    return admin, project


def test_add_months_handles_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)


def test_format_date_safe_avoids_none_string():
    assert format_date_safe(None) is None
    assert format_date_safe(date(2026, 7, 4)) == "2026-07-04"


def test_compute_warranty_window_from_acceptance_fields(db_session):
    _, project = _seed_project(
        db_session,
        warranty_period_months=18,
        warranty_start_date=date(2026, 1, 15),
    )

    window = compute_warranty_window(db_session, project)

    assert window["warranty_start"] == date(2026, 1, 15)
    assert window["warranty_end"] == date(2027, 7, 15)
    assert window["warranty_months"] == 18


def test_expire_outdated_active_warranties(db_session):
    _, project = _seed_project(db_session)
    warranty = AfterSalesWarranty(
        project_id=project.id,
        warranty_no="WRT-EXPIRED-1",
        warranty_type="STANDARD",
        warranty_start=date(2024, 1, 1),
        warranty_end=date(2024, 12, 31),
        warranty_months=12,
        status="ACTIVE",
    )
    db_session.add(warranty)
    db_session.commit()

    expired = expire_outdated_warranties(db_session, project.id, date(2026, 7, 4))
    db_session.commit()
    db_session.refresh(warranty)

    assert expired == 1
    assert warranty.status == "EXPIRED"


def test_evaluate_uses_after_sales_warranty_dates(db_session):
    _, project = _seed_project(db_session)
    db_session.add(
        AfterSalesWarranty(
            project_id=project.id,
            warranty_no="WRT-ACTIVE-1",
            warranty_type="STANDARD",
            warranty_start=date(2026, 1, 1),
            warranty_end=date(2026, 12, 31),
            warranty_months=12,
            status="ACTIVE",
        )
    )
    db_session.commit()

    in_warranty = evaluate_project_warranty(db_session, project, date(2026, 6, 1))
    out_of_warranty = evaluate_project_warranty(db_session, project, date(2027, 2, 1))

    assert in_warranty["is_warranty"] is True
    assert in_warranty["charge_required"] is False
    assert out_of_warranty["is_warranty"] is False
    assert out_of_warranty["charge_required"] is True
