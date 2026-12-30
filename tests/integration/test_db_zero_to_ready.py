# -*- coding: utf-8 -*-
"""干净 SQLite：升级 → 校验 → 基线 → 幂等复跑 → 应用导入冒烟。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

pytestmark = pytest.mark.integration

REQUIRED_WORKBENCH = {
    "workbench:pm",
    "workbench:engineer",
    "workbench:executive",
}
REQUIRED_CATEGORIES = {
    "sales",
    "project",
    "engineering",
    "production",
    "procurement",
    "quality",
    "warehouse",
    "management",
    "service",
}


@pytest.fixture()
def clean_sqlite_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "zero_ready.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    monkeypatch.setenv("STRICT_API_ROUTER", "false")
    try:
        yield url
    finally:
        monkeypatch.undo()
        from tests.helpers.db_isolation import restore_shared_pytest_database

        restore_shared_pytest_database()


def test_db_zero_to_ready_flow(clean_sqlite_url: str) -> None:
    from app.common.db_migration.baseline import run_production_baseline
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.db_migration.upgrade import run_upgrade
    from app.common.db_migration.verify import verify_schema
    from app.models.base import get_db_session, reset_engine
    from app.models.user import ApiPermission, Role, User
    from app.models.sod_access_review import SodConflictRule
    from app.models.approval import ApprovalTemplate
    from app.models.project_profit_accounting import AllocationSchemeSetting
    from app.services.project_profit_accounting.constants import (
        DEFAULT_ALLOCATION_SCHEME,
        SCHEME_SIMPLE_REVENUE,
    )
    from app.services.project_profit_accounting.scheme_config import get_default_scheme

    # 1) 升级
    engine, url = get_upgrade_engine(clean_sqlite_url)
    upgrade = run_upgrade(engine, database_url=url)
    assert upgrade.to_dict()["ok"], upgrade.to_dict()["failed"]
    assert upgrade.model_table_count >= 700

    # 2) 一致性校验
    verify = verify_schema(engine)
    assert verify.ok, {
        "missing_tables": verify.missing_tables[:20],
        "missing_columns": dict(list(verify.missing_columns.items())[:10]),
    }
    assert verify.model_table_count == upgrade.model_table_count

    # schema_migrations 账本存在
    tables = set(inspect(engine).get_table_names())
    assert "schema_migrations" in tables

    # 3) 基线初始化
    reset_engine()
    get_upgrade_engine(url)
    with get_db_session() as db:
        first = run_production_baseline(db, tenant_code="DEFAULT")
    assert set(first.categories_covered) == REQUIRED_CATEGORIES
    assert REQUIRED_WORKBENCH.issubset(set(first.workbench_permissions))
    assert first.admin_username == "admin"

    with get_db_session() as db:
        role_count = db.query(Role).count()
        wb_count = (
            db.query(ApiPermission)
            .filter(ApiPermission.perm_code.in_(REQUIRED_WORKBENCH))
            .count()
        )
        sod_count = db.query(SodConflictRule).count()
        tpl_count = db.query(ApprovalTemplate).count()
        scheme = (
            db.query(AllocationSchemeSetting)
            .filter(AllocationSchemeSetting.fiscal_year.isnot(None))
            .first()
        )
        admin = db.query(User).filter(User.username == "admin").first()
        tenant_id = first.tenant_id
        assert role_count >= len(REQUIRED_CATEGORIES)
        assert wb_count == 3
        assert sod_count >= 5
        assert tpl_count >= 12
        assert scheme is not None
        assert scheme.default_scheme == DEFAULT_ALLOCATION_SCHEME
        assert admin is not None and admin.is_superuser
        assert get_default_scheme(db, tenant_id) == DEFAULT_ALLOCATION_SCHEME
        # 双模式可切换（不在基线里强制改写，仅验证常量可用）
        assert SCHEME_SIMPLE_REVENUE != DEFAULT_ALLOCATION_SCHEME

    # 4) 重复幂等：计数不膨胀，配置不被覆盖
    with get_db_session() as db:
        # 模拟线上已改分摊口径
        row = db.query(AllocationSchemeSetting).first()
        row.default_scheme = SCHEME_SIMPLE_REVENUE
        db.commit()
        tenant_id = row.tenant_id

    with get_db_session() as db:
        second = run_production_baseline(db, tenant_code="DEFAULT")
        assert second.roles_created == 0
        assert second.allocation_scheme_created is False
        assert second.admin_created is False
        assert get_default_scheme(db, tenant_id) == SCHEME_SIMPLE_REVENUE
        after_roles = db.query(Role).count()
        after_sod = db.query(SodConflictRule).count()
        after_tpl = db.query(ApprovalTemplate).count()

    assert after_roles == role_count
    assert after_sod == sod_count
    assert after_tpl == tpl_count

    # 5) 应用导入冒烟：能加载 FastAPI app，且健康相关表可查询
    os.environ["STRICT_API_ROUTER"] = "false"
    from app.main import app

    assert app is not None
    with create_engine(url).connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM schema_migrations")).scalar()
        assert n is not None and n >= 0
