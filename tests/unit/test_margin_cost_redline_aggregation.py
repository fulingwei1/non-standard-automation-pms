# -*- coding: utf-8 -*-
"""毛利/EAC 聚合与红黄绿灯阈值判定单测。"""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.project import Project, ProjectCost
from app.services.margin_cost_redline.aggregation import (
    aggregate_projects,
    compute_eac,
    detect_overrun_sources,
    margin_rate,
)
from app.services.margin_cost_redline.alerts import (
    build_root_causes,
    build_suggested_actions,
    evaluate_risk_level,
    thresholds_as_dict,
)
from app.services.margin_cost_redline.defaults import RISK_GREEN, RISK_RED, RISK_YELLOW


def test_compute_eac_uses_remaining_budget():
    eac = compute_eac(Decimal("60"), Decimal("100"), Decimal("50"))
    # remaining 40 → EAC 100; progress extrapolate 60/0.5=120 → max=120
    assert eac == Decimal("120")


def test_compute_eac_without_progress_uses_budget():
    eac = compute_eac(Decimal("40"), Decimal("100"), Decimal("0"))
    assert eac == Decimal("100")


def test_margin_rate_basic():
    assert margin_rate(Decimal("100"), Decimal("80")) == Decimal("20")
    assert margin_rate(Decimal("0"), Decimal("10")) is None


def test_evaluate_risk_red_on_loss():
    th = thresholds_as_dict()
    assert (
        evaluate_risk_level(
            budget_burn_pct=50,
            progress_pct=50,
            current_margin_rate=-5,
            forecast_margin_rate=15,
            thresholds=th,
        )
        == RISK_RED
    )


def test_evaluate_risk_red_on_low_forecast_margin():
    th = thresholds_as_dict()
    assert (
        evaluate_risk_level(
            budget_burn_pct=50,
            progress_pct=50,
            current_margin_rate=12,
            forecast_margin_rate=8,
            thresholds=th,
        )
        == RISK_RED
    )


def test_evaluate_risk_yellow_on_burn_and_lag():
    th = thresholds_as_dict()
    assert (
        evaluate_risk_level(
            budget_burn_pct=90,
            progress_pct=50,
            current_margin_rate=30,
            forecast_margin_rate=28,
            thresholds=th,
        )
        == RISK_YELLOW
    )


def test_evaluate_risk_yellow_on_forecast_below_target():
    th = thresholds_as_dict()
    assert (
        evaluate_risk_level(
            budget_burn_pct=40,
            progress_pct=40,
            current_margin_rate=22,
            forecast_margin_rate=18,
            thresholds=th,
        )
        == RISK_YELLOW
    )


def test_evaluate_risk_green():
    th = thresholds_as_dict()
    assert (
        evaluate_risk_level(
            budget_burn_pct=40,
            progress_pct=45,
            current_margin_rate=30,
            forecast_margin_rate=28,
            thresholds=th,
        )
        == RISK_GREEN
    )


def test_overrun_sources_and_actions():
    budget = {
        "material": Decimal("100"),
        "labor": Decimal("50"),
        "outsourcing": Decimal("0"),
        "travel": Decimal("0"),
        "change_rework": Decimal("0"),
        "other": Decimal("0"),
        "total": Decimal("150"),
    }
    actual = {
        "material": Decimal("140"),
        "labor": Decimal("80"),
        "outsourcing": Decimal("0"),
        "travel": Decimal("0"),
        "change_rework": Decimal("30"),
        "other": Decimal("0"),
        "total": Decimal("250"),
    }
    sources = detect_overrun_sources(budget, actual)
    assert sources["material"]["triggered"] is True
    assert sources["labor"]["triggered"] is True
    assert sources["change_rework"]["triggered"] is True

    causes = build_root_causes(
        risk_level=RISK_RED,
        budget_burn_pct=120,
        progress_pct=40,
        current_margin_rate=-2,
        forecast_margin_rate=5,
        overrun_sources=sources,
        thresholds=thresholds_as_dict(),
    )
    assert any("亏本" in c for c in causes)
    actions = build_suggested_actions(RISK_RED, sources)
    assert any("冻结非必要采购" in a for a in actions)
    assert any("变更签证" in a for a in actions)


def test_aggregate_projects_margin_and_eac(db_session: Session):
    marker = uuid4().hex[:8]
    project = Project(
        tenant_id=1,
        project_code=f"MCR-{marker}",
        project_name="红线聚合测试",
        stage="S5",
        status="ST01",
        health="H1",
        progress_pct=Decimal("50"),
        is_active=True,
        is_archived=False,
        contract_amount=Decimal("100000"),
        budget_amount=Decimal("70000"),
    )
    db_session.add(project)
    db_session.flush()
    db_session.add(
        ProjectCost(
            tenant_id=1,
            project_id=project.id,
            cost_type="MATERIAL",
            source_type="PURCHASE_ORDER",
            amount=Decimal("40000"),
            cost_basis="ACTUAL",
            description="物料",
        )
    )
    db_session.add(
        ProjectCost(
            tenant_id=1,
            project_id=project.id,
            cost_type="LABOR",
            source_type="LABOR_COST",
            amount=Decimal("20000"),
            cost_basis="ACTUAL",
            description="工时",
        )
    )
    db_session.commit()

    result = aggregate_projects(db_session, [project])[project.id]
    assert float(result["actual_cost"]) == 60000.0
    assert float(result["budget_cost"]) == 70000.0
    # progress 50% → eac_progress = 120000; budget path = 70000 → max 120000
    assert float(result["eac_cost"]) == 120000.0
    assert result["current_margin_rate"] == 40.0
    assert result["forecast_margin_rate"] == -20.0
    assert result["actual_breakdown"]["material"] == Decimal("40000")
    assert result["actual_breakdown"]["labor"] == Decimal("20000")
