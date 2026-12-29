# -*- coding: utf-8 -*-
"""安全回归：定时任务必须按 tenant_id 循环，避免跨租户串数。"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_issue_scheduled_tasks_use_iter_active_tenants():
    src = (ROOT / "app/utils/scheduled_tasks/issue_scheduled_tasks.py").read_text(
        encoding="utf-8"
    )
    assert "iter_active_tenants" in src
    assert "tenant_id=issue.tenant_id" in src or "tenant_id=issue.tenant_id," in src
    assert "tenant_id=tenant_id" in src  # 快照按租户写入
    # 禁止无租户上下文的全表聚合入口残留
    assert "for tenant_id in iter_active_tenants(db)" in src


def test_project_health_tasks_use_iter_active_tenants():
    src = (ROOT / "app/utils/scheduled_tasks/project_health_tasks.py").read_text(
        encoding="utf-8"
    )
    assert "iter_active_tenants" in src
    assert "for tenant_id in iter_active_tenants(db)" in src
    assert "tenant_id=tenant_id" in src


def test_scheduled_tasks_base_exports_tenant_helpers():
    src = (ROOT / "app/utils/scheduled_tasks/base.py").read_text(encoding="utf-8")
    assert "def active_tenant_ids" in src
    assert "def iter_active_tenants" in src


def test_timesheet_tasks_reuse_shared_tenant_iterator():
    src = (ROOT / "app/utils/scheduled_tasks/timesheet_tasks.py").read_text(
        encoding="utf-8"
    )
    assert "from app.utils.scheduled_tasks.base import iter_active_tenants" in src
    assert "for tenant_id in iter_active_tenants(db)" in src
