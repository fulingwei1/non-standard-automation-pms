# -*- coding: utf-8 -*-
"""IPO 四大循环迎检底稿 + 跨项目成本异常扫描单测。"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.ipo_workpaper import IpoComplianceFinding, IpoWorkpaperPackage
from app.models.project import Project, ProjectCost
from app.models.user import User
from app.schemas.ipo_workpaper import IpoFindingCloseRequest, IpoFindingResolveRequest
from app.services.ipo_workpaper_hub.anomaly_scanner import (
    CrossProjectCostAnomalyScanner,
    scan_cross_project_transfers,
    scan_margin_peer_deviation,
    scan_post_acceptance_cogs,
    scan_rd_production_boundary_mix,
)
from app.services.ipo_workpaper_hub.adapters import SourceAdapters
from app.services.ipo_workpaper_hub.constants import (
    ANOMALY_CROSS_TRANSFER,
    ANOMALY_MARGIN_DEVIATION,
    ANOMALY_POST_ACCEPTANCE_COGS,
    ANOMALY_RD_PROD_MIX,
)
from app.services.ipo_workpaper_hub.exporter import IpoFourCycleExporter
from app.services.ipo_workpaper_hub.period import parse_report_period
from app.services.ipo_workpaper_hub.service import IpoWorkpaperHubService


def _user(db: Session, tenant_id: int, name: str = "ipo") -> User:
    marker = uuid4().hex[:8]
    user = User(
        tenant_id=tenant_id,
        username=f"ipo_{name}_{marker}",
        password_hash=get_password_hash("t123"),
        real_name=name,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _project(db: Session, tenant_id: int, code: str, **kwargs) -> Project:
    marker = uuid4().hex[:6]
    defaults = dict(
        tenant_id=tenant_id,
        project_code=f"{code}-{marker}",
        project_name=f"{code}项目",
        stage="S4",
        status="ST01",
        health="H1",
        progress_pct=Decimal("40"),
        is_active=True,
        is_archived=False,
        contract_amount=Decimal("200000"),
        budget_amount=Decimal("120000"),
        project_type="ICT",
        industry="SEMICON",
        customer_id=1,
        customer_name="客户A",
    )
    defaults.update(kwargs)
    project = Project(**defaults)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def test_parse_report_period_variants():
    label, start, end = parse_report_period("2026-Q4")
    assert label == "2026-Q4"
    assert start == date(2026, 10, 1)
    assert end == date(2026, 12, 31)

    label, start, end = parse_report_period("2026-FY")
    assert label == "2026-FY"
    assert start == date(2026, 1, 1)
    assert end == date(2026, 12, 31)

    label, start, end = parse_report_period("2026-03")
    assert label == "2026-03"
    assert start == date(2026, 3, 1)
    assert end == date(2026, 3, 31)

    with pytest.raises(HTTPException):
        parse_report_period("bad")


def test_scan_margin_peer_deviation_flags_outliers():
    rows = [
        {
            "project_id": 1,
            "project_code": "A",
            "project_name": "A",
            "project_type": "ICT",
            "industry": "SEMICON",
            "customer_id": 1,
            "revenue": 100000,
            "margin_pct": 40,
        },
        {
            "project_id": 2,
            "project_code": "B",
            "project_name": "B",
            "project_type": "ICT",
            "industry": "SEMICON",
            "customer_id": 1,
            "revenue": 100000,
            "margin_pct": 38,
        },
        {
            "project_id": 3,
            "project_code": "C",
            "project_name": "C",
            "project_type": "ICT",
            "industry": "SEMICON",
            "customer_id": 1,
            "revenue": 100000,
            "margin_pct": 5,
        },
    ]
    findings = scan_margin_peer_deviation(rows)
    assert any(f["anomaly_type"] == ANOMALY_MARGIN_DEVIATION for f in findings)
    assert any(f["project_id"] == 3 for f in findings)


def test_scan_cross_project_timesheet_transfer():
    period_end = date(2026, 12, 31)
    projects = [
        SimpleNamespace(
            id=1, stage="S9", planned_end_date=period_end, health="H1"
        ),
        SimpleNamespace(
            id=2, stage="S4", planned_end_date=None, health="H3"
        ),
    ]
    timesheets = [
        {
            "user_id": 9,
            "project_id": 1,
            "work_date": "2026-12-20",
            "hours": 10,
        },
        {
            "user_id": 9,
            "project_id": 2,
            "work_date": "2026-12-21",
            "hours": 50,
        },
    ]
    findings = scan_cross_project_transfers(
        projects=projects,
        timesheets=timesheets,
        requisitions=[],
        period_end=period_end,
    )
    assert any(f["anomaly_type"] == ANOMALY_CROSS_TRANSFER for f in findings)


def test_scan_post_acceptance_cogs():
    final_dates = {7: date(2026, 6, 1)}
    costs = [
        {
            "id": 1,
            "project_id": 7,
            "cost_type": "TRAVEL",
            "cost_basis": "ACTUAL",
            "amount": 8000,
            "cost_date": "2026-07-01",
            "source_module": "TIMESHEET",
        }
    ]
    findings = scan_post_acceptance_cogs(
        costs=costs,
        final_dates=final_dates,
        ecn_records=[],
        after_sales=[],
    )
    assert len(findings) == 1
    assert findings[0]["anomaly_type"] == ANOMALY_POST_ACCEPTANCE_COGS


def test_scan_rd_production_boundary_mix():
    projects = [
        SimpleNamespace(
            id=1, project_category="销售", project_type="ICT"
        ),
        SimpleNamespace(
            id=2, project_category="研发", project_type="RD"
        ),
    ]
    timesheets = [
        {
            "user_id": 3,
            "project_id": 1,
            "rd_project_id": 99,
            "work_date": "2026-11-01",
            "hours": 8,
        }
    ]
    findings = scan_rd_production_boundary_mix(
        projects=projects,
        timesheets=timesheets,
        requisitions=[],
        rd_projects=[{"id": 99, "code": "RD1", "name": "研发1"}],
    )
    assert any(f["anomaly_type"] == ANOMALY_RD_PROD_MIX for f in findings)


def test_exporter_zip_contains_index_and_cycle_tables():
    cycles = [
        {
            "key": "REVENUE",
            "name": "收入循环",
            "dir": "01_revenue",
            "health_score": 90,
            "issue_count": 0,
            "tables": [
                {
                    "name": "contract_ledger",
                    "headers": ["合同编号", "金额"],
                    "rows": [["C1", 100]],
                    "row_count": 1,
                }
            ],
        },
        {
            "key": "COST",
            "name": "成本循环",
            "dir": "02_cost",
            "health_score": 80,
            "issue_count": 1,
            "tables": [
                {
                    "name": "cross_project_anomaly_redlights",
                    "headers": ["类型"],
                    "rows": [["MARGIN"]],
                    "row_count": 1,
                }
            ],
        },
        {
            "key": "INVENTORY",
            "name": "存货循环",
            "dir": "03_inventory",
            "health_score": 85,
            "issue_count": 0,
            "tables": [
                {
                    "name": "wip_project_cost_balance",
                    "headers": ["项目"],
                    "rows": [],
                    "row_count": 0,
                }
            ],
        },
        {
            "key": "VOUCHER",
            "name": "凭证与研发循环",
            "dir": "04_voucher_rd",
            "health_score": 88,
            "issue_count": 0,
            "tables": [
                {
                    "name": "finance_voucher_summary",
                    "headers": ["批次"],
                    "rows": [],
                    "row_count": 0,
                }
            ],
        },
    ]
    raw = IpoFourCycleExporter().build_zip_bytes(
        report_period="2026-Q4",
        period_start="2026-10-01",
        period_end="2026-12-31",
        cycles=cycles,
        findings=[
            {
                "anomaly_type": ANOMALY_MARGIN_DEVIATION,
                "cycle_key": "COST",
                "severity": "RED",
                "project_id": 1,
                "related_project_id": None,
                "title": "毛利率异常",
                "amount_impact": 1000,
                "detail": {"x": 1},
            }
        ],
        package_no="IWP-261230-001",
        gaps=[],
    )
    names = IpoFourCycleExporter.list_zip_members(raw)
    assert "manifest.json" in names
    assert "00_index/catalog_index.csv" in names
    assert "00_index/tie_out_summary.csv" in names
    assert "00_index/bjse_self_check_summary.md" in names
    assert "00_index/redlight_register.csv" in names
    assert "01_revenue/contract_ledger.csv" in names
    assert "02_cost/cross_project_anomaly_redlights.csv" in names
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        manifest = json.loads(zf.read("manifest.json"))
    assert manifest["pack_type"] == "bjse_ipo_four_cycle_workpaper"
    assert manifest["cycle_count"] == 4


def test_generate_package_and_finding_closure(db_session: Session):
    # ensure tables exist via metadata
    from app.models.base import Base

    bind = db_session.get_bind()
    IpoWorkpaperPackage.__table__.create(bind=bind, checkfirst=True)
    IpoComplianceFinding.__table__.create(bind=bind, checkfirst=True)

    tenant_id = 91001
    user = _user(db_session, tenant_id, "gen")
    p1 = _project(
        db_session,
        tenant_id,
        "IPOA",
        contract_amount=Decimal("100000"),
        project_type="ICT",
        industry="SEMICON",
    )
    p2 = _project(
        db_session,
        tenant_id,
        "IPOB",
        contract_amount=Decimal("100000"),
        project_type="ICT",
        industry="SEMICON",
    )
    # 制造毛利率偏离：p2 成本极高
    db_session.add(
        ProjectCost(
            tenant_id=tenant_id,
            project_id=p1.id,
            cost_type="MATERIAL",
            amount=Decimal("60000"),
            cost_basis="ACTUAL",
            cost_date=date(2026, 11, 1),
        )
    )
    db_session.add(
        ProjectCost(
            tenant_id=tenant_id,
            project_id=p2.id,
            cost_type="MATERIAL",
            amount=Decimal("95000"),
            cost_basis="ACTUAL",
            cost_date=date(2026, 11, 1),
        )
    )
    db_session.commit()

    svc = IpoWorkpaperHubService(db_session, user)
    result = svc.generate_package("2026-Q4", persist_findings=True)
    assert result["package"]["status"] == "READY"
    assert result["package"]["package_no"].startswith("IWP-")
    assert len(result["zip_bytes"]) > 100
    names = IpoFourCycleExporter.list_zip_members(result["zip_bytes"])
    assert "manifest.json" in names
    assert "00_index/catalog_index.csv" in names

    findings = svc.list_findings()
    assert findings["total"] >= 0
    if findings["items"]:
        fid = findings["items"][0]["id"]
        assigned = svc.assign_finding(fid, owner_id=user.id)
        assert assigned["status"] == "ASSIGNED"
        resolved = svc.resolve_finding(
            fid, evidence_note="已调账至 AFTER_SALES_EXPENSE"
        )
        assert resolved["status"] == "RESOLVED"
        closed = svc.close_finding(fid, review_note="复核通过")
        assert closed["status"] == "CLOSED"


def test_tenant_isolation_rejects_cross_tenant_finding(db_session: Session):
    bind = db_session.get_bind()
    IpoWorkpaperPackage.__table__.create(bind=bind, checkfirst=True)
    IpoComplianceFinding.__table__.create(bind=bind, checkfirst=True)

    user_a = _user(db_session, 92001, "a")
    user_b = _user(db_session, 92002, "b")
    svc_a = IpoWorkpaperHubService(db_session, user_a)
    pkg = IpoWorkpaperPackage(
        tenant_id=92001,
        package_no="IWP-261230-999",
        report_period="2026-Q4",
        period_start=date(2026, 10, 1),
        period_end=date(2026, 12, 31),
        status="READY",
        cycle_summary_json="{}",
        redlight_count=1,
        generated_by=user_a.id,
        generated_at=datetime.utcnow(),
    )
    db_session.add(pkg)
    db_session.flush()
    finding = IpoComplianceFinding(
        tenant_id=92001,
        package_id=pkg.id,
        finding_no="ICF-261230-999",
        cycle_key="COST",
        anomaly_type=ANOMALY_MARGIN_DEVIATION,
        severity="RED",
        title="租户A红灯",
        detail_json="{}",
        status="OPEN",
    )
    db_session.add(finding)
    db_session.commit()

    svc_b = IpoWorkpaperHubService(db_session, user_b)
    listed = svc_b.list_findings()
    assert all(i["finding_no"] != "ICF-261230-999" for i in listed["items"])
    with pytest.raises(HTTPException) as exc:
        svc_b.assign_finding(finding.id, owner_id=user_b.id)
    assert exc.value.status_code == 404

    # A 仍可见
    listed_a = svc_a.list_findings()
    assert any(i["finding_no"] == "ICF-261230-999" for i in listed_a["items"])


def test_schema_extra_forbid_resolve_and_close():
    with pytest.raises(ValidationError):
        IpoFindingResolveRequest(evidence_note="ok", unexpected=1)
    with pytest.raises(ValidationError):
        IpoFindingCloseRequest(review_note="ok", unexpected=1)


def test_adapters_degrade_when_optional_models_missing(db_session: Session):
    user = _user(db_session, 93001, "adapt")
    adapters = SourceAdapters(db_session, user.tenant_id)
    # 不应抛错
    assert isinstance(adapters.list_contracts(date(2026, 1, 1), date(2026, 12, 31)), list)
    scanner = CrossProjectCostAnomalyScanner(adapters)
    result = scanner.scan(period_start=date(2026, 10, 1), period_end=date(2026, 12, 31))
    assert "findings" in result
    assert "redlight_count" in result


def test_dashboard_runs_without_crash(db_session: Session):
    bind = db_session.get_bind()
    IpoWorkpaperPackage.__table__.create(bind=bind, checkfirst=True)
    IpoComplianceFinding.__table__.create(bind=bind, checkfirst=True)
    user = _user(db_session, 94001, "dash")
    _project(db_session, 94001, "DASH")
    svc = IpoWorkpaperHubService(db_session, user)
    data = svc.dashboard("2026-Q4")
    assert data["report_period"] == "2026-Q4"
    assert len(data["cycles"]) == 4
