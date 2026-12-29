# -*- coding: utf-8 -*-
"""终验后成本归集切分测试。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.cost.cost_collection_service import CostCollectionService
from app.services.project_profit_accounting.collection_hook import (
    redirect_or_keep_project_cost,
    should_route_to_period_expense,
)


def test_should_route_when_after_cutoff():
    db = MagicMock()
    project = SimpleNamespace(id=1, tenant_id=10, warranty_start_date=date(2026, 6, 1))
    db.query.return_value.filter.return_value.first.return_value = project
    with patch(
        "app.services.project_profit_accounting.collection_hook.is_post_acceptance",
        return_value=True,
    ):
        assert should_route_to_period_expense(db, 1, date(2026, 7, 1)) is True


def test_redirect_deletes_existing_project_cost():
    db = MagicMock()
    project = SimpleNamespace(id=1, tenant_id=10)
    existing = SimpleNamespace(id=88)
    expense = SimpleNamespace(id=5)

    with patch(
        "app.services.project_profit_accounting.collection_hook.should_route_to_period_expense",
        return_value=True,
    ), patch(
        "app.services.project_profit_accounting.collection_hook.record_post_acceptance_expense",
        return_value=expense,
    ):
        db.query.return_value.filter.return_value.first.return_value = project
        result = redirect_or_keep_project_cost(
            db,
            project_id=1,
            cost_date=date(2026, 7, 10),
            cost_type="MATERIAL",
            amount=Decimal("1000"),
            source_type="PURCHASE_ORDER",
            source_id=11,
            existing_cost=existing,
        )

    assert result["routed"] is True
    db.delete.assert_called_once_with(existing)


def test_collect_from_purchase_routes_post_acceptance():
    db = MagicMock()
    order = SimpleNamespace(
        id=11,
        project_id=1,
        order_no="PO-11",
        order_title="Spare",
        status="RECEIVED",
        received_amount=Decimal("5000"),
        tax_amount=Decimal("0"),
        total_amount=Decimal("5000"),
        order_date=date(2026, 7, 5),
    )
    db.query.return_value.filter.return_value.first.side_effect = [
        order,  # load order
    ]

    with patch.object(
        CostCollectionService, "_find_source_cost", return_value=None
    ), patch.object(
        CostCollectionService, "_purchase_cost_date", return_value=date(2026, 7, 5)
    ), patch.object(
        CostCollectionService, "_route_post_acceptance_if_needed", return_value=True
    ) as route:
        result = CostCollectionService.collect_from_purchase_order(db, 11, created_by=1)

    assert result is None
    route.assert_called_once()
    kwargs = route.call_args.kwargs
    assert kwargs["cost_type"] == "MATERIAL"
    assert kwargs["source_type"] == "PURCHASE_ORDER"


def test_collect_from_work_order_routes_post_acceptance():
    db = MagicMock()
    work_order = SimpleNamespace(
        id=22,
        project_id=1,
        tenant_id=10,
        status="COMPLETED",
        actual_hours=Decimal("8"),
        assigned_to=3,
        task_type="PRODUCTION",
        task_name="Rework",
        work_order_no="WO-22",
        machine_id=None,
        actual_end_time=None,
        plan_end_date=date(2026, 8, 1),
    )

    with patch(
        "app.models.production.work_order.WorkOrder", create=True
    ), patch.object(
        CostCollectionService, "_find_source_cost", return_value=None
    ), patch(
        "app.services.payroll_cost.accrual.overlapping_work_order", return_value=False
    ), patch(
        "app.services.payroll_cost.accrual._locked", return_value=set()
    ), patch.object(
        CostCollectionService,
        "_work_order_hourly_rate",
        return_value=Decimal("100"),
    ), patch.object(
        CostCollectionService, "_route_post_acceptance_if_needed", return_value=True
    ) as route:
        # WorkOrder query
        db.query.return_value.filter.return_value.first.return_value = work_order
        result = CostCollectionService.collect_from_work_order(db, 22, created_by=1)

    assert result is None
    assert route.called
