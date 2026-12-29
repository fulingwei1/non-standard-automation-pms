# -*- coding: utf-8 -*-
"""长交期锁货 / 齐套就绪 / 处置闭环集成测试。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.long_lead_kit import (
    LongLeadBottleneckItem,
    LongLeadDisposition,
    LongLeadEarlyLock,
    LongLeadKitConfig,
)
from app.models.material import Material
from app.models.project import Project
from app.models.project.financial import ProjectCost
from app.services.long_lead_kit.disposition import create_disposition, decide_disposition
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


def _ensure_project(db: Session, code: str, tenant_id: int) -> Project:
    proj = (
        db.query(Project)
        .filter(Project.project_code == code, Project.tenant_id == tenant_id)
        .first()
    )
    if proj:
        return proj
    # Minimal fields — rely on factories/fixtures when available
    kwargs = {
        "project_code": code,
        "project_name": f"Project {code}",
        "tenant_id": tenant_id,
        "status": "ACTIVE",
    }
    # Some DBs require customer_id / stage — try soft create
    try:
        proj = Project(**kwargs)
        db.add(proj)
        db.commit()
        db.refresh(proj)
        return proj
    except Exception:
        db.rollback()
        pytest.skip("Project fixture schema not available for minimal create")


@pytest.fixture
def tenant_a_id():
    return 91001


@pytest.fixture
def tenant_b_id():
    return 91002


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
    def test_create_and_isolate(self, db_session: Session, tenant_a_id, tenant_b_id):
        try:
            mat = _ensure_material(db_session, "LLK-PLC-001", 45, tenant_a_id)
            proj = _ensure_project(db_session, "PJLLK001", tenant_a_id)
        except Exception as exc:
            pytest.skip(f"fixture setup skipped: {exc}")

        lock = create_early_lock(
            db_session,
            project_id=proj.id,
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

        a_rows = list_early_locks(db_session, tenant_id=tenant_a_id, project_id=proj.id)
        assert any(r.id == lock.id for r in a_rows)

        b_rows = list_early_locks(db_session, tenant_id=tenant_b_id, project_id=proj.id)
        assert all(r.id != lock.id for r in b_rows)


class TestDispositionExpediteCost:
    def test_expedite_approve_writes_eta_and_cost(
        self, db_session: Session, tenant_a_id
    ):
        try:
            mat = _ensure_material(db_session, "LLK-CAM-001", 60, tenant_a_id)
            proj = _ensure_project(db_session, "PJLLK002", tenant_a_id)
        except Exception as exc:
            pytest.skip(f"fixture setup skipped: {exc}")

        bn = LongLeadBottleneckItem(
            tenant_id=tenant_a_id,
            project_id=proj.id,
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
            project_id=proj.id,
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
