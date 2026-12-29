# -*- coding: utf-8 -*-
"""毛利成本红线服务：多租户隔离与敏感成本权限拦截。"""

from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.services.cost.controls import safe_cost_fields
from app.services.margin_cost_redline.service import MarginCostRedlineService


def _user(db: Session, tenant_id: int, name: str) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"mcr_{name}_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=name,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _project(db: Session, tenant_id: int, code: str, **kwargs) -> Project:
    marker = uuid4().hex[:6]
    defaults = dict(
        tenant_id=tenant_id,
        project_code=f"{code}-{marker}",
        project_name=f"{code}项目",
        stage="S4",
        status="ST01",
        health="H1",
        progress_pct=Decimal("40"),
        is_active=True,
        is_archived=False,
        contract_amount=Decimal("200000"),
        budget_amount=Decimal("120000"),
    )
    defaults.update(kwargs)
    project = Project(**defaults)
    db.add(project)
    db.flush()
    db.add(
        ProjectCost(
            tenant_id=tenant_id,
            project_id=project.id,
            cost_type="MATERIAL",
            source_type="PURCHASE_ORDER",
            amount=Decimal("90000"),
            cost_basis="ACTUAL",
        )
    )
    db.commit()
    db.refresh(project)
    return project


def test_safe_cost_fields_redacts_labor_identity():
    cost = type("C", (), {"source_type": "LABOR_COST", "source_id": 9, "source_no": "TS-1"})()
    safe = safe_cost_fields(cost)
    assert safe["source_id"] is None
    assert safe["source_no"] is None
    assert "人工月结" in safe["description"]


def test_permission_blocks_amount_export(db_session: Session):
    user = _user(db_session, 1, "noperm")
    service = MarginCostRedlineService(db_session, user)
    with patch.object(service, "can_view_amounts", return_value=False):
        with pytest.raises(HTTPException) as exc:
            service.export_weekly_csv_rows()
        assert exc.value.status_code == 403


def test_dashboard_masks_amounts_without_cost_permission(db_session: Session):
    user = _user(db_session, 1, "viewer")
    project = _project(db_session, 1, "MASK")

    service = MarginCostRedlineService(db_session, user)
    with (
        patch.object(service, "can_view_amounts", return_value=False),
        patch(
            "app.services.margin_cost_redline.service.visible",
            return_value=db_session.query(Project).filter(Project.id == project.id),
        ),
    ):
        board = service.get_dashboard()

    assert board["summary"]["amounts_visible"] is False
    assert board["summary"]["high_risk_contract_amount"] is None
    assert board["projects"]
    row = board["projects"][0]
    assert row["amounts_visible"] is False
    assert row["actual_cost"] is None
    assert row["contract_amount_ex_tax"] is None
    assert row["risk_level"] in {"GREEN", "YELLOW", "RED"}


def test_dashboard_tenant_isolation(db_session: Session):
    user_a = _user(db_session, 101, "tenA")
    user_b = _user(db_session, 202, "tenB")
    project_a = _project(db_session, 101, "TA")
    project_b = _project(db_session, 202, "TB")

    service_a = MarginCostRedlineService(db_session, user_a)
    with (
        patch.object(service_a, "can_view_amounts", return_value=True),
        patch(
            "app.services.margin_cost_redline.service.visible",
            return_value=db_session.query(Project).filter(
                Project.tenant_id == 101, Project.id == project_a.id
            ),
        ),
    ):
        board_a = service_a.get_dashboard()

    ids_a = {row["project_id"] for row in board_a["projects"]}
    assert project_a.id in ids_a
    assert project_b.id not in ids_a

    service_b = MarginCostRedlineService(db_session, user_b)
    with (
        patch.object(service_b, "can_view_amounts", return_value=True),
        patch(
            "app.services.margin_cost_redline.service.visible",
            return_value=db_session.query(Project).filter(
                Project.tenant_id == 202, Project.id == project_b.id
            ),
        ),
    ):
        board_b = service_b.get_dashboard()
    ids_b = {row["project_id"] for row in board_b["projects"]}
    assert project_b.id in ids_b
    assert project_a.id not in ids_b


def test_threshold_upsert_and_disposition(db_session: Session):
    user = _user(db_session, 1, "mgr")
    project = _project(db_session, 1, "TH")
    service = MarginCostRedlineService(db_session, user)

    with (
        patch.object(service, "can_view_amounts", return_value=True),
        patch(
            "app.services.margin_cost_redline.service.require_project",
            return_value=project,
        ),
    ):
        th = service.upsert_threshold(
            {
                "forecast_margin_yellow_pct": 22,
                "forecast_margin_red_pct": 8,
                "project_id": None,
            }
        )
        assert th["forecast_margin_yellow_pct"] == 22.0
        assert th["forecast_margin_red_pct"] == 8.0

        result = service.update_disposition(project.id, "ACKNOWLEDGED", "先冻结采购")
        assert result["status"] == "ACKNOWLEDGED"
        assert result["management_note"] == "先冻结采购"
        assert result["risk_level"] in {"GREEN", "YELLOW", "RED"}


def test_drilldown_requires_cost_permission(db_session: Session):
    user = _user(db_session, 1, "plain")
    project = _project(db_session, 1, "DR")
    service = MarginCostRedlineService(db_session, user)
    with (
        patch.object(service, "can_view_amounts", return_value=False),
        patch(
            "app.services.margin_cost_redline.service.require_project",
            return_value=project,
        ),
    ):
        with pytest.raises(HTTPException) as exc:
            service.get_project_drilldown(project.id)
        assert exc.value.status_code == 403
