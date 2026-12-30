# -*- coding: utf-8 -*-
"""飞书 RDM 适配器、四类实体导入、幂等、合规红灯与多租户隔离。"""

from __future__ import annotations

import io
import json
import zipfile
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.erp_connector import (
    ErpCleanedRecord,
    ErpRdComplianceAlert,
    ErpSyncBatch,
)
from app.models.ipo_workpaper import IpoComplianceFinding, IpoWorkpaperPackage
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.core.security import get_password_hash
from app.services.erp_connector import ErpSyncService, constants as c
from app.services.erp_connector.cleaning_pipeline import CleaningContext, validate_row
from app.services.erp_connector.connectors import create_connector
from app.services.erp_connector.rd_compliance import evaluate_rd_compliance
from app.services.erp_connector.templates import template_rows
from app.services.ipo_workpaper_hub.exporter import IpoFourCycleExporter
from app.services.ipo_workpaper_hub.service import IpoWorkpaperHubService


def _tenant(db: Session) -> int:
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        tenant_code=f"rdm_{suffix}",
        tenant_name=f"rdm {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    return tenant.id


def _user(db: Session, tenant_id: int) -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"rdm_{marker}",
        password_hash=get_password_hash("t123"),
        real_name="rdm",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    for model in (ErpSyncBatch, ErpCleanedRecord, ErpRdComplianceAlert,
                  IpoWorkpaperPackage, IpoComplianceFinding):
        model.__table__.create(bind=bind, checkfirst=True)


def _import(db, tid, doc, rows=None, **kw):
    payload = rows if rows is not None else template_rows(c.CONNECTOR_FEISHU_RDM, doc)
    return ErpSyncService(db).run_import(
        tid,
        connector_type=c.CONNECTOR_FEISHU_RDM,
        document_type=doc,
        payload=payload,
        accounting_period="2026-01",
        default_entity_code="ORG01",
        **kw,
    )


@pytest.mark.parametrize("document_type", c.RD_DOCUMENT_TYPES)
def test_feishu_rdm_four_entities_import(db_session: Session, document_type):
    _ensure_tables(db_session)
    tid = _tenant(db_session)
    batch = _import(db_session, tid, document_type)
    assert batch["status"] == "SUCCESS"
    assert batch["cleaned_count"] >= 1
    assert batch["connector_type"] == c.CONNECTOR_FEISHU_RDM
    records = (
        db_session.query(ErpCleanedRecord)
        .filter(ErpCleanedRecord.tenant_id == tid, ErpCleanedRecord.document_type == document_type)
        .all()
    )
    assert len(records) == batch["cleaned_count"]


def test_feishu_rdm_idempotent_dedupe(db_session: Session):
    _ensure_tables(db_session)
    tid = _tenant(db_session)
    first = _import(db_session, tid, c.DOC_RD_PROJECT)
    second = _import(db_session, tid, c.DOC_RD_PROJECT)
    assert first["cleaned_count"] == 1
    assert second["duplicate_count"] == 1
    assert second["cleaned_count"] == 0
    assert db_session.query(ErpCleanedRecord).filter_by(tenant_id=tid).count() == 1


def test_rd_compliance_redlight_rules():
    """四类研发合规红灯：超考勤/自审/闭环/冲减/无立项。"""
    class Rec:
        def __init__(self, document_type, document_no, **payload):
            self.document_type = document_type
            self.document_no = document_no
            self.project_code = payload.get("project_code")
            self.amount = payload.get("amount")
            self.quantity = payload.get("quantity")
            self.account_code = payload.get("account_code")
            self.source_hash = payload.get("source_hash", document_no)
            self.normalized_json = json.dumps(payload, ensure_ascii=False)

    from app.services.erp_connector.parsing import dumps_payload

    # monkey: evaluate uses loads_payload on normalized_json
    records = [
        Rec(
            c.DOC_RD_TIMESHEET, "TS1",
            project_code="RD1", employee_code="E1", approver_code="E1",
            quantity="10", attendance_hours="8", attendance_diff_flag=False,
        ),
        Rec(
            c.DOC_RD_MATERIAL_DISPOSITION, "MD0",
            project_code="RD1", pick_order_no="PICK0",
            disposition_type=None, amount="20", offset_amount="0",
        ),
        Rec(
            c.DOC_RD_MATERIAL_DISPOSITION, "MD1",
            project_code="RD1", pick_order_no="PICK1",
            disposition_type=c.RD_DISPOSITION_PROTOTYPE, amount="100", offset_amount="0",
        ),
        Rec(
            c.DOC_RD_MATERIAL_DISPOSITION, "MD2",
            project_code="RD1", pick_order_no="PICK1",
            disposition_type=c.RD_DISPOSITION_RESALE_OFFSET, amount="100", offset_amount="0",
        ),
        Rec(
            c.DOC_RD_EXPENSE_VOUCHER, "EV1",
            project_code="UNKNOWN", account_code="6602", amount="50", mixed_use_alert=False,
        ),
    ]
    # patch normalized_json properly
    for r in records:
        payload = {
            "project_code": r.project_code,
            "amount": r.amount,
            "quantity": r.quantity,
            "account_code": r.account_code,
            **json.loads(r.normalized_json),
        }
        r.normalized_json = dumps_payload(payload)

    alerts = evaluate_rd_compliance(
        batch_records=records,
        tenant_rd_projects={"RD1"},
        tenant_dispositions_by_pick={
            "PICK1": [
                {"disposition_type": c.RD_DISPOSITION_PROTOTYPE, "offset_amount": "0"},
                {"disposition_type": c.RD_DISPOSITION_RESALE_OFFSET, "offset_amount": "0"},
            ]
        },
    )
    codes = {a["alert_code"] for a in alerts}
    assert c.ALERT_RD_TIMESHEET_OVER_ATTENDANCE in codes
    assert c.ALERT_RD_TIMESHEET_SELF_APPROVE in codes
    assert c.ALERT_RD_MATERIAL_OPEN_LOOP in codes
    assert c.ALERT_RD_PROTOTYPE_UNOFFSET in codes
    assert c.ALERT_RD_EXPENSE_WITHOUT_PROJECT in codes


