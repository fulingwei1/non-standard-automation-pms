# -*- coding: utf-8 -*-
"""FAT/SAT 点检模块服务层单元测试。"""

import uuid

import pytest

from app.models.fat_sat_checklist import FatSatDefect
from app.models.project import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.schemas.fat_sat_checklist import (
    CustomerSignRequest,
    DefectClose,
    InternalSignRequest,
    ResultUpdate,
    RunCreate,
    TemplateCreate,
    TemplateItemCreate,
)
from app.services.fat_sat_checklist import (
    FatSatDefectService,
    FatSatGateService,
    FatSatReleaseService,
    FatSatRunService,
    FatSatTemplateService,
)


def _tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"fsc_{suffix}",
        tenant_name=f"FAT SAT Tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _project(db, tenant_id: int, code: str) -> Project:
    project = Project(
        tenant_id=tenant_id,
        project_code=code,
        project_name=f"Project {code}",
        stage="S6",
        status="ST20",
        health="H1",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _template_payload(code: str, checklist_type: str = "FAT") -> TemplateCreate:
    return TemplateCreate(
        template_code=code,
        template_name=f"{checklist_type} template {code}",
        checklist_type=checklist_type,
        equipment_type="ICT",
        items=[
            TemplateItemCreate(
                item_code="SAFE-01",
                item_name="急停互锁",
                item_group="SAFETY_INTERLOCK",
                standard_value="触发即停",
                is_blocker=True,
                sort_order=1,
            ),
            TemplateItemCreate(
                item_code="MECH-01",
                item_name="定位精度",
                item_group="MECHANICAL_PRECISION",
                standard_value="±0.05mm",
                is_blocker=False,
                sort_order=2,
            ),
        ],
    )


@pytest.fixture
def tenants(db_session):
    suffix = uuid.uuid4().hex[:8]
    return _tenant(db_session, f"a{suffix}"), _tenant(db_session, f"b{suffix}")


@pytest.fixture
def project_a(db_session, tenants):
    tenant_a, _ = tenants
    return _project(db_session, tenant_a.id, f"PJ-FSC-A-{uuid.uuid4().hex[:6]}")


class TestFatSatChecklistService:
    def test_template_instantiate_and_release_flow(self, db_session, tenants, project_a):
        tenant_a, _ = tenants
        tpl_svc = FatSatTemplateService(db_session, tenant_a.id)
        template = tpl_svc.create_template(
            _template_payload(f"TPL-{uuid.uuid4().hex[:6]}"), created_by=None
        )
        assert len(template.items) == 2
        assert any(i.is_blocker for i in template.items)

        run_svc = FatSatRunService(db_session, tenant_a.id)
        run = run_svc.create_run(
            RunCreate(project_id=project_a.id, template_id=template.id),
            created_by=None,
        )
        assert run.status == "DRAFT"
        assert len(run.results) == 2

        for result in run.results:
            run_svc.update_result(
                result.id,
                ResultUpdate(result_status="PASS", actual_value="OK"),
                checked_by=None,
            )
        run = run_svc.get_run(run.id)
        assert run.status == "PENDING_RELEASE"

        release_svc = FatSatReleaseService(db_session, tenant_a.id)
        release_svc.sign_internal(
            run.id, InternalSignRequest(signature_note="QA ok"), signer_id=None
        )
        release = release_svc.sign_customer(
            run.id,
            CustomerSignRequest(
                customer_signer_name="客户代表A", signature_note="客户确认"
            ),
            actor_id=None,
        )
        assert release.status == "RELEASED"
        assert release.internal_signature_digest
        assert release.customer_signature_digest
        run = run_svc.get_run(run.id)
        assert run.status == "RELEASED"

        with pytest.raises(ValueError, match="不可逆|已完成|已放行"):
            release_svc.sign_internal(
                run.id, InternalSignRequest(signature_note="again"), signer_id=None
            )

        gate = FatSatGateService(db_session, tenant_a.id).check_shipment_gate(
            project_a.id
        )
        assert gate.allowed is True
        assert gate.risk_level == "OK"

    def test_blocker_blocks_release_until_closed(self, db_session, tenants, project_a):
        tenant_a, _ = tenants
        tpl_svc = FatSatTemplateService(db_session, tenant_a.id)
        template = tpl_svc.create_template(
            _template_payload(f"TPL-B-{uuid.uuid4().hex[:6]}"), created_by=None
        )
        run_svc = FatSatRunService(db_session, tenant_a.id)
        run = run_svc.create_run(
            RunCreate(project_id=project_a.id, template_id=template.id), created_by=None
        )
        blocker = next(r for r in run.results if r.is_blocker)
        normal = next(r for r in run.results if not r.is_blocker)

        run_svc.update_result(
            blocker.id,
            ResultUpdate(result_status="FAIL", actual_value="互锁失效"),
            checked_by=None,
        )
        run_svc.update_result(
            normal.id,
            ResultUpdate(result_status="PASS", actual_value="0.03"),
            checked_by=None,
        )
        run = run_svc.get_run(run.id)
        assert run.status == "BLOCKED"
        defects = (
            db_session.query(FatSatDefect)
            .filter(FatSatDefect.run_id == run.id, FatSatDefect.status != "CLOSED")
            .all()
        )
        assert len(defects) == 1
        assert defects[0].is_blocker is True

        release_svc = FatSatReleaseService(db_session, tenant_a.id)
        with pytest.raises(ValueError, match="强制阻塞"):
            release_svc.sign_internal(
                run.id, InternalSignRequest(signature_note="should fail"), signer_id=None
            )

        FatSatDefectService(db_session, tenant_a.id).close_defect(
            defects[0].id,
            DefectClose(recheck_conclusion="已修复互锁", result_status="PASS"),
            rechecked_by=None,
        )
        run = run_svc.get_run(run.id)
        assert run.status == "PENDING_RELEASE"

        release_svc.sign_internal(
            run.id, InternalSignRequest(signature_note="QA ok"), signer_id=None
        )
        release = release_svc.sign_customer(
            run.id,
            CustomerSignRequest(
                customer_signer_name="客户代表B", signature_note="放行"
            ),
            actor_id=None,
        )
        assert release.status == "RELEASED"

    def test_shipment_gate_blocks_without_fat_release(
        self, db_session, tenants, project_a
    ):
        tenant_a, _ = tenants
        gate = FatSatGateService(db_session, tenant_a.id).check_shipment_gate(
            project_a.id
        )
        assert gate.allowed is False
        assert gate.risk_level == "BLOCK"

        final_gate = FatSatGateService(db_session, tenant_a.id).check_final_gate(
            project_a.id
        )
        assert final_gate.allowed is True
        assert final_gate.risk_level == "HIGH"

    def test_tenant_isolation(self, db_session, tenants, project_a):
        tenant_a, tenant_b = tenants
        tpl_a = FatSatTemplateService(db_session, tenant_a.id).create_template(
            _template_payload(f"TPL-A-{uuid.uuid4().hex[:6]}"), created_by=None
        )
        FatSatTemplateService(db_session, tenant_b.id).create_template(
            _template_payload(f"TPL-B-{uuid.uuid4().hex[:6]}"), created_by=None
        )

        rows_a, total_a = FatSatTemplateService(db_session, tenant_a.id).list_templates()
        rows_b, total_b = FatSatTemplateService(db_session, tenant_b.id).list_templates()
        assert total_a >= 1
        assert all(r.tenant_id == tenant_a.id for r in rows_a)
        assert all(r.tenant_id == tenant_b.id for r in rows_b)
        assert tpl_a.id not in {r.id for r in rows_b}

        with pytest.raises(ValueError, match="不存在"):
            FatSatTemplateService(db_session, tenant_b.id).get_template(tpl_a.id)

    def test_permission_codes_are_defined(self):
        from app.utils.init_permissions_data import API_PERMISSIONS

        codes = {p["perm_code"] for p in API_PERMISSIONS}
        for code in (
            "fat_sat_checklist:read",
            "fat_sat_checklist:create",
            "fat_sat_checklist:update",
            "fat_sat_checklist:manage",
            "fat_sat_checklist:sign",
        ):
            assert code in codes

    def test_dual_sign_requires_internal_first(self, db_session, tenants, project_a):
        tenant_a, _ = tenants
        template = FatSatTemplateService(db_session, tenant_a.id).create_template(
            _template_payload(f"TPL-C-{uuid.uuid4().hex[:6]}"), created_by=None
        )
        run_svc = FatSatRunService(db_session, tenant_a.id)
        run = run_svc.create_run(
            RunCreate(project_id=project_a.id, template_id=template.id), created_by=None
        )
        for result in run.results:
            run_svc.update_result(
                result.id,
                ResultUpdate(result_status="PASS", actual_value="OK"),
                checked_by=None,
            )
        release_svc = FatSatReleaseService(db_session, tenant_a.id)
        with pytest.raises(ValueError, match="内部"):
            release_svc.sign_customer(
                run.id,
                CustomerSignRequest(
                    customer_signer_name="客户", signature_note="skip internal"
                ),
                actor_id=None,
            )
