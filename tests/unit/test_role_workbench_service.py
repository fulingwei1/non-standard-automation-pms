# -*- coding: utf-8 -*-
"""角色工作台服务：租户隔离、工时复制与任务报工。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.project import Project
from app.models.task_center import TaskUnified
from app.models.timesheet import Timesheet
from app.models.user import User
from app.services.role_workbench.service import RoleWorkbenchService


def _user(db: Session, tenant_id: int, name: str) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"rwb_{name}_{marker}",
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
        planned_end_date=date.today() + timedelta(days=30),
    )
    defaults.update(kwargs)
    project = Project(**defaults)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def test_list_pm_projects_tenant_isolation(db_session: Session):
    user_a = _user(db_session, 301, "tenA")
    user_b = _user(db_session, 302, "tenB")
    project_a = _project(db_session, 301, "RWA")
    project_b = _project(db_session, 302, "RWB")
    archived = _project(db_session, 301, "RWX", is_archived=True)

    ids_a = {row["id"] for row in RoleWorkbenchService(db_session, user_a).list_pm_projects()}
    ids_b = {row["id"] for row in RoleWorkbenchService(db_session, user_b).list_pm_projects()}

    assert project_a.id in ids_a
    assert project_b.id not in ids_a
    assert archived.id not in ids_a
    assert project_b.id in ids_b
    assert project_a.id not in ids_b


def test_copy_yesterday_timesheet(db_session: Session):
    user = _user(db_session, 311, "eng")
    project = _project(db_session, 311, "RWTS")
    yesterday = date.today() - timedelta(days=1)
    db_session.add(
        Timesheet(
            tenant_id=311,
            timesheet_no=f"TS-{uuid4().hex}",
            user_id=user.id,
            user_name=user.real_name,
            project_id=project.id,
            project_code=project.project_code,
            project_name=project.project_name,
            work_date=yesterday,
            hours=Decimal("3.5"),
            work_content="昨日装配",
            status="APPROVED",
        )
    )
    db_session.commit()

    service = RoleWorkbenchService(db_session, user)
    first = service.copy_yesterday_timesheet()
    assert first["copied"] == 1
    assert first["skipped"] == 0
    assert first["items"][0]["status"] == "DRAFT"
    assert first["items"][0]["work_date"] == date.today().isoformat()
    assert first["items"][0]["project_id"] == project.id

    second = service.copy_yesterday_timesheet()
    assert second["copied"] == 0
    assert second["skipped"] == 1


def test_executive_overview_includes_delayed(db_session: Session):
    user = _user(db_session, 321, "exec")
    delayed = _project(
        db_session,
        321,
        "RWDL",
        planned_end_date=date.today() - timedelta(days=3),
        health="H1",
        stage="S5",
    )
    healthy = _project(db_session, 321, "RWOK")
    other = _user(db_session, 322, "other")
    _project(
        db_session,
        322,
        "RWOT",
        planned_end_date=date.today() - timedelta(days=5),
    )

    overview = RoleWorkbenchService(db_session, user).get_executive_overview()
    ids = {row["id"] for row in overview["exception_projects"]}
    assert delayed.id in ids
    assert healthy.id not in ids
    delayed_row = next(row for row in overview["exception_projects"] if row["id"] == delayed.id)
    assert "延期" in delayed_row["reasons"]
    assert delayed_row["drill_path"] == f"/workbench/pm?projectId={delayed.id}"
    other_ids = {
        row["id"]
        for row in RoleWorkbenchService(db_session, other).get_executive_overview()[
            "exception_projects"
        ]
    }
    assert delayed.id not in other_ids


def test_report_hours_from_task(db_session: Session):
    user = _user(db_session, 331, "tasker")
    project = _project(db_session, 331, "RWTK")
    marker = uuid4().hex[:8]
    task = TaskUnified(
        tenant_id=331,
        task_code=f"TK-{marker}",
        title="现场接线",
        task_type="PROJECT_WBS",
        assignee_id=user.id,
        project_id=project.id,
        project_code=project.project_code,
        project_name=project.project_name,
        status="IN_PROGRESS",
        is_active=True,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    result = RoleWorkbenchService(db_session, user).report_hours_from_task(
        task.id, Decimal("2.0"), work_content="接线调试"
    )
    assert result["task_id"] == task.id
    assert result["project_id"] == project.id
    assert result["status"] == "DRAFT"
    assert result["hours"] == 2.0
    assert result["work_date"] == date.today().isoformat()

    saved = db_session.query(Timesheet).filter(Timesheet.id == result["id"]).first()
    assert saved is not None
    assert saved.user_id == user.id
    assert saved.tenant_id == 331
