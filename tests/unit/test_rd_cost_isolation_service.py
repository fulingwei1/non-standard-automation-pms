# -*- coding: utf-8 -*-
"""研发成本硬隔离服务单测（ZG-088/145/146/160/161）"""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models.rd_cost_isolation import RdBoundaryInterceptLog
from app.models.tenant import Tenant
from app.schemas.rd_cost_isolation import (
    BoundaryRuleCreate,
    CostPostingAttempt,
    ExpenseReclassCreate,
    KeywordRuleCreate,
    ProjectClassificationCreate,
    SpinoffApprovalCreate,
    TimesheetCleanRequest,
    TimesheetScanItem,
)
from app.services.rd_cost_isolation_service import RdCostIsolationService


@pytest.fixture
def tenants(db_session):
    t1 = Tenant(tenant_code="RDISO-T1", tenant_name="租户一", status="ACTIVE")
    t2 = Tenant(tenant_code="RDISO-T2", tenant_name="租户二", status="ACTIVE")
    db_session.add_all([t1, t2])
    db_session.commit()
    db_session.refresh(t1)
    db_session.refresh(t2)
    return t1, t2


@pytest.fixture
def svc(db_session, tenants):
    t1, _ = tenants
    return RdCostIsolationService(db=db_session, tenant_id=t1.id, user_id=1)


@pytest.fixture
def customized_project(svc):
    signed = datetime.now() - timedelta(days=1)
    return svc.create_classification(
        ProjectClassificationCreate(
            project_code="PJ-CUSTOM-001",
            project_name="客户定制检测线",
            classification="CUSTOMER_CUSTOMIZED",
            order_signed_at=signed,
            contract_cutoff_date=signed.date(),
            linked_contract_no="HT-2026-001",
        )
    )


class TestBoundaryIntercept:
    def test_hard_intercept_after_order_signed(self, svc, customized_project):
        result = svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-CUSTOM-001",
                attempt_type="TIMESHEET",
                amount=Decimal("1200.00"),
                attempted_account="6604",
                attempt_at=datetime.now(),
                source_ref="TS-001",
                description="现场调试工时",
            )
        )
        assert result.intercepted is True
        assert result.allowed is False
        assert result.forced_account == "1471/5001"
        assert result.log_id is not None
        assert result.requires_spinoff_approval is True

    def test_allow_before_order_signed(self, svc, customized_project):
        before = customized_project.order_signed_at - timedelta(hours=2)
        result = svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-CUSTOM-001",
                attempt_type="MATERIAL",
                amount=Decimal("500"),
                attempted_account="6604",
                attempt_at=before,
            )
        )
        assert result.intercepted is False
        assert result.allowed is True

    def test_platform_rd_not_intercepted(self, svc):
        svc.create_classification(
            ProjectClassificationCreate(
                project_code="PJ-PLATFORM-001",
                project_name="平台算法库",
                classification="PLATFORM_RD",
            )
        )
        result = svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-PLATFORM-001",
                attempt_type="EXPENSE",
                amount=Decimal("800"),
                attempted_account="6604",
                attempt_at=datetime.now(),
            )
        )
        assert result.intercepted is False
        assert result.allowed is True

    def test_intercept_log_immutable(self, svc, customized_project, db_session):
        result = svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-CUSTOM-001",
                attempt_type="OUTSOURCING",
                amount=Decimal("3000"),
                attempted_account="5301",
                attempt_at=datetime.now(),
            )
        )
        with pytest.raises(HTTPException) as exc:
            svc.update_intercept_log_forbidden(result.log_id)
        assert exc.value.status_code == 403
        log = db_session.query(RdBoundaryInterceptLog).get(result.log_id)
        assert log.is_immutable is True


class TestSpinoffApproval:
    def test_approved_spinoff_bypasses_intercept(self, svc, customized_project):
        approval = svc.create_spinoff(
            SpinoffApprovalCreate(
                classification_id=customized_project.id,
                title="视觉共性算法剥离",
                technical_review_basis="技术评审会纪要 TR-2026-09",
                amount=Decimal("15000"),
            )
        )
        approved = svc.approve_spinoff(approval.id, finance_notes="财务复核通过")
        assert approved.status == "APPROVED"

        result = svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-CUSTOM-001",
                attempt_type="TIMESHEET",
                amount=Decimal("2000"),
                attempted_account="6604",
                attempt_at=datetime.now(),
                spinoff_approval_id=approved.id,
            )
        )
        assert result.allowed is True
        assert result.intercepted is False

    def test_spinoff_requires_technical_basis(self, svc, customized_project):
        with pytest.raises(HTTPException):
            svc.create_spinoff(
                SpinoffApprovalCreate(
                    classification_id=customized_project.id,
                    title="无依据",
                    technical_review_basis="   ",
                    amount=Decimal("1"),
                )
            )


