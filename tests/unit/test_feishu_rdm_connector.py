# -*- coding: utf-8 -*-
"""飞书 RDM 适配器：四类实体导入、幂等去重、在线拉取与多租户隔离。"""

import hashlib
import json
from datetime import date
from decimal import Decimal

import httpx
import pytest

from app.models.erp_connector import ErpCleanedRecord
from app.services.erp_connector import (
    ErpConnectorConfigService,
    ErpLedgerService,
    ErpMasterMappingService,
    ErpSyncService,
)
from app.services.erp_connector import constants as c
from app.services.erp_connector.cleaning_pipeline import CleaningContext, assign_line_numbers, validate_row
from app.services.erp_connector.connectors import create_connector, transport
from app.services.erp_connector.errors import NotFoundError
from app.services.erp_connector.rd_compliance import RdComplianceService
from app.services.erp_connector.rd_service import RdIntegrationService
from app.services.erp_connector.templates import template_csv, template_rows
from tests.unit.feishu_rdm_helpers import alerts, expense, hours, make_tenant, material, project, run

RDM = c.CONNECTOR_FEISHU_RDM


@pytest.fixture
def tid(db_session):
    return make_tenant(db_session)


def _clean(doc, raw, **kw):
    rows = create_connector(RDM).parse(doc, [raw])
    assign_line_numbers(doc, rows)
    return validate_row(CleaningContext(tenant_id=1, source_key=RDM, document_type=doc, **kw), rows[0])


def _config(db, tid, **kw):
    return ErpConnectorConfigService(db).create(tid, {
        "connector_code": "RDM1", "connector_name": "RDM", "connector_type": RDM, **kw})


@pytest.mark.parametrize("doc", c.RD_DOCUMENT_TYPES)
def test_template_import_and_dedupe(db_session, tid, doc):
    expected = len(template_rows(RDM, doc))
    first = run(db_session, tid, doc, template_csv(RDM, doc), accounting_period="2026-11")
    assert (first["status"], first["cleaned_count"]) == ("SUCCESS", expected)
    again = run(db_session, tid, doc, json.dumps({c.RD_ENTITY_BY_DOCUMENT[doc]: template_rows(RDM, doc)}))
    assert (again["cleaned_count"], again["duplicate_count"]) == (0, expected)
    assert db_session.query(ErpCleanedRecord).filter_by(tenant_id=tid).count() == expected
    records, _ = ErpLedgerService(db_session).list_records(tid, first["id"])
    assert records[0]["rd"]["project_code"] == "RD2026-001"


def test_minimal_fields_per_entity():
    row, _ = _clean(c.DOC_RD_PROJECT, project(capitalize_stage="资本化"))
    assert (row["document_no"], row["capitalize_stage"], row["amount"]) == ("RD1", "CAPITALIZE", 0)
    row, _ = _clean(c.DOC_RD_TIMESHEET, {"员工": "张三", "日期": "2026-03-01", "项目编码": "RD1",
                                         "工时": "7.5", "审批人": "李四、王五", "考勤比对差异标记": "正常"})
    assert row["employee_code"] == "张三" and row["quantity"] == Decimal("7.5") and row["amount"] == 0
    assert row["approvers"] == ["李四", "王五"] and row["attendance_diff_flag"] is False
    raw = {"ERP领料单号": "LL9", "项目编码": "RD1", "物料": "伺服电机", "金额": "80",
           "处置方式": "转售冲减", "冲减金额": "-80"}
    row, _ = _clean(c.DOC_RD_MATERIAL_DISPOSITION, raw, declared_period="2026-03")
    assert row["document_date"] == date(2026, 3, 31) and row["date_inferred"]
    assert row["disposition_type"] == c.RD_DISPOSITION_RESALE_OFFSET and row["offset_amount"] == 80
    row, _ = _clean(c.DOC_RD_EXPENSE_VOUCHER, expense(amount="-30", mixed_use_alert="是"))
    assert (row["document_no"], row["accounting_period"], row["amount"]) == ("记-1", "2026-03", -30)
    assert row["mixed_use_alert"] is True


