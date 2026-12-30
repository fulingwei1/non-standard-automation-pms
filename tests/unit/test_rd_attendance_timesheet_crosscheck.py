# -*- coding: utf-8 -*-
"""IPO 考勤与研发工时交叉硬校验单测"""

import csv
import io
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.rd_project import RdProject
from app.models.tenant import Tenant
from app.models.timesheet import Timesheet
from app.models.user import User
from app.schemas.rd_cost_isolation import (
    AttendanceExceptionAction,
    AttendanceExceptionCreate,
    AttendanceImportItem,
)
from app.services.rd_cost_isolation_service import RdCostIsolationService


@pytest.fixture
def tenants(db_session):
    t1 = Tenant(tenant_code="ATT-T1", tenant_name="考勤租户一", status="ACTIVE")
    t2 = Tenant(tenant_code="ATT-T2", tenant_name="考勤租户二", status="ACTIVE")
    db_session.add_all([t1, t2])
    db_session.commit()
    db_session.refresh(t1)
    db_session.refresh(t2)
    return t1, t2


def _user(db_session, tenant, name):
    u = User(
        tenant_id=tenant.id,
        username=f"{name}-{uuid4().hex[:6]}",
        password_hash="x",
        real_name=name,
        is_active=True,
    )
    db_session.add(u)
    db_session.flush()
    return u


def _rd_project(db_session, tenant):
    rd = RdProject(
        tenant_id=tenant.id,
        project_no=f"RD{uuid4().hex[:8]}",
        project_name="交叉校验课题",
        category_type="SELF",
        initiation_date=date(2026, 1, 1),
        status="IN_PROGRESS",
        approval_status="APPROVED",
    )
    db_session.add(rd)
    db_session.flush()
    return rd


def _timesheet(db_session, tenant, user, rd, work_date, hours, status="DRAFT"):
    ts = Timesheet(
        tenant_id=tenant.id,
        timesheet_no=f"TS-{uuid4().hex[:10]}",
        user_id=user.id,
        user_name=user.real_name,
        work_date=work_date,
        hours=Decimal(str(hours)),
        overtime_type="NORMAL",
        status=status,
        rd_project_id=rd.id,
        project_name=rd.project_name,
        created_by=user.id,
    )
    db_session.add(ts)
    db_session.flush()
    return ts


@pytest.fixture
def ctx(db_session, tenants):
    t1, t2 = tenants
    u1 = _user(db_session, t1, "研发甲")
    u2 = _user(db_session, t1, "审批乙")
    u_other = _user(db_session, t2, "他租户")
    rd = _rd_project(db_session, t1)
    db_session.commit()
    svc = RdCostIsolationService(db=db_session, tenant_id=t1.id, user_id=u1.id)
    return {
        "db": db_session,
        "t1": t1,
        "t2": t2,
        "u1": u1,
        "u2": u2,
        "u_other": u_other,
        "rd": rd,
        "svc": svc,
    }


class TestAttendanceImport:
    def test_json_import_and_list(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 1)
        result = svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    employee_name="研发甲",
                    effective_work_hours=Decimal("8"),
                    overtime_hours=Decimal("1"),
                    status="NORMAL",
                )
            ],
            source="MANUAL",
        )
        assert result.created == 1
        rows = svc.list_attendance(user_id=ctx["u1"].id, start_date=day, end_date=day)
        assert len(rows) == 1
        assert rows[0].overtime_hours == Decimal("1")

    def test_csv_import(self, ctx):
        svc = ctx["svc"]
        csv_text = (
            "user_id,attendance_date,effective_work_hours,overtime_hours,status,employee_name\n"
            f"{ctx['u1'].id},2026-12-02,7.5,0.5,NORMAL,研发甲\n"
        )
        result = svc.import_attendance_csv(csv_text)
        assert result.total == 1
        rows = svc.list_attendance(start_date=date(2026, 12, 2), end_date=date(2026, 12, 2))
        assert rows[0].effective_work_hours == Decimal("7.5")


