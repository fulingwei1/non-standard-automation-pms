# -*- coding: utf-8 -*-
"""延期根因分析服务测试，对齐现行 Task 字段与返回结构。"""

from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.progress import Task
from app.models.project import Project
from app.services.delay_root_cause_service import DelayRootCauseService


@pytest.fixture
def delay_root_cause_service(db_session: Session):
    return DelayRootCauseService(db_session)


@pytest.fixture
def test_project(db_session: Session):
    project = Project(
        project_code="PJ-DELAY-001",
        project_name="延期分析测试项目",
        planned_end_date=date.today() + timedelta(days=30),
        actual_end_date=None,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


@pytest.fixture
def test_delayed_task(db_session: Session, test_project, test_user):
    task = Task(
        project_id=test_project.id,
        task_name="延期测试任务",
        owner_id=test_user.id,
        plan_start=date.today() - timedelta(days=10),
        plan_end=date.today() - timedelta(days=5),
        actual_start=date.today() - timedelta(days=8),
        actual_end=date.today() - timedelta(days=1),
        block_reason="MATERIAL_SHORTAGE",
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)
    return task


class TestDelayRootCauseService:
    def test_init(self, db_session: Session):
        service = DelayRootCauseService(db_session)
        assert service is not None
        assert service.db == db_session

    def test_analyze_root_cause_no_tasks(self, delay_root_cause_service):
        result = delay_root_cause_service.analyze_root_cause()

        assert result["total_delayed_tasks"] == 0
        assert result["root_causes"] == []

    def test_analyze_root_cause_with_date_range(self, delay_root_cause_service):
        start_date = date.today() - timedelta(days=90)
        end_date = date.today()

        result = delay_root_cause_service.analyze_root_cause(
            start_date=start_date, end_date=end_date
        )

        assert result["analysis_period"]["start_date"] == start_date.isoformat()
        assert result["analysis_period"]["end_date"] == end_date.isoformat()

    def test_analyze_root_cause_with_project_id(
        self, delay_root_cause_service, test_project, test_delayed_task
    ):
        result = delay_root_cause_service.analyze_root_cause(project_id=test_project.id)

        assert result["total_delayed_tasks"] >= 1
        assert isinstance(result["root_causes"], list)
        assert "summary" in result

    def test_analyze_root_cause_with_reasons(self, delay_root_cause_service, test_delayed_task):
        result = delay_root_cause_service.analyze_root_cause()

        assert result["total_delayed_tasks"] >= 1
        assert result["root_causes"][0]["reason"] == "MATERIAL_SHORTAGE"

    def test_analyze_impact_no_tasks(self, delay_root_cause_service):
        result = delay_root_cause_service.analyze_impact()

        assert "analysis_period" in result
        assert "cost_impact" in result
        assert "revenue_impact" in result
        assert "affected_projects" in result

    def test_analyze_impact_with_date_range(self, delay_root_cause_service):
        start_date = date.today() - timedelta(days=90)
        end_date = date.today()

        result = delay_root_cause_service.analyze_impact(start_date=start_date, end_date=end_date)

        assert "analysis_period" in result

    def test_analyze_trends_no_data(self, delay_root_cause_service):
        result = delay_root_cause_service.analyze_trends()

        assert "trends" in result
        assert isinstance(result["trends"], list)

    def test_analyze_trends_with_months(self, delay_root_cause_service):
        result = delay_root_cause_service.analyze_trends(months=6)

        assert "period" in result
        assert "trends" in result
