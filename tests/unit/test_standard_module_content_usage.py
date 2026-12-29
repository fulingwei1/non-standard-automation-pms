# -*- coding: utf-8 -*-
"""模块 BOM/AVL/资产/用法写入：幽灵表门禁依赖这些业务入口。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")
os.environ.setdefault("SECRET_KEY", "01234567890123456789012345678901")

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.standard_module import (
    AiModuleAsset,
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
    ModuleUsage,
    ModuleUsageHistoryItem,
)
from app.services.standard_module.content_service import ModuleContentService
from app.services.standard_module.usage_service import ModuleUsageService
from app.services.standard_module.version_service import ModuleVersionService


def _session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.close()

    for table in (
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleBomItem.__table__,
        AiModuleAvlItem.__table__,
        AiModuleAsset.__table__,
        ModuleUsage.__table__,
        ModuleUsageHistoryItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _draft(db, tenant_id=1):
    mod = AiStandardModule(
        tenant_id=tenant_id,
        module_name="装配夹具",
        category="机械",
        source_count=1,
        usage_count=0,
    )
    db.add(mod)
    db.commit()
    db.refresh(mod)
    ver = ModuleVersionService(db, tenant_id).create_version(
        mod.id, version="v1.0", actor_id=1
    )
    return mod, ver


class TestContentWrites:
    def test_bom_avl_asset_roundtrip(self):
        db = _session()
        _, ver = _draft(db)
        svc = ModuleContentService(db, 1)
        bom = svc.add_bom_item(
            ver.id, {"line_no": 1, "material_code": "M-01", "quantity": 2}
        )
        avl = svc.add_avl_item(bom.id, {"brand": "SMC", "priority": 1})
        asset = svc.add_asset(ver.id, {"asset_type": "DRAWING", "external_id": "DWG-1"})
        assert svc.list_bom(ver.id)[0].id == bom.id
        assert avl.module_bom_item_id == bom.id
        assert svc.list_assets(ver.id)[0].id == asset.id

    def test_published_version_rejects_bom_write(self):
        db = _session()
        _, ver = _draft(db)
        vs = ModuleVersionService(db, 1)
        vs.submit(ver.id, actor_id=1)
        vs.transition(ver.id, target_status="RECOMMENDED", actor_id=2)
        with pytest.raises(HTTPException):
            ModuleContentService(db, 1).add_bom_item(ver.id, {"line_no": 1, "quantity": 1})


class TestUsageWrites:
    def test_usage_and_history(self):
        db = _session()
        mod, ver = _draft(db)
        usage = ModuleUsageService(db, 1).create_usage(
            {
                "project_id": 9,
                "module_id": mod.id,
                "module_version_id": ver.id,
                "quantity": 1,
            }
        )
        hist = ModuleUsageService(db, 1).add_history_item(
            usage.id, bom_item_id=11, baseline_item_id=22
        )
        db.refresh(mod)
        assert usage.id and hist.module_usage_id == usage.id
        assert mod.usage_count == 1

    def test_deprecated_version_cannot_be_selected(self):
        db = _session()
        mod, ver = _draft(db)
        vs = ModuleVersionService(db, 1)
        vs.submit(ver.id, actor_id=1)
        vs.transition(ver.id, target_status="RECOMMENDED", actor_id=2)
        vs.transition(ver.id, target_status="DEPRECATED", actor_id=2)
        with pytest.raises(HTTPException):
            ModuleUsageService(db, 1).create_usage(
                {"module_id": mod.id, "module_version_id": ver.id}
            )
