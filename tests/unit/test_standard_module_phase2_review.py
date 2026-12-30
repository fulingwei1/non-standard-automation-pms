# -*- coding: utf-8 -*-
"""Phase 2 评审回归：门禁快照、BOM 特批范围、基线幂等、检索分页、终验反哺。"""

from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models.acceptance import AcceptanceOrder
from app.models.project import Project
from app.models.standard_module import ModuleReuseOverrideRequest, ModuleUsage
from app.services.standard_module.configurator_service import PresaleConfiguratorService
from app.services.standard_module.feedback_service import ModuleFeedbackService
from app.services.standard_module.reuse_gate_service import ReuseGateService
from tests.unit.test_standard_module_phase2 import (
    _module_with_version,
    _pagination,
    _priced_module,
    _session,
)
from app.models.standard_module import PUBLISHED_VERSION_STATUS


def _session_with_acceptance():
    db = _session()
    AcceptanceOrder.__table__.create(bind=db.get_bind(), checkfirst=True)
    return db


def test_submit_override_serializes_decimal_metrics():
    db = _session()
    project = Project(
        tenant_id=1,
        project_code="PJ-OV-JSON",
        project_name="特批快照",
        stage="S2",
        status="ST10",
        health="H1",
    )
    db.add(project)
    db.flush()
    db.add(
        ModuleUsage(
            tenant_id=1,
            project_id=project.id,
            station_code="S1",
            decision="CUSTOM_NEW",
            quantity=Decimal("1"),
            snapshot_json={"ref_cost": 12.5, "price_status": "OK"},
            status="ACTIVE",
        )
    )
    db.commit()

    gate = ReuseGateService(db, 1)
    out = gate.submit_override(
        project.id,
        technical_reason="客户指定结构无法复用现有模块，申请放行",
        actor_id=1,
    )
    row = db.query(ModuleReuseOverrideRequest).filter_by(id=out["id"]).one()
    snapshot = row.gate_snapshot_json
    assert isinstance(snapshot["metrics"]["reuse_rate_station"], float)
    assert isinstance(snapshot["metrics"]["total_cost"], float)


def test_bom_specific_override_does_not_release_other_bom():
    db = _session()
    project_id = _low_reuse_project(db)
    gate = ReuseGateService(db, 1)
    gate.update_settings(
        {
            "enabled": True,
            "station_threshold_pct": 60,
            "amount_threshold_pct": 60,
            "require_reason_for_custom_new": False,
        }
    )
    db.add(
        ModuleReuseOverrideRequest(
            tenant_id=1,
            project_id=project_id,
            bom_id=11,
            status="APPROVED",
            technical_reason="仅针对 BOM 11 的特批放行说明足够长",
        )
    )
    db.commit()

    gate.assert_release_allowed(project_id, bom_id=11)
    with pytest.raises(HTTPException) as exc:
        gate.assert_release_allowed(project_id, bom_id=22)
    assert exc.value.detail["error_code"] == "REUSE_GATE_BLOCKED"
    assert gate.evaluate(project_id, bom_id=22)["blocked"] is True


def test_apply_baseline_is_idempotent_per_project():
    db = _session()
    mod, ver = _priced_module(db, 1, "幂等模块", Decimal("10"))
    flow_id = 801
    svc = PresaleConfiguratorService(db, 1)
    svc.upsert_selection(
        flow_id,
        {
            "station_code": "Y1",
            "decision": "FULL_REUSE",
            "module_id": mod.id,
            "module_version_id": ver.id,
        },
        1,
    )
    svc.freeze_baseline(flow_id, actor_id=1)
    project = Project(
        tenant_id=1,
        project_code="PJ-IDEM",
        project_name="幂等带入",
        stage="S1",
        status="ST10",
        health="H1",
    )
    db.add(project)
    db.commit()

    first = svc.apply_baseline_to_project(flow_id, project.id, actor_id=1)
    second = svc.apply_baseline_to_project(flow_id, project.id, actor_id=1)
    assert first["copied_usages"] == 1
    assert second["copied_usages"] == 0
    copied = (
        db.query(ModuleUsage)
        .filter(ModuleUsage.project_id == project.id, ModuleUsage.status != "DELETED")
        .count()
    )
    assert copied == 1
    assert svc.flow_summary(flow_id)["station_count"] == 1


def test_search_pagination_covers_modules_beyond_first_window():
    db = _session()
    for idx in range(6):
        _module_with_version(
            db,
            tenant_id=1,
            module_name=f"分页模块-{idx}",
            version_status=PUBLISHED_VERSION_STATUS,
            version_payload={"conditions_json": {"industry": "新能源" if idx == 5 else "汽车"}},
        )
    svc = PresaleConfiguratorService(db, 1)
    page = svc.search_published_modules(pagination=_pagination(page=3, page_size=2))
    assert page["total"] == 6
    assert len(page["items"]) == 2

    industry_page = svc.search_published_modules(
        industry="新能源", pagination=_pagination(page=1, page_size=2)
    )
    assert industry_page["total"] == 1
    assert industry_page["items"][0]["module_name"] == "分页模块-5"


def test_feedback_requires_passed_shipment_or_final_acceptance():
    db = _session_with_acceptance()
    project = Project(
        tenant_id=1,
        project_code="PJ-FB-ACC",
        project_name="终验反哺",
        stage="S9",
        status="ST20",
        health="H1",
    )
    db.add(project)
    db.flush()
    usage = ModuleUsage(
        tenant_id=1,
        project_id=project.id,
        station_code="FB2",
        decision="PARAM_TWEAK",
        snapshot_json={"module_name": "微调模块"},
        status="ACTIVE",
    )
    db.add(usage)
    db.add(
        AcceptanceOrder(
            tenant_id=1,
            order_no="AO-FAT-FAIL",
            project_id=project.id,
            acceptance_type="FAT",
            status="COMPLETED",
            overall_result="FAILED",
        )
    )
    db.commit()

    fb = ModuleFeedbackService(db, 1)
    with pytest.raises(HTTPException) as blocked:
        fb.feedback_to_candidate_pool(usage.id, actor_id=1)
    assert "出货或终验" in blocked.value.detail

    db.add(
        AcceptanceOrder(
            tenant_id=1,
            order_no="AO-FINAL-PASS",
            project_id=project.id,
            acceptance_type="FINAL",
            status="COMPLETED",
            overall_result="PASSED",
        )
    )
    db.commit()
    out = fb.feedback_to_candidate_pool(usage.id, actor_id=1)
    assert out["candidate_id"] > 0


def _low_reuse_project(db) -> int:
    project = Project(
        tenant_id=1,
        project_code="PJ-BOM-GATE",
        project_name="BOM门禁",
        stage="S2",
        status="ST10",
        health="H1",
    )
    db.add(project)
    db.flush()
    db.add(
        ModuleUsage(
            tenant_id=1,
            project_id=project.id,
            station_code="G1",
            decision="CUSTOM_NEW",
            quantity=Decimal("1"),
            snapshot_json={"ref_cost": 100, "price_status": "OK"},
            status="ACTIVE",
        )
    )
    db.commit()
    return project.id
