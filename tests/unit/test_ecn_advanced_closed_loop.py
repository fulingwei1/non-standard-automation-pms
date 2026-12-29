# -*- coding: utf-8 -*-
"""ECN 进阶闭环：供应商签收、旧料处置、横展、核销、责任看板。"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.models.ecn.core import Ecn
from app.models.ecn.supplier_notice import EcnSupplierChangeNotice
from app.models.ecn.impact import EcnAffectedMaterial, EcnAffectedOrder
from app.models.ecn.linked_impact import EcnLinkedImpactAssessment
from app.models.ecn.material_impact import EcnMaterialDisposition
from app.models.material import BomHeader, BomItem
from app.models.project import Project
from app.modules.ecn.services.disposition_pnl import (
    BUCKET_AFTER_SALES,
    BUCKET_PROJECT_COGS,
    calculate_net_pnl,
    normalize_disposition,
    resolve_cost_bucket,
)
from app.modules.ecn.services.execution_checklist_service import ExecutionChecklistService
from app.modules.ecn.services.horizontal_expand_service import HorizontalExpandService
from app.modules.ecn.services.responsibility_dashboard_service import (
    ResponsibilityDashboardService,
)
from app.modules.ecn.services.supplier_notice_service import SupplierNoticeService
from app.modules.ecn.services.ecn_material_impact_service import EcnMaterialImpactService


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _seed_project(db, suffix: str, *, stage: str = "S5", tenant_id=None) -> Project:
    project = Project(
        project_code=f"PJ-CL-{suffix}",
        project_name=f"闭环测试项目-{suffix}",
        stage=stage,
        status="ST04",
        health="H1",
        tenant_id=tenant_id,
        contract_amount=Decimal("100000.00"),
        budget_amount=Decimal("70000.00"),
        customer_name="测试客户A",
    )
    db.add(project)
    db.flush()
    return project


def _seed_ecn(db, project: Project, suffix: str, *, tenant_id=None) -> Ecn:
    ecn = Ecn(
        ecn_no=f"ECN-CL-{suffix}",
        ecn_title="进阶闭环测试",
        project_id=project.id,
        status="APPROVED",
        tenant_id=tenant_id,
        applicant_name="设计师甲",
        applicant_dept="机械设计部",
        is_common_defect=False,
    )
    db.add(ecn)
    db.flush()
    return ecn


def test_normalize_and_net_pnl():
    assert normalize_disposition("RETURN") == "RETURN_TO_SUPPLIER"
    scrap = calculate_net_pnl(
        disposition="SCRAP",
        quantity=Decimal("2"),
        unit_price=Decimal("100"),
        residual_value=Decimal("20"),
        disposition_cost=Decimal("5"),
    )
    assert scrap == Decimal("185.00")
    rework = calculate_net_pnl(
        disposition="REWORK",
        quantity=Decimal("1"),
        unit_price=Decimal("50"),
        rework_cost=Decimal("30"),
    )
    assert rework == Decimal("30.00")
    transfer = calculate_net_pnl(
        disposition="TRANSFER_PROJECT",
        quantity=Decimal("1"),
        unit_price=Decimal("50"),
    )
    assert transfer == Decimal("0.00")


def test_final_acceptance_cost_bucket(db_session):
    suffix = _suffix()
    open_project = _seed_project(db_session, suffix + "a", stage="S5")
    done_project = _seed_project(db_session, suffix + "b", stage="S9")
    db_session.commit()
    assert resolve_cost_bucket(db_session, open_project.id) == BUCKET_PROJECT_COGS
    assert resolve_cost_bucket(db_session, done_project.id) == BUCKET_AFTER_SALES


def test_supplier_notice_send_ack_and_overdue(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix, tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    db_session.add(
        EcnAffectedOrder(
            ecn_id=ecn.id,
            order_type="PURCHASE",
            order_id=9001,
            order_no="PO-9001",
            impact_description="改图",
        )
    )
    db_session.add(
        EcnAffectedMaterial(
            ecn_id=ecn.id,
            material_code="M-CL-001",
            material_name="钣金件",
            change_type="UPDATE",
            old_specification="A0",
            new_specification="A1",
        )
    )
    db_session.commit()

    svc = SupplierNoticeService(db_session)
    created = svc.auto_generate_from_ecn(
        ecn.id, user_id=test_admin.id, tenant_id=test_admin.tenant_id, auto_send=True
    )
    assert created["created_count"] >= 1
    notice_id = created["items"][0]["id"]

    pending = svc.list_pending_ack(tenant_id=test_admin.tenant_id)
    assert pending["total"] >= 1

    # 人为置超时
    from app.models.ecn.supplier_notice import EcnSupplierChangeNotice, NOTICE_SENT

    notice = (
        db_session.query(EcnSupplierChangeNotice)
        .filter(EcnSupplierChangeNotice.id == notice_id)
        .first()
    )
    notice.status = NOTICE_SENT
    notice.due_at = datetime.now() - timedelta(days=1)
    db_session.commit()

    pending2 = svc.list_pending_ack(tenant_id=test_admin.tenant_id)
    assert pending2["overdue_count"] >= 1

    ack = svc.acknowledge(
        notice_id,
        acknowledged_by_name="Vendor QA",
        ack_remark="stop old start new",
    )
    assert ack["status"] == "ACKNOWLEDGED"
    assert ack["stop_old_effective_at"] is not None
    assert ack["start_new_effective_at"] is not None


def test_disposition_pnl_and_final_acceptance_bucket(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix, stage="S9", tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    from app.models.material import Material

    material = Material(
        material_code=f"M-DISP-{suffix}",
        material_name="旧料",
        material_type="MECHANICAL",
        unit="PCS",
        tenant_id=test_admin.tenant_id,
    )
    db_session.add(material)
    db_session.flush()
    mat = EcnAffectedMaterial(
        ecn_id=ecn.id,
        material_id=material.id,
        material_code=material.material_code,
        material_name="旧料",
        change_type="UPDATE",
        old_quantity=Decimal("10"),
    )
    db_session.add(mat)
    db_session.flush()
    disp = EcnMaterialDisposition(
        tenant_id=test_admin.tenant_id,
        ecn_id=ecn.id,
        affected_material_id=mat.id,
        material_id=material.id,
        material_code=material.material_code,
        material_name="旧料",
        material_status="IN_STOCK",
        affected_quantity=Decimal("10"),
        unit_price=Decimal("20"),
        potential_loss=Decimal("200"),
        status="PENDING",
    )
    db_session.add(disp)
    db_session.commit()

    result = EcnMaterialImpactService(db_session).update_material_disposition(
        ecn.id,
        material_id=material.id,
        disposition="SCRAP",
        disposition_reason="无法返工",
        residual_value=Decimal("10"),
        disposition_cost=Decimal("5"),
        current_user_id=test_admin.id,
    )
    assert result["disposition"] == "SCRAP"
    assert Decimal(str(result["net_pnl"])) == Decimal("195.00")
    assert result["cost_bucket"] == BUCKET_AFTER_SALES


def test_horizontal_expand_find_and_batch(db_session, test_admin):
    suffix = _suffix()
    source_project = _seed_project(db_session, suffix + "s", tenant_id=test_admin.tenant_id)
    target_in = _seed_project(db_session, suffix + "i", stage="S4", tenant_id=test_admin.tenant_id)
    target_done = _seed_project(db_session, suffix + "d", stage="S9", tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, source_project, suffix, tenant_id=test_admin.tenant_id)
    ecn.is_common_defect = True
    ecn.platform_module_code = "MOD-X1"
    db_session.add(
        EcnAffectedMaterial(
            ecn_id=ecn.id,
            material_code="MOD-X1",
            material_name="标准模块",
            change_type="UPDATE",
        )
    )

    for project in (source_project, target_in, target_done):
        header = BomHeader(
            bom_no=f"BOM-{project.project_code}",
            bom_name="测试BOM",
            project_id=project.id,
            version="1.0",
            status="RELEASED",
            tenant_id=test_admin.tenant_id,
        )
        db_session.add(header)
        db_session.flush()
        db_session.add(
            BomItem(
                bom_id=header.id,
                item_no=1,
                material_code="MOD-X1",
                material_name="标准模块",
                quantity=Decimal("1"),
                tenant_id=test_admin.tenant_id,
            )
        )
    db_session.commit()

    svc = HorizontalExpandService(db_session)
    found = svc.find_related_projects(ecn.id, tenant_id=test_admin.tenant_id)
    assert found["total"] >= 2
    assert any(p["project_id"] == target_in.id for p in found["in_progress"])
    assert any(p["project_id"] == target_done.id for p in found["delivered"])

    batch = svc.batch_create_related_ecns(
        ecn.id,
        project_ids=[target_in.id, target_done.id],
        user_id=test_admin.id,
        tenant_id=test_admin.tenant_id,
    )
    assert batch["created_count"] == 2
    assert batch["expand_batch_id"]
    child = (
        db_session.query(Ecn)
        .filter(Ecn.source_ecn_id == ecn.id, Ecn.project_id == target_in.id)
        .first()
    )
    assert child is not None
    assert child.expand_batch_id == batch["expand_batch_id"]


def test_checklist_blocks_when_incomplete_but_legacy_ok(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix, tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    db_session.commit()

    svc = ExecutionChecklistService(db_session)
    legacy = svc.assert_cleared_or_legacy(ecn.id)
    assert legacy["allowed"] is True
    assert legacy["status"] == "NOT_INITIALIZED"

    checklist = svc.ensure_initialized(ecn.id, tenant_id=test_admin.tenant_id)
    assert checklist["summary"]["total"] == 4
    blocked = svc.assert_cleared_or_legacy(ecn.id)
    assert blocked["blocking"] is True

    for item in checklist["items"]:
        svc.update_item(item["id"], user_id=test_admin.id, is_checked=True)
    cleared = svc.assert_cleared_or_legacy(ecn.id)
    assert cleared["all_cleared"] is True
    assert cleared["allowed"] is True


def test_responsibility_dashboard_dimensions(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix, tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    db_session.add(
        EcnLinkedImpactAssessment(
            ecn_id=ecn.id,
            project_id=project.id,
            responsibility_party="DESIGN_ERROR",
            net_cost_change=Decimal("1000"),
            rework_cost=Decimal("200"),
            obsolete_cost=Decimal("100"),
            status="ASSESSED",
        )
    )
    db_session.add(
        EcnMaterialDisposition(
            tenant_id=test_admin.tenant_id,
            ecn_id=ecn.id,
            material_code="M1",
            material_name="件",
            material_status="IN_STOCK",
            disposition="REWORK",
            rework_cost=Decimal("200"),
            net_pnl=Decimal("200"),
            cost_bucket=BUCKET_PROJECT_COGS,
            status="DECIDED",
        )
    )
    db_session.commit()

    data = ResponsibilityDashboardService(db_session).get_dashboard(
        tenant_id=test_admin.tenant_id
    )
    assert data["totals"]["ecn_count"] >= 1
    assert len(data["by_designer"]) >= 1
    assert len(data["by_department"]) >= 1
    assert len(data["by_customer"]) >= 1
    assert any(
        r["code"] == "DESIGN_ERROR" for r in data["responsibility_distribution"]
    )


def test_tenant_isolation_on_pending_notices(db_session, test_admin):
    suffix = _suffix()
    p1 = _seed_project(db_session, suffix + "t1", tenant_id=1)
    p2 = _seed_project(db_session, suffix + "t2", tenant_id=2)
    e1 = _seed_ecn(db_session, p1, suffix + "t1", tenant_id=1)
    e2 = _seed_ecn(db_session, p2, suffix + "t2", tenant_id=2)
    db_session.commit()

    svc = SupplierNoticeService(db_session)
    n1 = svc.create_notice(
        e1.id,
        user_id=test_admin.id,
        tenant_id=1,
        supplier_name="S1",
        old_drawing_version="A",
        new_drawing_version="B",
        auto_send=True,
    )
    svc.create_notice(
        e2.id,
        user_id=test_admin.id,
        tenant_id=2,
        supplier_name="S2",
        old_drawing_version="A",
        new_drawing_version="B",
        auto_send=True,
    )
    pending_t1 = svc.list_pending_ack(tenant_id=1)
    ids = {i["id"] for i in pending_t1["items"]}
    assert n1["id"] in ids
    assert all(i["tenant_id"] in (1, None) for i in pending_t1["items"])


def test_supplier_notice_not_sent_when_dispatch_fails(db_session, test_admin, monkeypatch):
    suffix = _suffix()
    project = _seed_project(db_session, suffix, tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    db_session.commit()
    svc = SupplierNoticeService(db_session)
    notice = svc.create_notice(
        ecn.id,
        user_id=test_admin.id,
        tenant_id=test_admin.tenant_id,
        supplier_name="S1",
        old_drawing_version="A",
        new_drawing_version="B",
    )
    assert notice["status"] == "DRAFT"

    def _fail(_self, _request):
        return {"success": False, "channels_sent": [], "message": "down"}

    monkeypatch.setattr(
        "app.modules.ecn.services.supplier_notice_service.NotificationService.send_notification",
        _fail,
    )
    with pytest.raises(ValueError, match="投递失败"):
        svc.send_notice(notice["id"], sender_id=test_admin.id)
    row = (
        db_session.query(EcnSupplierChangeNotice)
        .filter(EcnSupplierChangeNotice.id == notice["id"])
        .first()
    )
    assert row.status == "DRAFT"
    assert row.sent_at is None


def test_disposition_cost_record_upsert_and_dashboard_once(db_session, test_admin):
    from app.models.ecn.cost_record import EcnCostRecord
    from app.models.material import Material

    suffix = _suffix()
    project = _seed_project(db_session, suffix, stage="S5", tenant_id=test_admin.tenant_id)
    ecn = _seed_ecn(db_session, project, suffix, tenant_id=test_admin.tenant_id)
    ecn.applicant_name = f"设计师-{suffix}"
    material = Material(
        material_code=f"M-UPSERT-{suffix}",
        material_name="旧料",
        material_type="MECHANICAL",
        unit="PCS",
        tenant_id=test_admin.tenant_id,
    )
    db_session.add(material)
    db_session.flush()
    db_session.add(
        EcnMaterialDisposition(
            tenant_id=test_admin.tenant_id,
            ecn_id=ecn.id,
            material_id=material.id,
            material_code=material.material_code,
            material_name="旧料",
            material_status="IN_STOCK",
            affected_quantity=Decimal("10"),
            unit_price=Decimal("20"),
            status="PENDING",
        )
    )
    db_session.commit()

    svc = EcnMaterialImpactService(db_session)
    first = svc.update_material_disposition(
        ecn.id,
        material_id=material.id,
        disposition="SCRAP",
        disposition_reason="报废",
        residual_value=Decimal("10"),
        disposition_cost=Decimal("5"),
        current_user_id=test_admin.id,
    )
    assert Decimal(str(first["net_pnl"])) == Decimal("195.00")
    svc.update_material_disposition(
        ecn.id,
        material_id=material.id,
        disposition="SCRAP",
        disposition_reason="再次确认报废",
        residual_value=Decimal("10"),
        disposition_cost=Decimal("5"),
        current_user_id=test_admin.id,
    )
    rows = (
        db_session.query(EcnCostRecord)
        .filter(EcnCostRecord.ecn_id == ecn.id)
        .all()
    )
    assert len(rows) == 1
    assert Decimal(str(rows[0].actual_amount)) == Decimal("195.00")

    dash = ResponsibilityDashboardService(db_session).get_dashboard(
        tenant_id=test_admin.tenant_id
    )
    designer = next(
        r for r in dash["by_designer"] if r["label"] == f"设计师-{suffix}"
    )
    assert designer["change_cost"] == 195.0
    assert designer["scrap_cost"] == 195.0

    svc.update_material_disposition(
        ecn.id,
        material_id=material.id,
        disposition="CONTINUE_USE",
        disposition_reason="改判继续使用",
        current_user_id=test_admin.id,
    )
    left = db_session.query(EcnCostRecord).filter(EcnCostRecord.ecn_id == ecn.id).count()
    assert left == 0


def test_checklist_blocks_state_machine_completion(db_session, test_admin):
    from fastapi import HTTPException

    from app.core.state_machine.ecn import EcnStateMachine
    from app.modules.ecn.api.state_machine import _apply_current_transition

    suffix = _suffix()
    project = _seed_project(db_session, suffix, tenant_id=test_admin.tenant_id)
    legacy = _seed_ecn(db_session, project, suffix + "L", tenant_id=test_admin.tenant_id)
    gated = _seed_ecn(db_session, project, suffix + "G", tenant_id=test_admin.tenant_id)
    legacy.status = "EXECUTING"
    gated.status = "EXECUTING"
    db_session.commit()

    _apply_current_transition(
        state_machine=EcnStateMachine(legacy, db_session),
        target_state="COMPLETED",
        comment="legacy",
        current_user=test_admin,
        db=db_session,
    )
    assert legacy.status == "COMPLETED"

    ExecutionChecklistService(db_session).ensure_initialized(
        gated.id, tenant_id=test_admin.tenant_id
    )
    with pytest.raises(HTTPException) as exc:
        _apply_current_transition(
            state_machine=EcnStateMachine(gated, db_session),
            target_state="COMPLETED",
            comment="blocked",
            current_user=test_admin,
            db=db_session,
        )
    assert exc.value.status_code == 400
    db_session.refresh(gated)
    assert gated.status == "EXECUTING"