class TestTimesheetCompliance:
    def test_scan_hits_non_rd_keywords(self, svc):
        hits = svc.scan_timesheets(
            [
                TimesheetScanItem(
                    timesheet_ref="TS-A1",
                    employee_name="张三",
                    hours=Decimal("8"),
                    description="陪客户做安装调试并处理售后客诉",
                ),
                TimesheetScanItem(
                    timesheet_ref="TS-A2",
                    employee_name="李四",
                    hours=Decimal("4"),
                    description="完成算法原型验证实验",
                ),
            ]
        )
        assert len(hits) == 1
        assert hits[0].timesheet_ref == "TS-A1"
        assert "售后" in (hits[0].hit_keywords or "")
        assert hits[0].status == "HIT"
        assert hits[0].v1_snapshot is not None

    def test_clean_reclassify_with_v1_v2_diff(self, svc):
        hits = svc.scan_timesheets(
            [
                TimesheetScanItem(
                    timesheet_ref="TS-B1",
                    hours=Decimal("6"),
                    description="现场维修与发货打包",
                )
            ]
        )
        cleaned = svc.clean_timesheets(
            TimesheetCleanRequest(
                check_ids=[hits[0].id],
                action="RECLASSIFY",
                target_reclass="CONTRACT_FULFILLMENT",
            )
        )
        assert cleaned[0].status == "RECLASSIFIED"
        assert cleaned[0].v1_snapshot is not None
        assert cleaned[0].v2_snapshot is not None
        assert "CONTRACT_FULFILLMENT" in cleaned[0].v2_snapshot

    def test_custom_keyword_rule(self, svc):
        svc.create_keyword_rule(
            KeywordRuleCreate(
                keyword="驻场陪跑",
                target_reclass="SELLING",
            )
        )
        hits = svc.scan_timesheets(
            [
                TimesheetScanItem(
                    timesheet_ref="TS-C1",
                    hours=Decimal("2"),
                    description="客户驻场陪跑支持",
                )
            ]
        )
        assert len(hits) == 1
        assert hits[0].suggested_reclass == "SELLING"


class TestExpenseReclassification:
    def test_customer_delivery_journal(self, svc):
        row = svc.create_expense_reclass(
            ExpenseReclassCreate(
                expense_ref="BX-001",
                employee_name="王五",
                amount=Decimal("3500.50"),
                expense_type="TRAVEL",
                original_account="6604",
                expense_nature="CUSTOMER_DELIVERY",
            )
        )
        assert row.suggested_debit_account == "1471"
        assert row.suggested_credit_account == "6604"
        assert "合同履约成本" in (row.journal_suggestion or "")
        assert row.before_rd_amount == Decimal("3500.50")
        assert row.after_rd_amount == Decimal("0")

    def test_mismatch_to_prod_journal(self, svc):
        row = svc.create_expense_reclass(
            ExpenseReclassCreate(
                expense_ref="BX-002",
                amount=Decimal("800"),
                original_account="5001",
                expense_nature="MISMATCH_TO_PROD",
            )
        )
        assert row.suggested_debit_account == "6604"
        assert row.suggested_credit_account == "5001"
        processed = svc.process_expense_reclass(row.id, "RECLASSIFY")
        assert processed.status == "RECLASSIFIED"

    def test_mismatch_to_rd_requires_rd_account(self, svc):
        with pytest.raises(HTTPException):
            svc.create_expense_reclass(
                ExpenseReclassCreate(
                    expense_ref="BX-003",
                    amount=Decimal("100"),
                    original_account="5001",
                    expense_nature="MISMATCH_TO_RD",
                )
            )


class TestDashboardAndExport:
    def test_dashboard_and_csv_export(self, svc, customized_project):
        svc.check_and_intercept(
            CostPostingAttempt(
                project_code="PJ-CUSTOM-001",
                attempt_type="EXPENSE",
                amount=Decimal("1000"),
                attempted_account="6604",
                attempt_at=datetime.now(),
            )
        )
        svc.scan_timesheets(
            [
                TimesheetScanItem(
                    timesheet_ref="TS-D1",
                    hours=Decimal("3"),
                    description="日常行政培训整理",
                )
            ]
        )
        exp = svc.create_expense_reclass(
            ExpenseReclassCreate(
                expense_ref="BX-D1",
                amount=Decimal("2000"),
                original_account="6604",
                expense_nature="MISMATCH_TO_RD",
            )
        )
        svc.process_expense_reclass(exp.id, "RECLASSIFY")

        dash = svc.get_dashboard()
        assert dash.intercept_count >= 1
        assert dash.timesheet_hit_count >= 1
        assert dash.expense_reclass_amount == Decimal("2000")
        assert dash.customized_project_count >= 1

        csv_text = svc.export_audit_csv()
        assert "dashboard" in csv_text
        assert "intercept" in csv_text
        pack = svc.export_audit_pack()
        assert pack.tenant_id == svc.tenant_id
        assert len(pack.intercept_logs) >= 1


class TestTenantIsolation:
    def test_tenant_cannot_see_other_tenant_data(self, db_session, tenants, svc):
        t1, t2 = tenants
        svc.create_boundary_rule(
            BoundaryRuleCreate(
                rule_code="R1",
                rule_name="定制化边界",
                project_type="CUSTOMER_CUSTOMIZED",
            )
        )
        svc.create_classification(
            ProjectClassificationCreate(
                project_code="PJ-T1-ONLY",
                project_name="租户一项目",
                classification="CUSTOMER_CUSTOMIZED",
                order_signed_at=datetime.now() - timedelta(days=1),
            )
        )

        other = RdCostIsolationService(db=db_session, tenant_id=t2.id, user_id=2)
        assert other.list_boundary_rules() == []
        assert other.list_classifications() == []
        # 租户二同名项目可独立创建
        other.create_classification(
            ProjectClassificationCreate(
                project_code="PJ-T1-ONLY",
                project_name="租户二同名项目",
                classification="PLATFORM_RD",
            )
        )
        assert len(other.list_classifications()) == 1
        assert len(svc.list_classifications()) == 1
