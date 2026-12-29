# -*- coding: utf-8 -*-
"""标准模块 Phase 1 评审修复：发布权限、提交人、空外键、采购价、费用迁移。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.material import Material
from app.models.purchase import GoodsReceipt, PurchaseOrder, PurchaseOrderItem
from app.models.standard_module import (
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
)
from app.services.standard_module.cost_service import ModuleCostService
from app.services.standard_module.issue_link_service import ModuleIssueLinkService
from app.services.standard_module.risk_service import ModuleRiskService
from app.services.standard_module.version_service import ModuleVersionService


def _session(*, with_purchase: bool = False):
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _disable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    tables = [
        Material.__table__,
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleBomItem.__table__,
        AiModuleAvlItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
    ]
    if with_purchase:
        tables.extend(
            [
                PurchaseOrder.__table__,
                PurchaseOrderItem.__table__,
                GoodsReceipt.__table__,
            ]
        )
    for table in tables:
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _draft(db, name="评审模块"):
    mod = AiStandardModule(
        tenant_id=1, module_name=name, category="机械", source_count=1
    )
    db.add(mod)
    db.flush()
    ver = AiModuleVersion(
        tenant_id=1, module_id=mod.id, version="v1.0", status="DRAFT"
    )
    db.add(ver)
    db.commit()
    db.refresh(mod)
    db.refresh(ver)
    return mod, ver


class TestVersionReviewGuards:
    def test_transition_cannot_bypass_submit(self):
        db = _session()
        _, ver = _draft(db)
        svc = ModuleVersionService(db, 1)
        with pytest.raises(HTTPException) as exc:
            svc.transition(ver.id, target_status="REVIEWED", actor_id=2)
        assert exc.value.status_code == 400

    def test_reviewed_without_submitter_cannot_publish(self):
        db = _session()
        _, ver = _draft(db)
        ver.status = "REVIEWED"
        ver.submitted_by = None
        db.commit()
        svc = ModuleVersionService(db, 1)
        with pytest.raises(HTTPException) as exc:
            svc.transition(ver.id, target_status="RECOMMENDED", actor_id=9)
        assert exc.value.status_code == 400
        assert "提交人" in exc.value.detail

    def test_whitespace_recommended_normalizes_in_service(self):
        db = _session()
        _, ver = _draft(db)
        svc = ModuleVersionService(db, 1)
        svc.submit(ver.id, actor_id=3)
        row = svc.transition(ver.id, target_status=" RECOMMENDED ", actor_id=4)
        assert row.status == "RECOMMENDED"


class TestNonModuleNullRefs:
    def test_mark_non_module_stores_null_fks(self):
        db = _session()
        svc = ModuleIssueLinkService(db, 1)
        link = svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=88,
            mark_non_module=True,
            symptom="公共问题",
        )
        assert link.module_id is None
        assert link.module_version_id is None
        again = svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=88,
            mark_non_module=True,
            prevention="统一排查",
        )
        assert again.id == link.id
        count = (
            db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.source_type == "FIELD_ISSUE",
                ModuleIssueLink.source_id == 88,
                ModuleIssueLink.module_version_id.is_(None),
            )
            .count()
        )
        assert count == 1


class TestReceivedPurchasePrice:
    def test_uses_order_id_and_receipt_date(self):
        db = _session(with_purchase=True)
        mat = Material(
            tenant_id=1,
            material_code="M-PO",
            material_name="采购物料",
            last_price=Decimal("1"),
            standard_price=0,
        )
        db.add(mat)
        db.flush()
        po = PurchaseOrder(
            tenant_id=1, order_no="PO-1", supplier_id=1, status="RECEIVED"
        )
        db.add(po)
        db.flush()
        db.add(
            PurchaseOrderItem(
                tenant_id=1,
                order_id=po.id,
                item_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                quantity=Decimal("5"),
                unit_price=Decimal("18.50"),
                received_qty=Decimal("5"),
            )
        )
        db.add(
            GoodsReceipt(
                tenant_id=1,
                receipt_no="GR-1",
                order_id=po.id,
                supplier_id=1,
                receipt_date=date(2026, 3, 15),
                status="COMPLETED",
            )
        )
        mod, ver = _draft(db, "采购价模块")
        db.add(
            AiModuleBomItem(
                tenant_id=1,
                module_version_id=ver.id,
                line_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                quantity=Decimal("2"),
                is_optional=False,
            )
        )
        db.commit()

        snap = ModuleCostService(db, 1).get_version_cost(ver.id)
        assert snap["price_status"] == "OK"
        assert snap["lines"][0]["price_source"] == "RECEIVED_PURCHASE"
        assert snap["lines"][0]["unit_price"] == 18.5
        assert snap["total_amount"] == 37.0


class TestMergeMovesAllocations:
    def test_verified_rework_cost_survives_merge(self):
        db = _session()
        mod, ver = _draft(db, "费用迁移模块")
        ver.status = "RECOMMENDED"
        db.commit()
        svc = ModuleIssueLinkService(db, 1)
        field = svc.link_source(
            source_type="FIELD_ISSUE",
            source_id=3001,
            module_id=mod.id,
            module_version_id=ver.id,
            severity="HIGH",
            symptom="漏气",
        )
        svc.allocate_cost(
            issue_link_id=field.id,
            cost_source_type="PROJECT_COST",
            cost_source_id=7,
            canonical_cost_key="REWORK:3001",
            ratio=Decimal("1"),
            amount=Decimal("800"),
        )
        svc.verify_lesson(
            module_id=mod.id, link_id=field.id, actor_id=11, sync_pitfall=False
        )

        merged = svc.merge_field_to_ecn(field_issue_id=3001, ecn_id=4002)
        assert merged.status == "VERIFIED"
        moved = (
            db.query(ModuleCostAllocation)
            .filter(ModuleCostAllocation.issue_link_id == merged.id)
            .all()
        )
        assert len(moved) == 1
        assert moved[0].canonical_cost_key == "REWORK:3001"
        leftover = (
            db.query(ModuleCostAllocation)
            .filter(ModuleCostAllocation.issue_link_id == field.id)
            .count()
        )
        assert leftover == 0

        risks = ModuleRiskService(db, 1).get_version_risks(ver.id)
        assert risks["cumulative_rework_scrap_cost"] == 800.0
