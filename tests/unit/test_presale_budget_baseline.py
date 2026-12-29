# -*- coding: utf-8 -*-
"""售前交接分项预算基线 + 立项锁定 + 三算对比。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.presale_budget_snapshot import ProjectPresaleBudgetSnapshot
from app.models.project import Project
from app.models.project.financial import ProjectCost
from app.models.project_profit_accounting import ProjectPostAcceptanceExpense
from app.services.presale_budget_baseline.categories import (
    aggregate_presale_lines,
    map_presale_line,
)
from app.services.presale_budget_baseline.compare import build_three_way_compare
from app.services.presale_budget_baseline.initiation import (
    adjust_initiation_items,
    get_project_snapshot,
    lock_initiation_baseline,
)
from app.services.presale_budget_baseline.seed import seed_from_handover


def _suffix():
    return uuid4().hex[:8]


def _user(tenant_id=1, user_id=1):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id)


def _project(db, *, tenant_id=1, code=None):
    project = Project(
        tenant_id=tenant_id,
        project_code=code or f"PJ-PB-{_suffix()}",
        project_name="售前预算基线测试项目",
        stage="S2",
        status="ST01",
        health="H1",
        budget_amount=Decimal("0"),
        actual_cost=Decimal("0"),
    )
    db.add(project)
    db.flush()
    return project


def _flow(estimate_items, kinds, *, quote_id=100, quote_version_id=200, flow_id=9):
    cost_total = sum(Decimal(str(i["cost_total"])) for i in estimate_items)
    return SimpleNamespace(
        id=flow_id,
        ticket_id=7,
        quote_id=quote_id,
        quote_version_id=quote_version_id,
        data={
            "estimate": {
                "pricing": {
                    "items": estimate_items,
                    "cost_total": str(cost_total),
                    "subtotal": str(cost_total * Decimal("1.25")),
                },
                "kinds": kinds,
            }
        },
    )


@pytest.mark.unit
class TestCategoryMapping:
    def test_map_material_and_labor_and_risk(self):
        assert map_presale_line(kind="material", category="材料", name="伺服") == "MATERIAL"
        assert (
            map_presale_line(kind="labor", category="人工", name="机械设计")
            == "DESIGN_LABOR"
        )
        assert (
            map_presale_line(kind="labor", category="人工", name="装配调试")
            == "ASSEMBLY_LABOR"
        )
        assert (
            map_presale_line(kind="service", category="交付储备", name="项目交付保障")
            == "RISK_RESERVE"
        )
        assert (
            map_presale_line(kind="service", category="交付阶段", name="SITE · 进场")
            == "FIELD_SERVICE"
        )

    def test_aggregate_presale_lines(self):
        items = [
            {"name": "PLC", "category": "材料", "cost_total": "1000.00"},
            {"name": "机械设计", "category": "人工", "cost_total": "800.00"},
            {"name": "装配调试", "category": "人工", "cost_total": "500.00"},
            {"name": "项目交付保障", "category": "交付储备", "cost_total": "200.00"},
        ]
        kinds = ["material", "labor", "labor", "service"]
        rows = aggregate_presale_lines(items, kinds)
        by_cat = {r["cost_category"]: r["amount"] for r in rows}
        assert by_cat["MATERIAL"] == Decimal("1000.00")
        assert by_cat["DESIGN_LABOR"] == Decimal("800.00")
        assert by_cat["ASSEMBLY_LABOR"] == Decimal("500.00")
        assert by_cat["RISK_RESERVE"] == Decimal("200.00")


@pytest.mark.unit
class TestSeedFromHandover:
    def test_creates_frozen_snapshot_and_draft_budget(self, db_session):
        project = _project(db_session, tenant_id=11)
        flow = _flow(
            [
                {"name": "标准件", "category": "材料", "cost_total": "3000.00"},
                {"name": "外协机加", "category": "外协", "cost_total": "1200.00"},
                {"name": "装配调试", "category": "人工", "cost_total": "1800.00"},
            ],
            ["material", "service", "labor"],
            quote_id=55,
        )
        result = seed_from_handover(
            db_session, project=project, flow=flow, user=_user(11, 3)
        )
        db_session.flush()

        assert result["created"] is True
        snapshot = result["snapshot"]
        budget = result["budget"]
        assert snapshot.status == "FROZEN"
        assert snapshot.quote_id == 55
        assert snapshot.total_amount == Decimal("6000.00")
        assert len(snapshot.items) >= 3
        assert budget.status == "DRAFT"
        assert budget.presale_snapshot_id == snapshot.id
        assert budget.is_initiation_baseline is False
        assert budget.total_amount == Decimal("6000.00")
        assert project.budget_amount == Decimal("6000.00")

        # 幂等：再次交接不重复建快照
        again = seed_from_handover(
            db_session, project=project, flow=flow, user=_user(11, 3)
        )
        assert again["created"] is False
        assert (
            db_session.query(ProjectPresaleBudgetSnapshot)
            .filter(ProjectPresaleBudgetSnapshot.project_id == project.id)
            .count()
            == 1
        )

    def test_tenant_isolation_on_snapshot_lookup(self, db_session):
        project = _project(db_session, tenant_id=21)
        flow = _flow(
            [{"name": "材料", "category": "材料", "cost_total": "100.00"}],
            ["material"],
        )
        seed_from_handover(db_session, project=project, flow=flow, user=_user(21, 1))
        db_session.flush()
        assert get_project_snapshot(db_session, project_id=project.id, tenant_id=21)
        assert (
            get_project_snapshot(db_session, project_id=project.id, tenant_id=99) is None
        )


@pytest.mark.unit
class TestInitiationAdjustAndLock:
    def test_adjust_does_not_mutate_presale_snapshot(self, db_session):
        project = _project(db_session, tenant_id=31)
        flow = _flow(
            [
                {"name": "材料", "category": "材料", "cost_total": "2000.00"},
                {"name": "装配", "category": "人工", "cost_total": "1000.00"},
            ],
            ["material", "labor"],
        )
        seeded = seed_from_handover(
            db_session, project=project, flow=flow, user=_user(31, 2)
        )
        db_session.flush()
        snapshot = seeded["snapshot"]
        budget = seeded["budget"]
        original_snap_total = snapshot.total_amount
        original_snap_items = {
            i.cost_category: i.amount for i in snapshot.items
        }

        adjust_initiation_items(
            db_session,
            budget=budget,
            items=[
                {"cost_category": "MATERIAL", "budget_amount": "2500.00"},
                {"cost_category": "ASSEMBLY_LABOR", "budget_amount": "1200.00"},
            ],
            user=_user(31, 2),
        )
        db_session.flush()
        db_session.refresh(snapshot)
        db_session.refresh(budget)

        assert snapshot.total_amount == original_snap_total
        for item in snapshot.items:
            assert item.amount == original_snap_items[item.cost_category]
        assert budget.total_amount == Decimal("3700.00")
        assert budget.is_initiation_baseline is False

        lock_initiation_baseline(
            db_session,
            budget=budget,
            project=project,
            user=_user(31, 2),
            note="立项核定锁定",
        )
        db_session.flush()
        assert budget.is_initiation_baseline is True
        assert budget.status == "APPROVED"
        assert project.budget_amount == Decimal("3700.00")
        # 快照仍不变
        assert snapshot.total_amount == original_snap_total

        with pytest.raises(HTTPException):
            adjust_initiation_items(
                db_session,
                budget=budget,
                items=[{"cost_category": "MATERIAL", "budget_amount": "1"}],
                user=_user(31, 2),
            )


@pytest.mark.unit
class TestThreeWayCompare:
    def test_variances_and_post_acceptance_excluded_from_cogs(self, db_session):
        project = _project(db_session, tenant_id=41)
        flow = _flow(
            [
                {"name": "材料", "category": "材料", "cost_total": "5000.00"},
                {"name": "装配", "category": "人工", "cost_total": "2000.00"},
            ],
            ["material", "labor"],
        )
        seeded = seed_from_handover(
            db_session, project=project, flow=flow, user=_user(41, 5)
        )
        budget = seeded["budget"]
        adjust_initiation_items(
            db_session,
            budget=budget,
            items=[
                {"cost_category": "MATERIAL", "budget_amount": "5500.00"},
                {"cost_category": "ASSEMBLY_LABOR", "budget_amount": "2200.00"},
            ],
            user=_user(41, 5),
        )
        lock_initiation_baseline(
            db_session, budget=budget, project=project, user=_user(41, 5)
        )

        # 主营实际成本
        db_session.add(
            ProjectCost(
                tenant_id=41,
                project_id=project.id,
                cost_type="MATERIAL",
                cost_category="PURCHASE",
                amount=Decimal("5800.00"),
                cost_date=date(2026, 3, 1),
                cost_basis="ACTUAL",
                description="采购材料",
            )
        )
        db_session.add(
            ProjectCost(
                tenant_id=41,
                project_id=project.id,
                cost_type="LABOR",
                cost_category="LABOR",
                amount=Decimal("2100.00"),
                cost_date=date(2026, 4, 1),
                cost_basis="ACTUAL",
                description="装配人工",
            )
        )
        # 终验后期间费用：不计入主营实际成本
        db_session.add(
            ProjectPostAcceptanceExpense(
                tenant_id=41,
                project_id=project.id,
                expense_type="MATERIAL",
                expense_category="AFTER_SALES",
                accounting_treatment="SELLING_EXPENSE",
                amount=Decimal("900.00"),
                expense_date=date(2026, 12, 1),
                cutoff_date=date(2026, 11, 1),
                description="终验后备件",
            )
        )
        db_session.flush()

        result = build_three_way_compare(
            db_session,
            project,
            tenant_id=41,
            contract_net=Decimal("12000.00"),
        )
        assert result["presale_estimate"] == Decimal("7000.00")
        assert result["initiation_budget"] == Decimal("7700.00")
        assert result["actual_cost"] == Decimal("7900.00")
        assert result["initiation_adjustment"] == Decimal("700.00")
        assert result["execution_variance"] == Decimal("200.00")
        assert result["post_acceptance_expense"] == Decimal("900.00")
        assert result["initiation_locked"] is True
        # 毛利率：立项 vs 实际应有变化
        assert result["initiation_margin"] is not None
        assert result["actual_margin"] is not None
        assert result["margin_change_vs_initiation"] is not None

    def test_unlocked_initiation_equals_presale(self, db_session):
        project = _project(db_session, tenant_id=51)
        flow = _flow(
            [{"name": "材料", "category": "材料", "cost_total": "4000.00"}],
            ["material"],
        )
        seed_from_handover(db_session, project=project, flow=flow, user=_user(51, 1))
        db_session.flush()
        result = build_three_way_compare(db_session, project, tenant_id=51)
        assert result["presale_estimate"] == Decimal("4000.00")
        assert result["initiation_budget"] == Decimal("4000.00")
        assert result["initiation_adjustment"] == Decimal("0.00")
        assert result["initiation_locked"] is False
