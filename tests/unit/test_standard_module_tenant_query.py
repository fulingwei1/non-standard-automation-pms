# -*- coding: utf-8 -*-
"""标准模块 raw SQL 检索与 tenant_id 解析。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.standard_module import (
    AiModuleAsset,
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
    ModuleUsage,
    ModuleUsageHistoryItem,
)
from app.services.standard_module.query import fetch_modules_for_tenant, resolve_tenant_id


def _session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _disable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    for table in (
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleBomItem.__table__,
        AiModuleAvlItem.__table__,
        AiModuleAsset.__table__,
        AiModuleCandidate.__table__,
        ModuleUsage.__table__,
        ModuleUsageHistoryItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


class TestResolveTenantId:
    def test_missing_tenant_raises_400(self):
        with pytest.raises(HTTPException) as exc:
            resolve_tenant_id(user=None, tenant_id=None)
        assert exc.value.status_code == 400
        assert "tenant_id" in exc.value.detail

    def test_explicit_tenant_id(self):
        assert resolve_tenant_id(tenant_id=42) == 42

    def test_from_user_attribute(self):
        class _U:
            tenant_id = 7

        assert resolve_tenant_id(user=_U()) == 7


class TestFetchModulesForTenant:
    def test_returns_only_matching_tenant_rows(self):
        db = _session()
        db.add_all(
            [
                AiStandardModule(
                    tenant_id=1,
                    module_name="租户A模块",
                    category="机械",
                    source_count=3,
                ),
                AiStandardModule(
                    tenant_id=2,
                    module_name="租户B模块",
                    category="电气",
                    source_count=9,
                ),
            ]
        )
        db.commit()

        rows = fetch_modules_for_tenant(db, 1, limit=10)
        assert len(rows) == 1
        # Row may be Row/tuple depending on SQLAlchemy version
        name = rows[0][1] if hasattr(rows[0], "__getitem__") else rows[0].module_name
        assert name == "租户A模块"

    def test_keyword_filter_scoped_to_tenant(self):
        db = _session()
        db.add_all(
            [
                AiStandardModule(
                    tenant_id=1,
                    module_name="视觉检测总成",
                    category="视觉",
                    source_count=1,
                ),
                AiStandardModule(
                    tenant_id=2,
                    module_name="视觉检测总成",
                    category="视觉",
                    source_count=1,
                ),
            ]
        )
        db.commit()

        rows = fetch_modules_for_tenant(db, 2, keyword="视觉", limit=10)
        assert len(rows) == 1
        # columns 默认含 id 为第一列
        tenant_col = rows[0]._mapping.get("tenant_id") if hasattr(rows[0], "_mapping") else None
        if tenant_col is None:
            mod_id = rows[0][0]
            mod = db.query(AiStandardModule).filter(AiStandardModule.id == mod_id).first()
            assert mod.tenant_id == 2
        else:
            assert int(tenant_col) == 2