@pytest.mark.parametrize("label,code", [("耗用", "CONSUME"), ("消耗", "CONSUME"), ("样机", "PROTOTYPE"),
                                        ("退库", "RETURN"), ("报废", "SCRAP"), ("转售冲减", "RESALE_OFFSET"),
                                        ("", "PENDING")])
def test_disposition_values(label, code):
    assert _clean(c.DOC_RD_MATERIAL_DISPOSITION, material(label))[0]["disposition_type"] == code


@pytest.mark.parametrize("doc,raw,field", [
    (c.DOC_RD_PROJECT, project(end_date="2025-01-01"), "end_date"),
    (c.DOC_RD_PROJECT, project(code=""), "project_code"),
    (c.DOC_RD_PROJECT, project(end_date="9999999999"), "end_date"),
    (c.DOC_RD_TIMESHEET, hours("30"), "hours"),
    (c.DOC_RD_TIMESHEET, hours(attendance_hours="x"), "attendance_hours"),
    (c.DOC_RD_MATERIAL_DISPOSITION, material("送人"), "disposition_type"),
    (c.DOC_RD_EXPENSE_VOUCHER, expense(period="abc"), "accounting_period"),
    (c.DOC_RD_EXPENSE_VOUCHER, expense(amount=""), "amount"),
])
def test_invalid_rows_isolated(doc, raw, field):
    assert _clean(doc, raw)[1]["field_name"] == field


def test_bitable_shape_and_counter_entries():
    row, _ = _clean(c.DOC_RD_TIMESHEET, {"record_id": "rec1", "fields": {
        "员工": [{"id": "ou_1", "name": "张三"}], "日期": 1773072000000,
        "项目编码": [{"text": "RD", "type": "text"}, {"text": "1", "type": "text"}], "工时": 6}})
    assert (row["document_no"], row["project_code"], row["document_date"]) == ("rec1", "RD1", date(2026, 3, 10))
    assert create_connector(RDM).map_row(c.DOC_RD_TIMESHEET, {"record_id": "rec1", "fields": {"员工": "张三"}})[
        "raw"] == {"record_id": "rec1", "员工": "张三"}
    rows = create_connector(RDM).parse(c.DOC_RD_EXPENSE_VOUCHER, [
        {"凭证字号": "记-1", "日期": "2026-03-31", "科目代码": "6604", "借方": "50", "核算项目": "RD1"},
        {"凭证字号": "记-1", "日期": "2026-03-31", "科目代码": "1002", "贷方": "50"}])
    assert [r["account_code"] for r in rows] == ["6604"]


def test_scope_and_untouched_finance_fingerprint():
    with pytest.raises(ValueError):
        create_connector(c.CONNECTOR_KINGDEE_CLOUD).parse(c.DOC_RD_PROJECT, [project()])
    with pytest.raises(ValueError):
        template_rows(RDM, c.DOC_VOUCHER)
    row = {"account_code": "1002", "direction": "DEBIT"}
    assign_line_numbers(c.DOC_VOUCHER, [row])
    legacy = json.dumps(["1002", "", "", "", "", "DEBIT", ""]).encode()
    assert row["line_no"] == "auto-" + hashlib.sha256(legacy).hexdigest()[:16]
    mapped = create_connector(c.CONNECTOR_GENERIC_CSV).map_row(c.DOC_VOUCHER, {"凭证号": "V1", "工时": "3"})
    assert mapped["quantity"] is None


def test_revision_mapping_and_rerun(db_session, tid):
    ErpMasterMappingService(db_session).upsert(tid, {
        "mapping_type": c.MAP_ACCOUNT_SUBJECT, "erp_code": "1002", "pms_code": "bank"})
    batch = run(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, [expense(), expense(), expense(voucher="记-2", amount="x")])
    # 同凭证同维度的两行都保留；未映射科目不拦截
    assert (batch["cleaned_count"], batch["error_count"]) == (2, 1)
    fixed = ErpSyncService(db_session).rerun_batch(tid, batch["id"], payload=[expense(voucher="记-2")])
    assert fixed["cleaned_count"] == 1
    revised = run(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, [expense(voucher="记-2", amount="600")])
    assert revised["cleaned_count"] == 1 and "RD_REVISED=1" in revised["error_summary"]
    assert db_session.query(ErpCleanedRecord).filter_by(tenant_id=tid).count() == 3


