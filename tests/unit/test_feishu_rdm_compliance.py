# -*- coding: utf-8 -*-
"""飞书 RDM 合规红灯规则与 IPO 研发循环底稿联动。"""

import csv
import io
import sqlite3
import zipfile
from datetime import date
from pathlib import Path

import pytest

from app.models.erp_connector import ErpRdComplianceAlert
from app.models.ipo_workpaper import IpoComplianceFinding, IpoWorkpaperPackage
from app.services.erp_connector import constants as c
from app.services.erp_connector.rd_compliance import RdComplianceService
from app.services.erp_connector.rd_service import RdIntegrationService
from app.services.ipo_workpaper_hub.adapters import SourceAdapters
from app.services.ipo_workpaper_hub.anomaly_scanner import CrossProjectCostAnomalyScanner
from app.services.ipo_workpaper_hub.constants import CYCLES
from app.services.ipo_workpaper_hub.cycles import build_all_cycles
from app.services.ipo_workpaper_hub.service import IpoWorkpaperHubService
from tests.unit.feishu_rdm_helpers import (
    alerts, expense, hours, make_tenant, make_user, material, project, run,
)

OVER, SELF = c.ALERT_RD_TIMESHEET_OVER_ATTENDANCE, c.ALERT_RD_TIMESHEET_SELF_APPROVE
OPEN, UNOFFSET = c.ALERT_RD_MATERIAL_OPEN_LOOP, c.ALERT_RD_PROTOTYPE_UNOFFSET
NO_PROJECT, MIXED = c.ALERT_RD_EXPENSE_WITHOUT_PROJECT, c.ALERT_RD_EXPENSE_MIXED_USE


@pytest.fixture
def tid(db_session):
    return make_tenant(db_session)


def test_clean_templates_raise_no_alert(db_session, tid):
    for doc in c.RD_DOCUMENT_TYPES:
        run(db_session, tid, doc)
    assert alerts(db_session, tid) == []


def test_hours_aggregated_per_employee_day_across_batches(db_session, tid):
    run(db_session, tid, c.DOC_RD_TIMESHEET, [hours("5"), hours("8", emp="E2"), hours("8", day="2026-03-11")])
    assert alerts(db_session, tid) == []
    batch = run(db_session, tid, c.DOC_RD_TIMESHEET, [hours("4", code="RD2")])
    assert alerts(db_session, tid) == [OVER] and "RD_ALERT=1" in batch["error_summary"]
    alert = RdComplianceService(db_session).active_alerts(tid)[0]
    assert alert["detail"]["total_hours"] == "9" and alert["detail"]["projects"] == ["RD1", "RD2"]
    fixed = run(db_session, tid, c.DOC_RD_TIMESHEET, [hours("3", code="RD2")])
    assert alerts(db_session, tid) == [] and "RD_ALERT_RESOLVED=1" in fixed["error_summary"]
    assert alerts(db_session, tid, active=False) == [OVER]


def test_diff_flag_self_approval_and_rejected(db_session, tid):
    run(db_session, tid, c.DOC_RD_TIMESHEET, [
        hours(attendance_diff_flag="Y"),
        hours(emp="E2", approver=["M1", "e2"]),
        hours(emp="E3", employee_name="张三", approver="张三"),
        hours("12", emp="E4", approver="E4", approval_status="已驳回"),
    ])
    assert sorted(alerts(db_session, tid)) == sorted([OVER, SELF, SELF])


def test_open_loop_until_fully_disposed(db_session, tid):
    doc = c.DOC_RD_MATERIAL_DISPOSITION
    assert run(db_session, tid, doc, [material("")])["cleaned_count"] == 1
    assert alerts(db_session, tid) == [OPEN]
    run(db_session, tid, doc, [material("耗用", amount="60")])
    assert RdComplianceService(db_session).active_alerts(tid)[0]["amount_impact"] == "40.00"
    run(db_session, tid, doc, [material("报废", amount="40")])
    assert alerts(db_session, tid) == []
    run(db_session, tid, doc, [material("退库", pick="LL2", disposition_status="待确认")])
    assert alerts(db_session, tid) == [OPEN]


def test_resale_without_offset(db_session, tid):
    doc = c.DOC_RD_MATERIAL_DISPOSITION
    run(db_session, tid, doc, [
        material("样机", pick="A"), material("转售冲减", pick="A", offset_amount="100"),
        material("转售冲减", pick="B", offset_amount="0"),
        material("样机", pick="C", resold="是"),
    ])
    found = RdComplianceService(db_session).active_alerts(tid)
    assert [(a["alert_code"], a["document_no"]) for a in found] == [(UNOFFSET, "B"), (UNOFFSET, "C")]
    run(db_session, tid, doc, [material("转售冲减", pick="B", offset_amount="90")])
    assert [a["document_no"] for a in RdComplianceService(db_session).active_alerts(tid)] == ["C"]