class TestHardRules:
    def test_leave_blocks_timesheet(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 3)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("0"),
                    status="LEAVE",
                )
            ]
        )
        result = svc.validate_timesheet_attendance(
            user_id=ctx["u1"].id,
            work_date=day,
            hours=Decimal("2"),
        )
        assert result.blocked is True
        assert result.rule_code == "LEAVE_ABSENT"
        with pytest.raises(HTTPException) as exc:
            svc.assert_timesheet_attendance_allowed(
                user_id=ctx["u1"].id,
                work_date=day,
                hours=Decimal("2"),
            )
        assert exc.value.status_code == 400

    def test_absent_blocks_timesheet(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 4)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("0"),
                    status="ABSENT",
                )
            ]
        )
        result = svc.validate_timesheet_attendance(
            user_id=ctx["u1"].id, work_date=day, hours=Decimal("1")
        )
        assert result.blocked is True
        assert "缺卡" in result.message or result.rule_code == "LEAVE_ABSENT"

    def test_over_hours_across_projects(self, ctx):
        svc = ctx["svc"]
        db = ctx["db"]
        day = date(2026, 12, 5)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("8"),
                    overtime_hours=Decimal("0"),
                    status="NORMAL",
                )
            ]
        )
        rd2 = _rd_project(db, ctx["t1"])
        _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], day, "5")
        _timesheet(db, ctx["t1"], ctx["u1"], rd2, day, "3")
        db.commit()
        # 已有 8h，再报 1h 超过 8+0+0.5
        result = svc.validate_timesheet_attendance(
            user_id=ctx["u1"].id, work_date=day, hours=Decimal("1")
        )
        assert result.blocked is True
        assert result.rule_code == "OVER_HOURS"

    def test_half_leave_cap(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 6)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("4"),
                    status="HALF_LEAVE",
                )
            ]
        )
        result = svc.validate_timesheet_attendance(
            user_id=ctx["u1"].id, work_date=day, hours=Decimal("4.5")
        )
        assert result.blocked is True
        assert result.rule_code == "HALF_LEAVE"

    def test_exception_release_requires_other_approver(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 7)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("0"),
                    status="LEAVE",
                )
            ]
        )
        # 填报人发起例外
        exc_row = svc.create_attendance_exception(
            AttendanceExceptionCreate(
                user_id=ctx["u1"].id,
                attendance_date=day,
                reason="现场驻场忘打卡",
                exception_type="ON_SITE",
                requested_hours=Decimal("6"),
            )
        )
        assert exc_row.status == "PENDING"

        # 自我审批应失败
        with pytest.raises(HTTPException) as self_exc:
            svc.approve_attendance_exception(
                exc_row.id, AttendanceExceptionAction(approval_notes="自批")
            )
        assert "不能是填报人" in str(self_exc.value.detail)

        # 另一人审批放行
        approver = RdCostIsolationService(
            db=ctx["db"], tenant_id=ctx["t1"].id, user_id=ctx["u2"].id
        )
        approved = approver.approve_attendance_exception(
            exc_row.id, AttendanceExceptionAction(approval_notes="情况属实")
        )
        assert approved.status == "APPROVED"
        assert approved.approved_by == ctx["u2"].id

        result = svc.validate_timesheet_attendance(
            user_id=ctx["u1"].id, work_date=day, hours=Decimal("6")
        )
        assert result.blocked is False
        assert result.allowed is True