def test_online_pull_with_paging_and_shared_dedupe(db_session, tid, monkeypatch):
    cfg = _config(db_session, tid, connection_mode="ONLINE", base_url="https://rdm.example.com/export",
                  access_token="tok")
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        assert request.headers["Authorization"] == "Bearer tok"
        if "page_token" in request.url.params:
            return httpx.Response(200, json={"code": 0, "data": {"items": [hours(code="RD2")]}})
        return httpx.Response(200, json={"code": 0, "data": {
            "items": [hours()], "has_more": True, "page_token": "p2"}})

    monkeypatch.setattr(transport, "TRANSPORT_OVERRIDE", httpx.MockTransport(handler))
    run(db_session, tid, c.DOC_RD_TIMESHEET, [hours()])
    batch = ErpSyncService(db_session).run_import(
        tid, document_type=c.DOC_RD_TIMESHEET, connector_id=cfg.id,
        source_mode=c.SOURCE_ONLINE_PULL, accounting_period="2026-03")
    assert (batch["cleaned_count"], batch["duplicate_count"]) == (1, 1)
    assert seen[0]["entity"] == "rd_timesheets" and seen[0]["period"] == "2026-03"


def test_webhook_orders_projects_first(db_session, tid):
    svc = RdIntegrationService(db_session)
    batches = svc.receive(tid, {"rd_expense_vouchers": [expense()], "rd_projects": [project()]})
    assert [b["document_type"] for b in batches] == [c.DOC_RD_PROJECT, c.DOC_RD_EXPENSE_VOUCHER]
    assert batches[0]["source_mode"] == c.SOURCE_WEBHOOK and alerts(db_session, tid) == []
    with pytest.raises(ValueError):
        svc.receive(tid, {"unknown": [project()]})
    with pytest.raises(ValueError):
        svc.receive(tid, {})


def test_simulation_is_isolated_from_live_data(db_session, tid):
    svc = RdIntegrationService(db_session)
    assert all(b["status"] == "SUCCESS" for b in svc.simulate(tid))
    overview = svc.overview(tid)
    assert all(overview["sample"]["alerts"].values())
    assert not any(overview["live"]["records"].values()) and not any(overview["live"]["alerts"].values())
    # 样例立项不能满足真实费用的立项校验
    run(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, [expense(code="RD2026-001")])
    live, total = RdComplianceService(db_session).list_alerts(tid, sample=False)
    assert total == 1 and live[0]["alert_code"] == c.ALERT_RD_EXPENSE_WITHOUT_PROJECT
    assert all(b["cleaned_count"] == 0 for b in svc.simulate(tid))


def test_tenant_isolation(db_session, tid):
    other = make_tenant(db_session)
    cfg = _config(db_session, tid)
    run(db_session, tid, c.DOC_RD_PROJECT, [project()])
    run(db_session, tid, c.DOC_RD_TIMESHEET, [hours("6")])
    run(db_session, other, c.DOC_RD_TIMESHEET, [hours("6")])
    batch = run(db_session, other, c.DOC_RD_EXPENSE_VOUCHER, [expense()])
    assert alerts(db_session, tid) == []
    assert alerts(db_session, other) == [c.ALERT_RD_EXPENSE_WITHOUT_PROJECT]
    assert RdComplianceService(db_session).list_alerts(tid, batch_id=batch["id"])[1] == 0
    assert RdIntegrationService(db_session).overview(other)["live"]["records"][c.DOC_RD_PROJECT] == 0
    with pytest.raises(NotFoundError):
        RdIntegrationService(db_session).receive(other, {"rd_projects": [project()]}, connector_id=cfg.id)
