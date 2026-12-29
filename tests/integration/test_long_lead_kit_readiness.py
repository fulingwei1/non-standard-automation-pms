# -*- coding: utf-8 -*-
"""长交期锁货 / 齐套就绪 / 处置闭环集成测试。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.long_lead_kit import (
    LongLeadBottleneckItem,
    LongLeadEarlyLock,
    LongLeadKitConfig,
)
from app.models.material import BomHeader, BomItem, Material
from app.models.project.financial import ProjectCost
from app.models.tenant import Tenant
from app.services.long_lead_kit.disposition import (
    create_disposition,
    decide_disposition,
    resolve_alternative_material,
)
from app.services.long_lead_kit.early_lock import create_early_lock, list_early_locks
from app.services.long_lead_kit.engine import (
    determine_countdown_alert,
    is_long_lead_material,
    summarize_station_readiness,
)
from app.services.long_lead_kit.service import LongLeadKitService

pytestmark = pytest.mark.integration


def _ensure_material(db: Session, code: str, lead_days: int, tenant_id: int) -> Material:
    mat = (
        db.query(Material)
        .filter(Material.material_code == code, Material.tenant_id == tenant_id)
        .first()
    )
    if mat:
        mat.lead_time_days = lead_days
        db.commit()
        return mat
    mat = Material(
        tenant_id=tenant_id,
        material_code=code,
        material_name=f"Test {code}",
        lead_time_days=lead_days,
        current_stock=0,
        is_active=True,
    )
    db.add(mat)
    db.commit()
    db.refresh(mat)
    return mat


def _other_tenant(db: Session, code: str) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.tenant_code == code).first()
    if tenant:
        return tenant
    tenant = Tenant(tenant_code=code, tenant_name=f"Tenant {code}")
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


class TestLongLeadIdentification:
    def test_threshold_30_days(self):
        assert is_long_lead_material(30) is True
        assert is_long_lead_material(29) is False


class TestCountdownAlerts:
    def test_t14_and_t7_windows(self):
        start = date.today() + timedelta(days=10)
        assert (
            determine_countdown_alert(
                start_date=start, today=date.today(), is_kitted=False
            )
            == "T14"
        )
        start7 = date.today() + timedelta(days=5)
        assert (
            determine_countdown_alert(
                start_date=start7, today=date.today(), is_kitted=False
            )
            == "T7"
        )


class TestStationReadinessCalc:
    def test_dual_dimension_metrics(self):
        start = date.today() + timedelta(days=7)
        rows = [
            {
                "is_kitted": False,
                "is_critical": True,
                "is_long_lead": True,
                "eta": start + timedelta(days=3),
                "traffic_light": "RED",
            },
            {
                "is_kitted": True,
                "is_critical": False,
                "is_long_lead": False,
                "eta": None,
                "traffic_light": "GREEN",
            },
        ]
        summary = summarize_station_readiness(rows, start_date=start)
        assert summary["physical_kit_rate"] == 0.5
        assert summary["critical_kit_rate"] == 0.0
        assert summary["stop_line_delay_days"] == 3


class TestEarlyLockAndTenantIsolation:
    def test_create_and_isolate(self, db_session: Session, mock_project):
        tenant_a_id = mock_project.tenant_id
        tenant_b_id = _other_tenant(db_session, "LLK-TENANT-B").id
        mat = _ensure_material(
            db_session, f"LLK-PLC-{mock_project.id}", 45, tenant_a_id
        )

        lock = create_early_lock(
            db_session,
            project_id=mock_project.id,
            material_id=mat.id,
            quantity=2,
            workstation_code="WS-LOAD",
            target_date=date.today() + timedelta(days=40),
            lock_status="LOCKED",
            tenant_id=tenant_a_id,
            user_id=1,
        )
        assert lock.lock_status in ("LOCKED", "PENDING", "ORDERED")
        assert lock.lock_no.startswith("EL")

        a_rows = list_early_locks(
            db_session, tenant_id=tenant_a_id, project_id=mock_project.id
        )
        assert any(r.id == lock.id for r in a_rows)

        b_rows = list_early_locks(
            db_session, tenant_id=tenant_b_id, project_id=mock_project.id
        )
        assert all(r.id != lock.id for r in b_rows)


class TestDispositionExpediteCost:
    def test_expedite_approve_writes_eta_and_cost(
        self, db_session: Session, mock_project
    ):
        tenant_a_id = mock_project.tenant_id
        mat = _ensure_material(
            db_session, f"LLK-CAM-{mock_project.id}", 60, tenant_a_id
        )

        bn = LongLeadBottleneckItem(
            tenant_id=tenant_a_id,
            project_id=mock_project.id,
            material_id=mat.id,
            material_code=mat.material_code,
            material_name=mat.material_name,
            traffic_light="RED",
            required_qty=1,
            available_qty=0,
            in_transit_qty=0,
            shortage_qty=1,
            eta=date.today() + timedelta(days=30),
            required_date=date.today() + timedelta(days=7),
            delay_days=23,
            status="OPEN",
        )
        db_session.add(bn)
        db_session.commit()
        db_session.refresh(bn)

        new_eta = date.today() + timedelta(days=5)
        disp = create_disposition(
            db_session,
            disposition_type="EXPEDITE",
            project_id=mock_project.id,
            material_id=mat.id,
            bottleneck_item_id=bn.id,
            expedite_method="空运",
            expedite_fee=2800.50,
            new_eta=new_eta,
            reason="红灯缺料加急",
            user_id=1,
            tenant_id=tenant_a_id,
        )
        assert disp.status == "PENDING"

        decided = decide_disposition(
            db_session,
            disp.id,
            approve=True,
            comment="同意空运",
            user_id=2,
            tenant_id=tenant_a_id,
        )
        assert decided.status == "APPLIED"
        db_session.refresh(bn)
        assert bn.eta == new_eta
        assert decided.project_cost_id is not None
        cost = (
            db_session.query(ProjectCost)
            .filter(ProjectCost.id == decided.project_cost_id)
            .first()
        )
        assert cost is not None
        assert float(cost.amount) == 2800.50
        assert cost.source_type == "LONG_LEAD_EXPEDITE"


class TestKitReadinessEvaluate:
    def test_evaluate_with_iso_eta_does_not_crash(
        self, db_session: Session, mock_project
    ):
        mat = _ensure_material(
            db_session, f"LLK-ETA-{mock_project.id}", 45, mock_project.tenant_id
        )
        bom = BomHeader(
            tenant_id=mock_project.tenant_id,
            bom_no=f"BOM-ETA-{mock_project.id}",
            bom_name="ETA 齐套BOM",
            project_id=mock_project.id,
            is_latest=True,
            status="RELEASED",
        )
        db_session.add(bom)
        db_session.flush()
        eta = date.today() + timedelta(days=10)
        db_session.add(
            BomItem(
                tenant_id=mock_project.tenant_id,
                bom_id=bom.id,
                item_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                quantity=1,
                expected_arrival_date=eta,
                required_date=date.today() + timedelta(days=7),
            )
        )
        db_session.commit()

        svc = LongLeadKitService(db_session, tenant_id=mock_project.tenant_id)
        result = svc.kit_readiness(
            mock_project.id, tenant_id=mock_project.tenant_id
        )
        assert result["machine_readiness"]["latest_kit_date"] == eta.isoformat()
        assert result["physical_kit_rate"] == 0.0


class TestDispositionSubstitute:
    def test_resolve_and_apply_updates_bom(self, db_session: Session, mock_project):
        origin = Material(
            tenant_id=mock_project.tenant_id,
            material_code=f"LLK-ORG-{mock_project.id}",
            material_name="进口视觉相机",
            lead_time_days=60,
            current_stock=0,
            is_active=True,
        )
        alt = Material(
            tenant_id=mock_project.tenant_id,
            material_code=f"LLK-ALT-{mock_project.id}",
            material_name="国产替代相机",
            specification="2D-5MP",
            lead_time_days=14,
            current_stock=0,
            is_active=True,
        )
        db_session.add_all([origin, alt])
        db_session.flush()

        bom = BomHeader(
            tenant_id=mock_project.tenant_id,
            bom_no=f"BOM-LLK-{mock_project.id}",
            bom_name="齐套测试BOM",
            project_id=mock_project.id,
            status="DRAFT",
        )
        db_session.add(bom)
        db_session.flush()
        bom_item = BomItem(
            tenant_id=mock_project.tenant_id,
            bom_id=bom.id,
            item_no=1,
            material_id=origin.id,
            material_code=origin.material_code,
            material_name=origin.material_name,
            quantity=1,
        )
        db_session.add(bom_item)
        db_session.commit()
        db_session.refresh(bom_item)
        db_session.refresh(alt)

        resolved = resolve_alternative_material(
            db_session,
            material_code=alt.material_code,
            tenant_id=mock_project.tenant_id,
        )
        assert resolved is not None
        assert resolved.id == alt.id

        with pytest.raises(HTTPException) as exc:
            create_disposition(
                db_session,
                disposition_type="SUBSTITUTE",
                project_id=mock_project.id,
                material_id=origin.id,
                alternative_material_name="不存在的品牌型号",
                tenant_id=mock_project.tenant_id,
            )
        assert exc.value.status_code == 400

        disp = create_disposition(
            db_session,
            disposition_type="SUBSTITUTE",
            project_id=mock_project.id,
            material_id=origin.id,
            bom_item_id=bom_item.id,
            alternative_material_name="国产替代相机",
            tech_impact="接口兼容",
            tenant_id=mock_project.tenant_id,
        )
        assert disp.alternative_material_id == alt.id

        decided = decide_disposition(
            db_session,
            disp.id,
            approve=True,
            comment="同意替代",
            tenant_id=mock_project.tenant_id,
        )
        assert decided.status == "APPLIED"
        db_session.refresh(bom_item)
        assert bom_item.material_id == alt.id
        assert bom_item.material_code == alt.material_code


class TestConfigDefaults:
    def test_service_config_defaults(self, db_session: Session):
        # 使用 tenant_id=None，避免虚构租户触发 FK
        svc = LongLeadKitService(db_session, tenant_id=None)
        db_session.query(LongLeadKitConfig).filter(
            LongLeadKitConfig.tenant_id.is_(None)
        ).delete()
        db_session.commit()
        config = svc.get_or_create_config(None)
        assert config.lead_time_threshold_days == 30
        assert config.t14_warning_days == 14
        assert config.t7_critical_days == 7