def test_rd_compliance_persisted_on_import(db_session: Session):
    _ensure_tables(db_session)
    tid = _tenant(db_session)
    # 先无立项导入费用 → 无立项告警
    expense = [{
        "document_no": "EV-X", "document_date": "2026-01-20", "entity_code": "ORG01",
        "project_code": "RD-MISSING", "account_code": "6602.01", "amount": "88.00",
        "accounting_period": "2026-01",
    }]
    batch = _import(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, rows=expense)
    assert batch["cleaned_count"] == 1
    alerts = (
        db_session.query(ErpRdComplianceAlert)
        .filter(ErpRdComplianceAlert.tenant_id == tid)
        .all()
    )
    assert any(a.alert_code == c.ALERT_RD_EXPENSE_WITHOUT_PROJECT for a in alerts)


def test_feishu_rdm_tenant_isolation(db_session: Session):
    _ensure_tables(db_session)
    t1, t2 = _tenant(db_session), _tenant(db_session)
    _import(db_session, t1, c.DOC_RD_PROJECT)
    _import(db_session, t2, c.DOC_RD_PROJECT)
    assert db_session.query(ErpCleanedRecord).filter_by(tenant_id=t1).count() == 1
    assert db_session.query(ErpCleanedRecord).filter_by(tenant_id=t2).count() == 1
    # 同源幂等键不跨租户碰撞
    assert (
        db_session.query(ErpCleanedRecord).filter_by(tenant_id=t1).first().source_hash
        != db_session.query(ErpCleanedRecord).filter_by(tenant_id=t2).first().source_hash
    )


def test_ipo_workpaper_zip_contains_rd_cycle_files(db_session: Session):
    _ensure_tables(db_session)
    tid = _tenant(db_session)
    user = _user(db_session, tid)
    for doc in c.RD_DOCUMENT_TYPES:
        _import(db_session, tid, doc)

    svc = IpoWorkpaperHubService(db_session, user)
    result = svc.generate_package("2026-01", persist_findings=False)
    assert result["package"]["status"] == "READY"
    names = IpoFourCycleExporter.list_zip_members(result["zip_bytes"])
    assert "04_voucher_rd/rd_project_ledger.csv" in names
    assert "04_voucher_rd/rd_timesheet_detail.csv" in names
    assert "04_voucher_rd/rd_material_disposition_ledger.csv" in names
    assert "04_voucher_rd/rd_expense_voucher_ledger.csv" in names
    assert "04_voucher_rd/rd_compliance_redlights.csv" in names
    with zipfile.ZipFile(io.BytesIO(result["zip_bytes"])) as zf:
        project_csv = zf.read("04_voucher_rd/rd_project_ledger.csv").decode("utf-8")
    assert "RD260101001" in project_csv or "项目编码" in project_csv


def test_feishu_rdm_connector_parse_aliases():
    connector = create_connector(c.CONNECTOR_FEISHU_RDM)
    row = connector.map_row(c.DOC_RD_TIMESHEET, {
        "工时单号": "TS-9", "工时日期": "2026-01-08", "组织编码": "ORG01",
        "员工编码": "E9", "项目编码": "RD9", "工时": "6",
        "审批人编码": "M1", "审批状态": "APPROVED", "考勤工时": "8",
    })
    cleaned, issue = validate_row(
        CleaningContext(tenant_id=1, source_key="S", document_type=c.DOC_RD_TIMESHEET),
        row,
    )
    assert issue is None
    assert cleaned["employee_code"] == "E9"
    assert cleaned["quantity"] == cleaned["amount"] or cleaned["quantity"] is not None