class TestConsistencyReport:
    def test_monthly_report_and_csv(self, ctx):
        svc = ctx["svc"]
        db = ctx["db"]
        day = date(2026, 12, 8)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    employee_name="研发甲",
                    department_id=1,
                    effective_work_hours=Decimal("8"),
                    status="NORMAL",
                )
            ]
        )
        _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], day, "9", status="APPROVED")
        db.commit()

        report = svc.build_consistency_report(year=2026, month=12, department_id=1)
        assert report.anomaly_count >= 1
        assert report.rd_hours_total >= Decimal("9")
        csv_text = svc.export_consistency_csv(year=2026, month=12)
        assert "user_id" in csv_text
        assert "SUMMARY" in csv_text
        kpi = svc.get_attendance_monthly_kpi(2026, 12)
        assert kpi.anomaly_count >= 1
        assert kpi.checked_count >= 1


    def test_missing_attendance_is_pending_not_a_pass(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 10)
        _timesheet(ctx["db"], ctx["t1"], ctx["u1"], ctx["rd"], day, "6")
        ctx["db"].commit()
        report = svc.build_consistency_report(year=2026, month=12)
        assert report.total_count == report.pending_count == 1
        assert report.checked_count == report.pass_count == report.anomaly_count == 0
        assert report.coverage_rate == 0 and report.pass_rate is None
        assert report.rd_hours_total == Decimal("6")
        row = report.rows[0]
        assert row.verification_status == "PENDING"
        assert row.rd_hours == Decimal("6")
        assert row.attendance_hours is None and row.diff_hours is None
        assert report.attendance_hours_total is None
        assert report.attendance_hours_total_is_partial
        assert report.diff_hours_total is None
        kpi = svc.get_attendance_monthly_kpi(2026, 12)
        assert kpi.coverage_rate == 0 and kpi.pass_rate is None
        csv_text = svc.export_consistency_csv(year=2026, month=12)
        detail = next(csv.DictReader(io.StringIO(csv_text)))
        assert detail["verification_status"] == "PENDING"
        assert detail["attendance_hours"] == detail["diff_hours"] == ""
        assert Decimal(detail["rd_hours"]) == Decimal("6")
        assert "pending=1" in csv_text

        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=day,
                                 effective_work_hours=Decimal("8"), status="NORMAL")
        ])
        resolved = svc.get_attendance_monthly_kpi(2026, 12)
        assert resolved.total_count == resolved.checked_count == resolved.pass_count == 1
        assert resolved.pending_count == 0
        assert resolved.coverage_rate == resolved.pass_rate == 100

    def test_department_scope_does_not_create_false_missing_rows(self, ctx):
        svc = ctx["svc"]
        db = ctx["db"]
        matched, missing = date(2026, 12, 15), date(2026, 12, 16)
        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=matched,
                                 department_id=2, effective_work_hours=Decimal("8"),
                                 status="NORMAL")
        ])
        _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], matched, "6").department_id = 2
        _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], missing, "6").department_id = 1
        db.commit()
        report = svc.build_consistency_report(year=2026, month=12, department_id=1)
        assert report.total_count == report.pending_count == 1
        assert report.rows[0].attendance_date == missing
        assert report.rows[0].department_id == 1
        other = svc.build_consistency_report(year=2026, month=12, department_id=2)
        assert other.total_count == other.pass_count == 1
        assert other.pending_count == 0

    def test_department_fallback_is_stable_after_attendance_import(self, ctx):
        svc = ctx["svc"]
        db = ctx["db"]
        day = date(2026, 12, 17)
        # One employee-day can have multiple R&D records; preserve the full six hours.
        for hours in ("2", "4"):
            ts = _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], day, hours)
            ts.department_id = 1
        db.commit()

        before = svc.build_consistency_report(year=2026, month=12, department_id=1)
        assert before.total_count == before.pending_count == 1
        assert before.rd_hours_total == Decimal("6")
        assert before.rows[0].department_source == "TIMESHEET"

        # This is the ordinary CSV template: no department column.
        svc.import_attendance_csv(
            "user_id,attendance_date,effective_work_hours,status\n"
            f"{ctx['u1'].id},2026-12-17,8,NORMAL\n"
        )
        after = svc.build_consistency_report(year=2026, month=12, department_id=1)
        assert after.total_count == after.checked_count == after.pass_count == 1
        assert after.pending_count == 0
        assert after.rd_hours_total == Decimal("6")
        assert after.attendance_hours_total == Decimal("8")
        assert after.diff_hours_total == Decimal("-2")
        assert after.coverage_rate == after.pass_rate == 100
        assert after.rows[0].department_id == 1
        assert after.rows[0].department_source == "TIMESHEET"
        unfiltered = svc.build_consistency_report(year=2026, month=12)
        assert unfiltered.rows == after.rows
        unrelated = svc.build_consistency_report(year=2026, month=12, department_id=2)
        assert unrelated.total_count == 0
        detail = next(csv.DictReader(io.StringIO(svc.export_consistency_csv(
            year=2026, month=12, department_id=1
        ))))
        assert detail["department_id"] == "1"
        assert detail["department_source"] == "TIMESHEET"
        assert Decimal(detail["rd_hours"]) == Decimal("6")
        assert Decimal(detail["attendance_hours"]) == Decimal("8")

    @pytest.mark.parametrize("department_ids", [(1, 2), (1, None), (None, None)])
    def test_unresolved_department_stays_in_unfiltered_report(self, ctx, department_ids):
        svc = ctx["svc"]
        db = ctx["db"]
        day = date(2026, 12, 18)
        for dept in department_ids:
            ts = _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], day, "3")
            ts.department_id = dept
        db.commit()
        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=day,
                                 effective_work_hours=Decimal("8"), status="NORMAL")
        ])
        report = svc.build_consistency_report(year=2026, month=12)
        assert report.total_count == 1 and report.rd_hours_total == Decimal("6")
        assert report.rows[0].department_id is None
        assert report.rows[0].department_source == "UNRESOLVED"
        for dept in (1, 2):
            filtered = svc.build_consistency_report(year=2026, month=12, department_id=dept)
            assert filtered.total_count == 0 and filtered.attendance_hours_total is None
        # An explicit attendance report department resolves the whole employee-day.
        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=day,
                                 department_id=2, effective_work_hours=Decimal("8"), status="NORMAL")
        ])
        resolved = svc.build_consistency_report(year=2026, month=12, department_id=2)
        assert resolved.rows[0].department_source == "ATTENDANCE"
        assert resolved.rd_hours_total == Decimal("6")
        assert resolved.attendance_hours_total == Decimal("8")

    def test_empty_month_and_attendance_only_do_not_count(self, ctx):
        svc = ctx["svc"]
        empty = svc.get_attendance_monthly_kpi(2026, 12)
        assert empty.total_count == empty.checked_count == empty.pass_count == 0
        assert empty.coverage_rate is None and empty.pass_rate is None
        assert "pass_rate=无数据" in svc.export_consistency_csv(year=2026, month=12)
        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=date(2026, 12, 1),
                                 effective_work_hours=Decimal("8"), status="NORMAL")
        ])
        report = svc.build_consistency_report(year=2026, month=12)
        assert report.rows[0].verification_status == "NOT_APPLICABLE"
        assert report.total_count == 0 and report.pass_rate is None

    def test_mixed_day_coverage_and_approved_exception(self, ctx):
        svc = ctx["svc"]
        db = ctx["db"]
        days = [date(2026, 12, n) for n in (11, 12, 13, 14)]
        svc.upsert_attendance_records([
            AttendanceImportItem(user_id=ctx["u1"].id, attendance_date=day,
                                 effective_work_hours=Decimal("8"), status="NORMAL")
            for day in (days[0], days[1], days[3])
        ])
        for day, hours in zip(days[:3], ("6", "10", "6")):
            _timesheet(db, ctx["t1"], ctx["u1"], ctx["rd"], day, hours)
        db.commit()
        kpi = svc.get_attendance_monthly_kpi(2026, 12)
        assert (kpi.total_count, kpi.checked_count, kpi.pass_count, kpi.anomaly_count, kpi.pending_count) == (3, 2, 1, 1, 1)
        assert kpi.coverage_rate == 66.67 and kpi.pass_rate == 50
        exc = svc.create_attendance_exception(AttendanceExceptionCreate(
            user_id=ctx["u1"].id, attendance_date=days[1], reason="经核实的例外",
            exception_type="ON_SITE", requested_hours=Decimal("10")))
        approver = RdCostIsolationService(db=db, tenant_id=ctx["t1"].id, user_id=ctx["u2"].id)
        approver.approve_attendance_exception(exc.id, AttendanceExceptionAction(approval_notes="核实"))
        updated = svc.get_attendance_monthly_kpi(2026, 12)
        assert (updated.pass_count, updated.anomaly_count, updated.approved_exception_count, updated.pending_count) == (1, 0, 1, 1)
        assert updated.pass_rate == 50


class TestTenantIsolation:
    def test_other_tenant_cannot_see_attendance(self, ctx):
        svc = ctx["svc"]
        day = date(2026, 12, 9)
        svc.upsert_attendance_records(
            [
                AttendanceImportItem(
                    user_id=ctx["u1"].id,
                    attendance_date=day,
                    effective_work_hours=Decimal("8"),
                    status="NORMAL",
                )
            ]
        )
        other = RdCostIsolationService(
            db=ctx["db"], tenant_id=ctx["t2"].id, user_id=ctx["u_other"].id
        )
        assert other.list_attendance(start_date=day, end_date=day) == []
        report = other.build_consistency_report(year=2026, month=12)
        assert report.rows == []
        assert report.anomaly_count == 0
