# -*- coding: utf-8 -*-
"""IPO 存货账实核查：库龄分段、账实差异、四类异常耗用、导出与租户隔离。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.acceptance import AcceptanceOrder
from app.models.assembly_shipping import ShipmentOrder
from app.models.cross_project_transfer_bridge import CrossProjectTransferOrder
from app.models.inventory_tracking import MaterialStock
from app.models.ipo_inventory_compliance import (
    IpoInventoryAuditFinding,
    IpoInventoryAuditSnapshot,
    IpoStocktakeVariance,
)
from app.models.material import BomHeader, BomItem, Material
from app.models.production.material import MaterialRequisition, MaterialRequisitionItem
from app.models.project import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.schemas.ipo_inventory_compliance import (
    StocktakeVarianceCreate,
    StocktakeVarianceUpdate,
)
from app.services.ipo_inventory_compliance.constants import (
    aging_bucket,
    aging_days,
    impairment_hint,
    money,
)
from app.services.ipo_inventory_compliance.service import IpoInventoryComplianceService


def _tenant(db, suffix: str) -> Tenant:
    row = Tenant(
        tenant_code=f"iic_{suffix}",
        tenant_name=f"IIC Tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _project(db, tenant_id: int, code: str, stage: str = "S5") -> Project:
    row = Project(
        tenant_id=tenant_id,
        project_code=code,
        project_name=f"Project {code}",
        stage=stage,
        status="ST16",
        health="H1",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _material(db, tenant_id: int, code: str) -> Material:
    row = Material(
        tenant_id=tenant_id,
        material_code=code,
        material_name=f"Mat {code}",
        material_type="STANDARD",
        standard_price=Decimal("10.00"),
        current_stock=Decimal("100"),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture
def twin(db_session):
    suffix = uuid4().hex[:8]
    t_a = _tenant(db_session, f"a{suffix}")
    t_b = _tenant(db_session, f"b{suffix}")
    p_a = _project(db_session, t_a.id, f"PJ-A-{suffix}")
    p_b = _project(db_session, t_b.id, f"PJ-B-{suffix}")
    return t_a, t_b, p_a, p_b, suffix


class TestAgingRules:
    def test_aging_buckets_and_impairment(self):
        as_of = date(2026, 12, 30)
        assert aging_bucket(aging_days(as_of - timedelta(days=30), as_of)) == "0_6M"
        assert aging_bucket(aging_days(as_of - timedelta(days=200), as_of)) == "6_12M"
        assert aging_bucket(aging_days(as_of - timedelta(days=400), as_of)) == "1_2Y"
        assert aging_bucket(aging_days(as_of - timedelta(days=800), as_of)) == "OVER_2Y"
        assert impairment_hint(money("1000"), "OVER_2Y") == money("1000.00")
        assert impairment_hint(money("1000"), "1_2Y") == money("300.00")


class TestShippedOverdueScan:
    def test_shipped_overdue_red_flag_and_buckets(self, db_session, twin):
        t_a, _, p_a, _, suffix = twin
        as_of = date(2026, 12, 30)
        ship = ShipmentOrder(
            tenant_id=t_a.id,
            shipment_no=f"SHP-{suffix}-001",
            project_id=p_a.id,
            status="CUSTOMER_SIGNED",
            ship_date=as_of - timedelta(days=200),
            signed_at=datetime.combine(as_of - timedelta(days=200), datetime.min.time()),
            created_by=1,
        )
        db_session.add(ship)
        db_session.commit()

        svc = IpoInventoryComplianceService(db_session, t_a.id)
        snap = svc.run_snapshot(as_of_date=as_of, created_by=1)
        assert snap.overdue_count >= 1

        findings = (
            db_session.query(IpoInventoryAuditFinding)
            .filter(
                IpoInventoryAuditFinding.tenant_id == t_a.id,
                IpoInventoryAuditFinding.snapshot_id == snap.id,
                IpoInventoryAuditFinding.category == "SHIPPED_OVERDUE",
            )
            .all()
        )
        assert findings
        red = [f for f in findings if f.is_red_flag]
        assert red
        assert red[0].aging_bucket == "6_12M"
        assert red[0].aging_days >= 180


class TestStocktakeVariance:
    def test_diff_amount_calculation(self, db_session, twin):
        t_a, _, _, _, _ = twin
        svc = IpoInventoryComplianceService(db_session, t_a.id)
        row = svc.create_stocktake_variance(
            {
                "material_code": "M-VAR-1",
                "material_name": "轴承",
                "book_qty": 10,
                "count_qty": 8,
                "unit_price": 12.5,
                "reason": "盘亏",
            },
            created_by=1,
        )
        assert row.variance_no.startswith("ISV-")
        assert Decimal(str(row.diff_qty)) == Decimal("-2.0000")
        assert money(row.diff_amount) == money("-25.00")

        updated = svc.update_stocktake_variance(
            row.id, {"status": "EXPLAINED", "reason": "计量误差"}
        )
        assert updated.status == "EXPLAINED"
        closed = svc.update_stocktake_variance(row.id, {"status": "CLOSED"})
        assert closed.status == "CLOSED"
        assert closed.closed_at is not None


class TestAbnormalConsumption:
    def test_four_categories_including_post_close(self, db_session, twin):
        t_a, _, p_a, _, suffix = twin
        as_of = date(2026, 12, 30)
        mat = _material(db_session, t_a.id, f"MAT-{suffix}")

        # BOM 标准用量 10
        bom = BomHeader(
            tenant_id=t_a.id,
            project_id=p_a.id,
            bom_no=f"BOM-{suffix}",
            bom_name=f"BOM {suffix}",
            version="A",
            status="APPROVED",
        )
        db_session.add(bom)
        db_session.flush()
        db_session.add(
            BomItem(
                tenant_id=t_a.id,
                bom_id=bom.id,
                item_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                quantity=Decimal("10"),
            )
        )

        # 1) 超 BOM：领 13 (>15%)
        req_over = MaterialRequisition(
            tenant_id=t_a.id,
            requisition_no=f"MR-OVER-{suffix}",
            project_id=p_a.id,
            work_order_id=1,
            applicant_id=1,
            status="ISSUED",
            apply_time=datetime.utcnow(),
        )
        db_session.add(req_over)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                tenant_id=t_a.id,
                requisition_id=req_over.id,
                material_id=mat.id,
                request_qty=Decimal("13"),
                issued_qty=Decimal("13"),
            )
        )

        # 2) 挂账领料：无项目、无工单
        req_orphan = MaterialRequisition(
            tenant_id=t_a.id,
            requisition_no=f"MR-ORPH-{suffix}",
            project_id=None,
            work_order_id=None,
            applicant_id=1,
            status="ISSUED",
            apply_time=datetime.utcnow(),
        )
        db_session.add(req_orphan)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                tenant_id=t_a.id,
                requisition_id=req_orphan.id,
                material_id=mat.id,
                request_qty=Decimal("1"),
                issued_qty=Decimal("1"),
            )
        )

        # 3) 结项后领料：项目进 S9 + 终验通过
        p_closed = _project(db_session, t_a.id, f"PJ-C-{suffix}", stage="S9")
        db_session.add(
            AcceptanceOrder(
                tenant_id=t_a.id,
                order_no=f"ACC-{suffix}",
                project_id=p_closed.id,
                acceptance_type="FINAL",
                status="PASSED",
                overall_result="PASSED",
                is_officially_completed=True,
            )
        )
        req_post = MaterialRequisition(
            tenant_id=t_a.id,
            requisition_no=f"MR-POST-{suffix}",
            project_id=p_closed.id,
            work_order_id=2,
            applicant_id=1,
            status="ISSUED",
            apply_time=datetime.utcnow(),
            exception_type=None,
        )
        db_session.add(req_post)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                tenant_id=t_a.id,
                requisition_id=req_post.id,
                material_id=mat.id,
                request_qty=Decimal("2"),
                issued_qty=Decimal("2"),
            )
        )

        # 4) 跨项目调拨
        p_to = _project(db_session, t_a.id, f"PJ-T-{suffix}")
        db_session.add(
            CrossProjectTransferOrder(
                tenant_id=t_a.id,
                transfer_no=f"CPT-{suffix}",
                idempotency_key=f"idem-{suffix}",
                from_project_id=p_a.id,
                to_project_id=p_to.id,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                batch_number="",
                from_location="A",
                to_location="B",
                quantity=Decimal("3"),
                unit_price=Decimal("10"),
                amount=Decimal("30.00"),
                transfer_reason="紧急挪料",
                status="EXECUTED",
                impact_level="WARN",
                created_by=1,
            )
        )
        db_session.commit()

        svc = IpoInventoryComplianceService(db_session, t_a.id)
        snap = svc.run_snapshot(as_of_date=as_of)
        cats = {
            f.category
            for f in db_session.query(IpoInventoryAuditFinding)
            .filter(
                IpoInventoryAuditFinding.tenant_id == t_a.id,
                IpoInventoryAuditFinding.snapshot_id == snap.id,
            )
            .all()
        }
        assert "OVER_BOM" in cats
        assert "ORPHAN_ISSUE" in cats
        assert "POST_CLOSE_ISSUE" in cats
        assert "CROSS_PROJECT" in cats
        assert snap.consumption_alert_count >= 4


class TestExportAndTenantIsolation:
    def test_csv_export(self, db_session, twin):
        t_a, _, p_a, _, suffix = twin
        db_session.add(
            ShipmentOrder(
                tenant_id=t_a.id,
                shipment_no=f"SHP-EXP-{suffix}",
                project_id=p_a.id,
                status="SHIPPED",
                ship_date=date.today() - timedelta(days=10),
                created_by=1,
            )
        )
        db_session.commit()
        svc = IpoInventoryComplianceService(db_session, t_a.id)
        svc.run_snapshot()
        content, media, filename = svc.export_workpaper(fmt="csv")
        assert "text/csv" in media
        assert filename.endswith(".csv")
        text = content.decode("utf-8")
        assert "category" in text
        assert "SHIPPED_OVERDUE" in text or "is_red_flag" in text

        content_json, media_json, filename_json = svc.export_workpaper(fmt="json")
        assert "json" in media_json
        assert filename_json.endswith(".json")
        assert b"snapshot" in content_json

    def test_tenant_isolation_rejects_cross_tenant(self, db_session, twin):
        t_a, t_b, p_a, _, suffix = twin
        svc_a = IpoInventoryComplianceService(db_session, t_a.id)
        snap = svc_a.run_snapshot()
        var = svc_a.create_stocktake_variance(
            {
                "material_code": f"M-{suffix}",
                "material_name": "隔离测试料",
                "book_qty": 1,
                "count_qty": 0,
                "unit_price": 1,
            }
        )

        svc_b = IpoInventoryComplianceService(db_session, t_b.id)
        with pytest.raises(ValueError):
            svc_b.get_snapshot(snap.id)
        with pytest.raises(ValueError):
            svc_b.update_stocktake_variance(var.id, {"status": "CLOSED"})

        items_b, total_b = svc_b.list_snapshots()
        assert total_b == 0
        assert items_b == []
        vars_b, var_total = svc_b.list_stocktake_variances()
        assert var_total == 0
        assert vars_b == []

        # B 租户不可见 A 的 findings
        findings_b = (
            db_session.query(IpoInventoryAuditFinding)
            .filter(IpoInventoryAuditFinding.tenant_id == t_b.id)
            .count()
        )
        assert findings_b == 0
        assert (
            db_session.query(IpoInventoryAuditSnapshot)
            .filter(
                IpoInventoryAuditSnapshot.tenant_id == t_a.id,
                IpoInventoryAuditSnapshot.id == snap.id,
            )
            .count()
            == 1
        )
        assert (
            db_session.query(IpoStocktakeVariance)
            .filter(
                IpoStocktakeVariance.tenant_id == t_b.id,
                IpoStocktakeVariance.id == var.id,
            )
            .count()
            == 0
        )


class TestForbidSchemas:
    def test_stocktake_create_rejects_extra(self):
        with pytest.raises(ValidationError):
            StocktakeVarianceCreate(
                material_code="M1",
                material_name="轴承",
                unexpected_field="x",
            )

    def test_stocktake_update_rejects_extra(self):
        with pytest.raises(ValidationError):
            StocktakeVarianceUpdate(status="OPEN", hacker=1)


class TestStaleAging:
    def test_stale_stock_detected(self, db_session, twin):
        t_a, _, _, _, suffix = twin
        as_of = date(2026, 12, 30)
        mat = _material(db_session, t_a.id, f"STALE-{suffix}")
        db_session.add(
            MaterialStock(
                tenant_id=t_a.id,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                location="WH-A",
                batch_number="B1",
                quantity=Decimal("5"),
                available_quantity=Decimal("5"),
                reserved_quantity=Decimal("0"),
                unit_price=Decimal("20"),
                total_value=Decimal("100.00"),
                status="NORMAL",
                last_in_date=datetime.combine(
                    as_of - timedelta(days=400), datetime.min.time()
                ),
                last_out_date=datetime.combine(
                    as_of - timedelta(days=400), datetime.min.time()
                ),
            )
        )
        db_session.commit()
        svc = IpoInventoryComplianceService(db_session, t_a.id)
        snap = svc.run_snapshot(as_of_date=as_of)
        stale = (
            db_session.query(IpoInventoryAuditFinding)
            .filter(
                IpoInventoryAuditFinding.tenant_id == t_a.id,
                IpoInventoryAuditFinding.snapshot_id == snap.id,
                IpoInventoryAuditFinding.category == "STALE_STOCK",
            )
            .all()
        )
        assert stale
        assert Decimal(str(snap.stale_ratio)) > 0
