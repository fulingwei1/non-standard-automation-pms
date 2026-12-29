# -*- coding: utf-8 -*-
"""标准模块 Phase 2（M2 售前配置器 + M3 复用门禁）：租户隔离、选型、基线、门禁、反哺。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.common.pagination import PaginationParams
from app.models.material import BomHeader, BomItem, Material
from app.models.project import Project
from app.models.standard_module import (
    AiModuleAvlItem,
    AiModuleBomItem,
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
    ModuleCostAllocation,
    ModuleIssueLink,
    ModuleReuseGateSetting,
    ModuleReuseOverrideRequest,
    ModuleSelectionBaseline,
    ModuleUsage,
    ModuleUsageHistoryItem,
    PUBLISHED_VERSION_STATUS,
    REUSE_MODES,
)
from app.services.standard_module.configurator_service import PresaleConfiguratorService
from app.services.standard_module.feedback_service import ModuleFeedbackService
from app.services.standard_module.reuse_gate_service import ReuseGateService


def _session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _disable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    for table in (
        Project.__table__,
        BomHeader.__table__,
        BomItem.__table__,
        Material.__table__,
        AiStandardModule.__table__,
        AiModuleVersion.__table__,
        AiModuleBomItem.__table__,
        AiModuleAvlItem.__table__,
        AiModuleCandidate.__table__,
        ModuleUsage.__table__,
        ModuleUsageHistoryItem.__table__,
        ModuleIssueLink.__table__,
        ModuleCostAllocation.__table__,
        ModuleSelectionBaseline.__table__,
        ModuleReuseGateSetting.__table__,
        ModuleReuseOverrideRequest.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _pagination(page: int = 1, page_size: int = 20) -> PaginationParams:
    offset = (page - 1) * page_size
    return PaginationParams(
        page=page, page_size=page_size, offset=offset, limit=page_size
    )


def _module_with_version(
    db,
    *,
    tenant_id: int,
    module_name: str,
    version_status: str,
    version_payload: dict | None = None,
    module_extra: dict | None = None,
) -> tuple[AiStandardModule, AiModuleVersion]:
    version_payload = version_payload or {}
    mod_kwargs = {
        "tenant_id": tenant_id,
        "module_name": module_name,
        "category": "机械",
        "source_count": 1,
    }
    if module_extra:
        mod_kwargs.update(module_extra)
    mod = AiStandardModule(**mod_kwargs)
    db.add(mod)
    db.flush()
    ver = AiModuleVersion(
        tenant_id=tenant_id,
        module_id=mod.id,
        version="v1.0",
        status=version_status,
        interface_spec_json=version_payload.get("interface_spec_json"),
        parameters_json=version_payload.get("parameters_json"),
        labor_json=version_payload.get("labor_json")
        or {"机械设计": {"first_design_hours": 8, "reuse_hours": 2}},
        conditions_json=version_payload.get("conditions_json"),
    )
    db.add(ver)
    db.flush()
    if version_status == PUBLISHED_VERSION_STATUS:
        mod.current_version_id = ver.id
    db.commit()
    db.refresh(mod)
    db.refresh(ver)
    return mod, ver


def _priced_module(db, tenant_id: int, name: str, unit_price: Decimal) -> tuple:
    mat = Material(
        tenant_id=tenant_id,
        material_code=f"M-{name}",
        material_name=f"物料-{name}",
        last_price=unit_price,
        standard_price=unit_price,
    )
    db.add(mat)
    db.flush()
    mod, ver = _module_with_version(
        db,
        tenant_id=tenant_id,
        module_name=name,
        version_status=PUBLISHED_VERSION_STATUS,
        version_payload={},
    )
    db.add(
        AiModuleBomItem(
            tenant_id=tenant_id,
            module_version_id=ver.id,
            line_no=1,
            material_id=mat.id,
            quantity=Decimal("1"),
            is_optional=False,
        )
    )
    db.commit()
    return mod, ver


# ---------------------------------------------------------------------------
# 1. 租户隔离
# ---------------------------------------------------------------------------


class TestPhase2TenantIsolation:
    def test_search_published_modules_tenant_scoped(self):
        db = _session()
        _module_with_version(
            db,
            tenant_id=1,
            module_name="租户A-已发布",
            version_status=PUBLISHED_VERSION_STATUS,
        )
        _module_with_version(
            db,
            tenant_id=2,
            module_name="租户B-已发布",
            version_status=PUBLISHED_VERSION_STATUS,
        )
        svc_a = PresaleConfiguratorService(db, tenant_id=1)
        names_a = {
            i["module_name"]
            for i in svc_a.search_published_modules(pagination=_pagination())["items"]
        }
        assert names_a == {"租户A-已发布"}

        svc_b = PresaleConfiguratorService(db, tenant_id=2)
        names_b = {
            i["module_name"]
            for i in svc_b.search_published_modules(pagination=_pagination())["items"]
        }
        assert names_b == {"租户B-已发布"}

    def test_list_selections_tenant_scoped(self):
        db = _session()
        flow_id = 100
        db.add(
            ModuleUsage(
                tenant_id=1,
                flow_id=flow_id,
                station_code="ST01",
                decision="CUSTOM_NEW",
                status="ACTIVE",
            )
        )
        db.add(
            ModuleUsage(
                tenant_id=2,
                flow_id=flow_id,
                station_code="ST02",
                decision="CUSTOM_NEW",
                status="ACTIVE",
            )
        )
        db.commit()

        items = PresaleConfiguratorService(db, tenant_id=1).list_selections(flow_id)[
            "items"
        ]
        assert len(items) == 1
        assert items[0]["station_code"] == "ST01"


# ---------------------------------------------------------------------------
# 2. 仅检索已发布版本
# ---------------------------------------------------------------------------


class TestSearchPublishedOnly:
    def test_draft_not_returned_recommended_returned(self):
        db = _session()
        _module_with_version(
            db,
            tenant_id=1,
            module_name="仅草稿模块",
            version_status="DRAFT",
        )
        _module_with_version(
            db,
            tenant_id=1,
            module_name="已推荐模块",
            version_status=PUBLISHED_VERSION_STATUS,
        )
        names = {
            i["module_name"]
            for i in PresaleConfiguratorService(db, 1).search_published_modules(
                pagination=_pagination()
            )["items"]
        }
        assert "已推荐模块" in names
        assert "仅草稿模块" not in names
        assert PUBLISHED_VERSION_STATUS == "RECOMMENDED"


# ---------------------------------------------------------------------------
# 3. FULL_REUSE + 成本快照 + 高风险确认
# ---------------------------------------------------------------------------


class TestFullReuseSelection:
    def test_full_reuse_creates_cost_snapshot(self):
        db = _session()
        mod, ver = _priced_module(db, 1, "复用模块", Decimal("200"))
        flow_id = 501
        out = PresaleConfiguratorService(db, 1).upsert_selection(
            flow_id,
            {
                "station_code": "S1",
                "decision": "FULL_REUSE",
                "module_id": mod.id,
                "module_version_id": ver.id,
                "quantity": 2,
            },
            1,
        )
        snap = out["snapshot_json"]
        assert snap is not None
        assert snap["ref_cost"] == 200.0
        assert snap["price_status"] == "OK"
        assert out["decision"] == "FULL_REUSE"

    def test_high_risk_requires_risk_ack(self):
        db = _session()
        mod, ver = _priced_module(db, 1, "高风险模块", Decimal("50"))
        db.add(
            ModuleIssueLink(
                tenant_id=1,
                source_type="FIELD_ISSUE",
                source_id=9001,
                module_id=mod.id,
                module_version_id=ver.id,
                severity="HIGH",
                status="VERIFIED",
                symptom="振动超标",
            )
        )
        db.commit()
        svc = PresaleConfiguratorService(db, 1)
        with pytest.raises(HTTPException) as exc:
            svc.upsert_selection(
                502,
                {
                    "station_code": "S-HR",
                    "decision": "FULL_REUSE",
                    "module_id": mod.id,
                    "module_version_id": ver.id,
                },
                1,
            )
        assert exc.value.status_code == 400
        detail = exc.value.detail
        if isinstance(detail, dict):
            assert detail.get("error_code") == "RISK_ACK_REQUIRED"
        else:
            assert "风险" in str(detail)

        ok = svc.upsert_selection(
            502,
            {
                "station_code": "S-HR",
                "decision": "FULL_REUSE",
                "module_id": mod.id,
                "module_version_id": ver.id,
                "risk_ack_json": {"acknowledged": True, "by": 1},
            },
            1,
        )
        assert ok["risk_ack_json"]["acknowledged"] is True


# ---------------------------------------------------------------------------
# 4. 双指标复用率
# ---------------------------------------------------------------------------


class TestReuseRateDualMetrics:
    def test_station_and_amount_rates_mixed_decisions(self):
        db = _session()
        mod, ver = _priced_module(db, 1, "复用半额", Decimal("100"))
        flow_id = 600
        svc = PresaleConfiguratorService(db, 1)
        svc.upsert_selection(
            flow_id,
            {
                "station_code": "A",
                "decision": "FULL_REUSE",
                "module_id": mod.id,
                "module_version_id": ver.id,
                "quantity": 1,
            },
            1,
        )
        usage_svc_row = ModuleUsage(
            tenant_id=1,
            flow_id=flow_id,
            station_code="B",
            decision="CUSTOM_NEW",
            quantity=Decimal("1"),
            snapshot_json={"ref_cost": 100, "price_status": "OK", "lead_days": 0},
            status="ACTIVE",
        )
        db.add(usage_svc_row)
        db.commit()

        summary = svc.flow_summary(flow_id)
        assert summary["station_count"] == 2
        assert float(summary["reuse_rate_station"]) == 50.0
        assert float(summary["reuse_rate_amount"]) == 50.0
        assert summary["custom_new_count"] == 1


# ---------------------------------------------------------------------------
# 5. 冻结基线 & 立项带入
# ---------------------------------------------------------------------------


class TestBaselineFreezeAndApply:
    def _flow_with_two_stations(self, db):
        mod, ver = _priced_module(db, 1, "基线模块", Decimal("10"))
        flow_id = 700
        svc = PresaleConfiguratorService(db, 1)
        svc.upsert_selection(
            flow_id,
            {
                "station_code": "X1",
                "decision": "FULL_REUSE",
                "module_id": mod.id,
                "module_version_id": ver.id,
            },
            1,
        )
        db.add(
            ModuleUsage(
                tenant_id=1,
                flow_id=flow_id,
                station_code="X2",
                decision="CUSTOM_NEW",
                snapshot_json={"ref_cost": 10, "price_status": "OK"},
                status="ACTIVE",
            )
        )
        db.commit()
        return flow_id, svc

    def test_freeze_blocks_further_selection_updates(self):
        db = _session()
        flow_id, svc = self._flow_with_two_stations(db)
        frozen = svc.freeze_baseline(flow_id, actor_id=9)
        assert frozen["station_count"] == 2
        assert svc.has_active_baseline(flow_id)

        with pytest.raises(HTTPException) as exc:
            svc.upsert_selection(
                flow_id,
                {"station_code": "X3", "decision": "CUSTOM_NEW"},
                1,
            )
        assert "冻结" in exc.value.detail

        baseline = (
            db.query(ModuleSelectionBaseline)
            .filter(
                ModuleSelectionBaseline.flow_id == flow_id,
                ModuleSelectionBaseline.status == "ACTIVE",
            )
            .one()
        )
        assert baseline.frozen_by == 9
        frozen_rows = (
            db.query(ModuleUsage)
            .filter(ModuleUsage.flow_id == flow_id, ModuleUsage.status == "BASELINE_FROZEN")
            .count()
        )
        assert frozen_rows == 2

    def test_apply_baseline_to_project_copies_usages(self):
        db = _session()
        flow_id, svc = self._flow_with_two_stations(db)
        svc.freeze_baseline(flow_id, actor_id=1)
        project = Project(
            tenant_id=1,
            project_code="PJ-BL-001",
            project_name="基线带入",
            stage="S1",
            status="ST10",
            health="H1",
        )
        db.add(project)
        db.commit()

        result = svc.apply_baseline_to_project(flow_id, project.id, actor_id=1)
        assert result["applied"] is True
        assert result["copied_usages"] == 2

        project_rows = (
            db.query(ModuleUsage)
            .filter(
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id == project.id,
                ModuleUsage.status == "ACTIVE",
            )
            .all()
        )
        assert len(project_rows) == 2
        codes = {r.station_code for r in project_rows}
        assert codes == {"X1", "X2"}


# ---------------------------------------------------------------------------
# 6–8. 复用门禁
# ---------------------------------------------------------------------------


class TestReuseGate:
    def _project_with_low_reuse(self, db, tenant_id: int = 1) -> int:
        project = Project(
            tenant_id=tenant_id,
            project_code="PJ-GATE-01",
            project_name="门禁项目",
            stage="S3",
            status="ST20",
            health="H1",
        )
        db.add(project)
        db.flush()
        mod, ver = _priced_module(db, tenant_id, "门禁用", Decimal("100"))
        db.add(
            ModuleUsage(
                tenant_id=tenant_id,
                project_id=project.id,
                station_code="G1",
                module_id=mod.id,
                module_version_id=ver.id,
                decision="FULL_REUSE",
                quantity=Decimal("1"),
                snapshot_json={"ref_cost": 100, "price_status": "OK"},
                status="ACTIVE",
            )
        )
        db.add(
            ModuleUsage(
                tenant_id=tenant_id,
                project_id=project.id,
                station_code="G2",
                decision="CUSTOM_NEW",
                quantity=Decimal("1"),
                snapshot_json={"ref_cost": 300, "price_status": "OK"},
                status="ACTIVE",
            )
        )
        db.commit()
        return project.id

    def test_gate_disabled_release_always_allowed(self):
        db = _session()
        project_id = self._project_with_low_reuse(db)
        gate = ReuseGateService(db, 1)
        gate.update_settings({"enabled": False})
        gate.assert_release_allowed(project_id)

    def test_gate_enabled_low_rate_blocked_until_override(self):
        db = _session()
        project_id = self._project_with_low_reuse(db)
        gate = ReuseGateService(db, 1)
        gate.update_settings(
            {
                "enabled": True,
                "station_threshold_pct": 60,
                "amount_threshold_pct": 60,
                "require_reason_for_custom_new": False,
            }
        )
        with pytest.raises(HTTPException) as exc:
            gate.assert_release_allowed(project_id)
        detail = exc.value.detail
        assert isinstance(detail, dict)
        assert detail.get("error_code") == "REUSE_GATE_BLOCKED"

        db.add(
            ModuleReuseOverrideRequest(
                tenant_id=1,
                project_id=project_id,
                status="APPROVED",
                technical_reason="产线节拍特殊，经总工核准放行测试数据足够长",
            )
        )
        db.commit()
        gate.assert_release_allowed(project_id)

    def test_custom_new_blocks_when_gate_enabled_until_override(self):
        db = _session()
        project = Project(
            tenant_id=1,
            project_code="PJ-CUSTOM",
            project_name="全新定制",
            stage="S2",
            status="ST10",
            health="H1",
        )
        db.add(project)
        db.flush()
        mod, ver = _priced_module(db, 1, "全复用", Decimal("50"))
        db.add(
            ModuleUsage(
                tenant_id=1,
                project_id=project.id,
                station_code="C1",
                module_id=mod.id,
                module_version_id=ver.id,
                decision="FULL_REUSE",
                quantity=Decimal("1"),
                snapshot_json={"ref_cost": 50, "price_status": "OK"},
                status="ACTIVE",
            )
        )
        db.add(
            ModuleUsage(
                tenant_id=1,
                project_id=project.id,
                station_code="C2",
                decision="CUSTOM_NEW",
                nonreuse_reason="客户指定结构无法复用",
                quantity=Decimal("1"),
                snapshot_json={"ref_cost": 1, "price_status": "OK"},
                status="ACTIVE",
            )
        )
        db.commit()

        gate = ReuseGateService(db, 1)
        gate.update_settings(
            {
                "enabled": True,
                "station_threshold_pct": 40,
                "amount_threshold_pct": 40,
                "require_reason_for_custom_new": True,
            }
        )
        view = gate.get_project_gate(project.id)
        assert view["blocked"] is True

        with pytest.raises(HTTPException) as blocked:
            gate.assert_release_allowed(project.id)
        assert blocked.value.detail["error_code"] == "REUSE_GATE_BLOCKED"

        db.add(
            ModuleReuseOverrideRequest(
                tenant_id=1,
                project_id=project.id,
                status="APPROVED",
                technical_reason="全新工位无对标模块，审批放行说明超过十字",
            )
        )
        db.commit()
        assert gate.get_project_gate(project.id)["blocked"] is False
        gate.assert_release_allowed(project.id)


# ---------------------------------------------------------------------------
# 9. 终验反哺候选
# ---------------------------------------------------------------------------


class TestFeedbackCandidate:
    def test_custom_new_feedback_creates_candidate_duplicate_rejected(self):
        db = _session()
        project = Project(
            tenant_id=1,
            project_code="PJ-FB",
            project_name="反哺项目",
            stage="S9",
            status="ST20",
            health="H1",
        )
        db.add(project)
        db.flush()
        usage = ModuleUsage(
            tenant_id=1,
            project_id=project.id,
            station_code="FB1",
            decision="CUSTOM_NEW",
            nonreuse_reason="现场改型",
            snapshot_json={"ref_cost": 88, "module_name": "反哺模块"},
            status="ACTIVE",
        )
        db.add(usage)
        db.commit()

        fb = ModuleFeedbackService(db, 1)
        with patch.object(fb, "_assert_shipment_or_final_passed", return_value=None):
            out = fb.feedback_to_candidate_pool(usage.id, actor_id=7)
        assert out["candidate_id"] > 0
        cand = db.query(AiModuleCandidate).filter_by(id=out["candidate_id"]).one()
        assert cand.job_id == f"feedback-usage-{usage.id}"
        assert cand.status == "PENDING"
        db.refresh(usage)
        assert usage.candidate_for_library is True

        with patch.object(fb, "_assert_shipment_or_final_passed", return_value=None):
            with pytest.raises(HTTPException) as dup:
                fb.feedback_to_candidate_pool(usage.id, actor_id=7)
        detail = dup.value.detail
        assert isinstance(detail, dict)
        assert detail.get("error_code") == "CANDIDATE_DUPLICATE"


# ---------------------------------------------------------------------------
# 10. RBAC / 常量
# ---------------------------------------------------------------------------


class TestReuseModesConstants:
    def test_reuse_modes_contains_expected_values(self):
        assert set(REUSE_MODES) == {"FULL_REUSE", "PARAM_TWEAK", "CUSTOM_NEW"}
        assert "FULL_REUSE" in REUSE_MODES
        assert "PARAM_TWEAK" in REUSE_MODES
        assert "CUSTOM_NEW" in REUSE_MODES