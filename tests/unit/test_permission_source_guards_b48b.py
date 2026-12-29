# -*- coding: utf-8 -*-
"""源码契约：本批次权限/IDOR 修复不得回退。"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_bonus_download_requires_bonus_read():
    src = _read("app/api/v1/endpoints/bonus/allocation_sheets/download.py")
    assert 'require_permission("bonus:read")' in src


def test_bonus_calculation_requires_bonus_manage():
    src = _read("app/api/v1/endpoints/bonus/calculation.py")
    assert src.count('require_permission("bonus:manage")') >= 4


def test_production_crud_requires_production_permissions():
    workshops = _read("app/api/v1/endpoints/production/workshops.py")
    orders = _read("app/api/v1/endpoints/production/work_orders/crud.py")
    stations = _read("app/api/v1/endpoints/production/workstations.py")
    assert 'require_permission("production:read")' in workshops
    assert 'require_permission("production:manage")' in workshops
    assert 'require_permission("production:read")' in orders
    assert 'require_permission("production:manage")' in orders
    assert 'require_permission("production:read")' in stations
    assert 'require_permission("production:manage")' in stations


def test_departments_require_scoped_permissions():
    src = _read("app/api/v1/endpoints/departments/__init__.py")
    assert 'require_permission("project:read")' in src
    assert 'require_permission("timesheet:read")' in src


def test_budget_detail_uses_scoped_loader():
    src = _read("app/api/v1/endpoints/budget/budgets.py")
    assert "def get_scoped_budget_or_404" in src
    assert "get_scoped_budget_or_404(db, budget_id, current_user)" in src


def test_project_include_cost_gated_by_cost_read():
    src = _read("app/api/v1/endpoints/projects/project_crud.py")
    assert 'check_permission(current_user, "cost:read", db)' in src


def test_documents_and_timeline_check_project_access():
    docs = _read("app/api/v1/endpoints/documents/crud_refactored.py")
    timeline = _read("app/api/v1/endpoints/projects/stages/timeline.py")
    assert docs.count("check_project_access_or_raise") >= 3
    assert "check_project_access_or_raise" in timeline
    assert "get_current_active_user" in timeline


def test_issue_templates_write_permission_and_shared_guard():
    src = _read("app/api/v1/endpoints/issues/templates.py")
    assert 'require_permission("issue:update")' in src
    assert 'require_permission("issue:create")' in src
    assert "系统共享模板仅超级管理员" in src


def test_scheduler_configs_read_requires_admin():
    src = _read("app/api/v1/endpoints/scheduler/configs.py")
    assert src.count('check_permission(current_user, "scheduler:admin", db)') >= 4


def test_culture_wall_mutations_are_authorized():
    contents = _read("app/api/v1/endpoints/culture_wall/contents.py")
    config = _read("app/api/v1/endpoints/culture_wall_config.py")
    assert "_can_manage_culture_content" in contents
    assert "仅管理员可审核文化墙内容" in contents
    assert "_require_culture_wall_admin" in config


def test_node_tasks_enforce_project_access():
    src = _read("app/api/v1/endpoints/node_tasks.py")
    assert "_ensure_task_access" in src
    assert "_ensure_node_project_access" in src
    assert "仅可查看本人任务" in src