def test_expense_without_approved_project(db_session, tid):
    run(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, [
        expense(), expense(code="", voucher="记-2"), expense(voucher="记-3", mixed_use_alert=True)])
    assert sorted(alerts(db_session, tid)) == sorted([NO_PROJECT] * 3 + [MIXED])
    run(db_session, tid, c.DOC_RD_PROJECT, [project(status="审批中")])
    messages = [a["message"] for a in RdComplianceService(db_session).active_alerts(tid)]
    assert any("立项未通过" in m for m in messages) and any("未关联研发项目" in m for m in messages)
    run(db_session, tid, c.DOC_RD_PROJECT, [project()])
    assert sorted(alerts(db_session, tid)) == sorted([NO_PROJECT, MIXED])


def _read(zf, name):
    return list(csv.reader(io.StringIO(zf.read(name).decode("utf-8-sig"))))


def test_zip_contains_rd_cycle(db_session, tid):
    for model in (IpoWorkpaperPackage, IpoComplianceFinding):
        model.__table__.create(bind=db_session.get_bind(), checkfirst=True)
    RdIntegrationService(db_session).simulate(tid)
    run(db_session, tid, c.DOC_RD_PROJECT, [project(tech_goal="=1+1")])
    run(db_session, tid, c.DOC_RD_TIMESHEET, [hours()])
    run(db_session, tid, c.DOC_RD_MATERIAL_DISPOSITION, [material(""), material("耗用", pick="LL2", amount="300")])
    batch = run(db_session, tid, c.DOC_RD_EXPENSE_VOUCHER, [expense(), expense(code="RDX", voucher="记-2")])
    run(db_session, make_tenant(db_session), c.DOC_RD_PROJECT, [project(code="OTHER")])

    svc = IpoWorkpaperHubService(db_session, make_user(db_session, tid))
    result = svc.generate_package("2026-03")
    with zipfile.ZipFile(io.BytesIO(result["zip_bytes"])) as zf:
        tables = {t: _read(zf, f"04_voucher_rd/{t}.csv") for t in CYCLES[3]["tables"]}
        assert OPEN not in zf.read("02_cost/cross_project_anomaly_redlights.csv").decode("utf-8")
        assert NO_PROJECT in zf.read("00_index/redlight_register.csv").decode("utf-8")
    assert [r[0] for r in tables["rd_project_ledger"][1:]] == ["RD1"]
    assert tables["rd_project_ledger"][1][4] == "'=1+1"
    assert len(tables["rd_timesheet_detail"]) == 2 and len(tables["rd_material_disposition_ledger"]) == 3
    assert tables["rd_expense_voucher_ledger"][1][-2] == batch["batch_no"]
    assert {r[1] for r in tables["rd_compliance_redlights"][1:]} == {OPEN, NO_PROJECT}
    summary = {r[0]: r[1] for r in tables["rd_compliance_summary"][1:]}
    assert summary["研发费用净额"] == "1000.00" and summary["领料处置闭环率(%)"] == "75.00"
    kinds = {f.anomaly_type: f.cycle_key for f in db_session.query(IpoComplianceFinding).filter_by(tenant_id=tid)}
    assert kinds[OPEN] == kinds[NO_PROJECT] == "VOUCHER"
    assert svc.dashboard("2026-03")["rdm_summary"]["alert_count"] == 2
    assert svc.dashboard("2026-04")["rdm_summary"]["alert_count"] == 0


def test_samples_never_reach_workpapers(db_session, tid):
    RdIntegrationService(db_session).simulate(tid)
    adapters = SourceAdapters(db_session, tid)
    period = {"period_start": date(2026, 1, 1), "period_end": date(2026, 12, 31)}
    scan = CrossProjectCostAnomalyScanner(adapters).scan(**period)
    assert not set(scan["by_type"]) & set(c.RD_ALERT_LABELS)
    cycle = build_all_cycles(adapters, anomaly_result=scan, **period)[3]
    assert [t["name"] for t in cycle["tables"]] == list(CYCLES[3]["tables"])
    assert cycle["rdm_summary"]["project_count"] == 0 and cycle["rdm_summary"]["expense_amount"] == 0


def test_migrations_match_model():
    root = Path(__file__).resolve().parents[2] / "migrations"
    columns = {col.name for col in ErpRdComplianceAlert.__table__.columns}
    for dialect in ("sqlite", "mysql", "postgresql"):
        sql = (root / f"20270410_feishu_rdm_{dialect}.sql").read_text(encoding="utf-8")
        assert all(f"\t{col} " in sql for col in columns)
    conn = sqlite3.connect(":memory:")
    conn.executescript((root / "20270410_feishu_rdm_sqlite.sql").read_text(encoding="utf-8"))
    assert {r[1] for r in conn.execute("PRAGMA table_info(erp_rd_compliance_alerts)")} == columns
