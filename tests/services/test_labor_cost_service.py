# -*- coding: utf-8 -*-
"""工时成本服务单元测试 (LaborCostService)"""
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest


def _make_db():
    return MagicMock()


def _make_project(**kw):
    p = MagicMock()
    defaults = dict(
        id=1,
        project_name="比亚迪ADAS ICT测试系统",
        project_code="BYD-2024-001",
        salesperson_id=10,
        source_lead_id=None,
        opportunity_id=None,
        outcome="LOST",
        loss_reason="价格偏高",
        created_at=date(2024, 1, 1),
    )
    defaults.update(kw)
    for k, v in defaults.items():
        setattr(p, k, v)
    return p


class TestLaborCostServiceInit:
    def test_init_sets_db(self):
        from app.services.cost.labor_cost_service import LaborCostService

        db = _make_db()
        svc = LaborCostService(db)
        assert svc.db is db

    def test_default_hourly_rate_exists(self):
        from app.services.cost.labor_cost_service import LaborCostService

        assert LaborCostService.DEFAULT_HOURLY_RATE == Decimal("100")


class TestCalculateProjectLaborCost:
    def test_project_not_found_returns_failure(self):
        from app.services.cost.labor_cost_service import LaborCostService

        db = _make_db()
        db.query.return_value.filter.return_value.first.return_value = None
        result = LaborCostService.calculate_project_labor_cost(db, project_id=999)
        assert result["success"] is False
        assert "项目不存在" in result["message"]

    def test_no_approved_timesheets_returns_success_zero_cost(self,db_session):
        from app.models.project import Project
        from app.services.cost.labor_cost_service import LaborCostService
        from uuid import uuid4
        p=Project(project_code=uuid4().hex,project_name="未报工示例")
        db_session.add(p)
        db_session.commit()
        result=LaborCostService.calculate_project_labor_cost(db_session,p.id)
        assert result["success"] is True
        assert result["cost_count"]==0
        assert result["total_cost"]==0

    def test_with_timesheets_returns_cost_result(self,db_session):
        from app.models.project import Project
        from app.models.timesheet import Timesheet
        from app.models.user import User
        from app.models.hourly_rate import HourlyRateConfig
        from app.services.cost.labor_cost_service import LaborCostService
        from uuid import uuid4
        p=Project(project_code=uuid4().hex,project_name="人工归集示例")
        u=User(username=uuid4().hex,password_hash="invalid")
        db_session.add_all([p,u])
        db_session.flush()
        db_session.add(HourlyRateConfig(user_id=u.id,config_type="USER",hourly_rate=100,effective_date=date(2024,1,1),is_active=True))
        for state in ("APPROVED","DRAFT"):
            db_session.add(Timesheet(user_id=u.id,project_id=p.id,work_date=date(2024,1,15),hours=8,overtime_type="NORMAL",status=state))
        db_session.commit()
        for _ in range(2):
            result=LaborCostService.calculate_project_labor_cost(db_session,p.id)
            assert result["success"] is True
            assert result["cost_count"]==1
            assert result["total_cost"]==800.0
            assert p.actual_cost==800


class TestCalculateAllProjectsLaborCost:
    def test_no_timesheets_returns_empty_results(self):
        from app.services.cost.labor_cost_service import LaborCostService

        db = _make_db()
        # query returns empty list of project ids
        db.query.return_value.filter.return_value.distinct.return_value.all.return_value = []
        result = LaborCostService.calculate_all_projects_labor_cost(db)
        assert result["success"] is True
        assert result["total_projects"] == 0
        assert result["success_count"] == 0


class TestCalculateMonthlyLaborCost:
    def test_delegates_to_all_projects(self):
        from app.services.cost.labor_cost_service import LaborCostService

        db = _make_db()
        with patch.object(LaborCostService, "calculate_all_projects_labor_cost") as mock_all:
            mock_all.return_value = {"success": True, "total_projects": 0}
            result = LaborCostService.calculate_monthly_labor_cost(db, year=2024, month=1)
            mock_all.assert_called_once()
            assert result["success"] is True


class TestLaborCostExpenseServiceIdentifyLostProjects:
    def test_identify_lost_projects_no_outcome_filter(self):
        from app.services.cost.labor_cost_service import LaborCostExpenseService

        db = _make_db()
        project = _make_project(id=1, outcome="LOST")
        db.query.return_value.filter.return_value.all.return_value = [project]

        svc = LaborCostExpenseService(db)
        svc._has_detailed_design = MagicMock(return_value=False)
        svc._get_project_hours = MagicMock(return_value=40.0)
        svc._calculate_project_cost = MagicMock(return_value=Decimal("4000"))

        result = svc.identify_lost_projects()
        assert len(result) == 1
        assert result[0]["project_id"] == 1
        assert result[0]["total_hours"] == 40.0

    def test_identify_lost_projects_empty(self):
        from app.services.cost.labor_cost_service import LaborCostExpenseService

        db = _make_db()
        db.query.return_value.filter.return_value.all.return_value = []

        svc = LaborCostExpenseService(db)
        result = svc.identify_lost_projects()
        assert result == []
