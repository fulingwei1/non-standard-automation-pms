# -*- coding: utf-8 -*-
"""研发税务辅助账 API 路由注册与模型导入冒烟测试。"""

from datetime import date
from decimal import Decimal


def test_models_importable():
    from app.models.rd_tax_ledger import (
        RdTaxConfig,
        RdTaxExpenseEntry,
        RdTaxIpAsset,
        RdTaxMilestoneReview,
        RdTaxPersonnelHours,
        RdTaxProject,
    )

    assert RdTaxConfig.__tablename__ == "rd_tax_configs"
    assert RdTaxProject.__tablename__ == "rd_tax_projects"
    assert RdTaxMilestoneReview.__tablename__ == "rd_tax_milestone_reviews"
    assert RdTaxPersonnelHours.__tablename__ == "rd_tax_personnel_hours"
    assert RdTaxIpAsset.__tablename__ == "rd_tax_ip_assets"
    assert RdTaxExpenseEntry.__tablename__ == "rd_tax_expense_entries"


def test_models_exported_from_package():
    from app.models import (
        RdTaxConfig,
        RdTaxExpenseEntry,
        RdTaxIpAsset,
        RdTaxMilestoneReview,
        RdTaxPersonnelHours,
        RdTaxProject,
    )

    assert RdTaxConfig is not None
    assert RdTaxProject is not None
    assert RdTaxMilestoneReview is not None
    assert RdTaxPersonnelHours is not None
    assert RdTaxIpAsset is not None
    assert RdTaxExpenseEntry is not None


def test_router_prefix_and_paths():
    from app.api.v1.endpoints.rd_tax_ledger import router

    assert router.prefix == "/rd-tax-ledger"
    paths = {getattr(r, "path", None) for r in router.routes}
    assert "/rd-tax-ledger/dashboard" in paths or any(
        "dashboard" in (p or "") for p in paths
    )
    assert any("auxiliary-ledger/export" in (p or "") for p in paths)
    assert any("personnel-hours" in (p or "") for p in paths)
    assert any("ip-assets" in (p or "") for p in paths)


def test_schemas_roundtrip_fields():
    from app.schemas.rd_tax_ledger import (
        RdTaxExpenseCreate,
        RdTaxPersonnelHoursCreate,
        RdTaxProjectCreate,
    )

    project = RdTaxProjectCreate(
        initiation_no="RDTAX2026001",
        project_name="样机研发",
        budget_amount=Decimal("50000.00"),
        planned_start_date=date(2026, 1, 1),
        planned_end_date=date(2026, 6, 30),
    )
    assert project.initiation_no.startswith("RDTAX")

    hours = RdTaxPersonnelHoursCreate(
        user_id=1,
        employee_name="张三",
        year=2026,
        month=3,
        rd_hours=Decimal("100"),
        total_hours=Decimal("160"),
    )
    assert hours.month == 3

    expense = RdTaxExpenseCreate(
        project_id=1,
        fiscal_year=2026,
        expense_date=date(2026, 3, 15),
        category="PERSONNEL",
        amount=Decimal("12000.50"),
    )
    assert expense.category == "PERSONNEL"


def test_router_mounted_on_api():
    from app.api.v1.api import api_router

    paths = []
    for route in api_router.routes:
        path = getattr(route, "path", None)
        if path:
            paths.append(path)
    assert any("rd-tax-ledger" in p for p in paths)
