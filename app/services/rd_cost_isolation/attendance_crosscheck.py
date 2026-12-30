# -*- coding: utf-8 -*-
"""考勤-工时交叉硬校验引擎与 IPO 一致性核对表"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.models.rd_cost_isolation import (
    RdAttendanceRecord,
    RdTimesheetAttendanceException,
)
from app.models.timesheet import Timesheet
from app.schemas.rd_cost_isolation import (
    AttendanceConsistencyReport,
    AttendanceConsistencyRow,
    AttendanceCrossCheckResult,
    AttendanceMonthlyKpi,
)
from app.services.rd_cost_isolation.constants import (
    ATTENDANCE_BAN_STATUSES,
    ATTENDANCE_STATUS_HALF_LEAVE,
    DEFAULT_HALF_LEAVE_CAP,
    DEFAULT_OVER_HOURS_TOLERANCE,
    DEFAULT_RULE_SEVERITY,
    SEVERITY_BLOCK,
    SEVERITY_WARN,
    TIMESHEET_ACTIVE_STATUSES,
    tenant_filter,
    to_decimal,
)


class AttendanceCrossCheckMixin:
    """交叉硬校验与月度核对导出（依赖 AttendanceLedgerMixin 的辅助方法）"""

    db: Session
    tenant_id: int
    user_id: Optional[int]

    def _find_attendance(self, user_id: int, attendance_date: date) -> Optional[RdAttendanceRecord]:
        raise NotImplementedError

    def _approved_exception(
        self, user_id: int, attendance_date: date
    ) -> Optional[RdTimesheetAttendanceException]:
        raise NotImplementedError

    def list_attendance(self, **kwargs):
        raise NotImplementedError

    def _rule_severity(self, rule_code: str, overrides: Optional[Dict[str, str]] = None) -> str:
        mapping = dict(DEFAULT_RULE_SEVERITY)
        if overrides:
            mapping.update(
                {k: v for k, v in overrides.items() if v in (SEVERITY_BLOCK, SEVERITY_WARN)}
            )
        return mapping.get(rule_code, SEVERITY_BLOCK)

    def _sum_rd_hours(
        self,
        user_id: int,
        work_date: date,
        *,
        exclude_timesheet_id: Optional[int] = None,
        extra_hours: Decimal = Decimal("0"),
    ) -> Decimal:
        query = self.db.query(func.coalesce(func.sum(Timesheet.hours), 0)).filter(
            Timesheet.tenant_id == self.tenant_id,
            Timesheet.user_id == user_id,
            Timesheet.work_date == work_date,
            Timesheet.rd_project_id.isnot(None),
            Timesheet.status.in_(TIMESHEET_ACTIVE_STATUSES),
        )
        if exclude_timesheet_id is not None:
            query = query.filter(Timesheet.id != exclude_timesheet_id)
        return to_decimal(query.scalar()) + to_decimal(extra_hours)

    def validate_timesheet_attendance(
        self,
        *,
        user_id: int,
        work_date: date,
        hours: Decimal,
        exclude_timesheet_id: Optional[int] = None,
        severity_overrides: Optional[Dict[str, str]] = None,
    ) -> AttendanceCrossCheckResult:
        attendance = self._find_attendance(user_id, work_date)
        if not attendance:
            return AttendanceCrossCheckResult(
                allowed=True,
                blocked=False,
                severity=SEVERITY_WARN,
                rule_code="NO_ATTENDANCE",
                message="当日无考勤记录，跳过交叉硬校验（请及时导入考勤）",
                attendance_status=None,
                rd_hours=to_decimal(hours),
                effective_cap=None,
            )

        exception = self._approved_exception(user_id, work_date)
        if attendance.status in ATTENDANCE_BAN_STATUSES and not exception:
            severity = self._rule_severity("LEAVE_ABSENT", severity_overrides)
            msg = (
                f"考勤状态为 {attendance.status}（全天请假/缺卡），"
                "禁止填报研发工时；如确有现场驻场等特殊情况请先申请例外审批"
            )
            return self._blocked_or_warn(
                severity=severity,
                rule_code="LEAVE_ABSENT",
                message=msg,
                attendance=attendance,
                rd_hours=to_decimal(hours),
            )

        rd_hours = self._sum_rd_hours(
            user_id,
            work_date,
            exclude_timesheet_id=exclude_timesheet_id,
            extra_hours=hours,
        )
        if attendance.status == ATTENDANCE_STATUS_HALF_LEAVE and not exception:
            cap = DEFAULT_HALF_LEAVE_CAP
            if rd_hours > cap:
                severity = self._rule_severity("HALF_LEAVE", severity_overrides)
                return self._blocked_or_warn(
                    severity=severity,
                    rule_code="HALF_LEAVE",
                    message=f"半天请假当日研发工时上限为 {cap}h，当前累计 {rd_hours}h",
                    attendance=attendance,
                    rd_hours=rd_hours,
                    effective_cap=cap,
                )

        effective_cap = (
            to_decimal(attendance.effective_work_hours)
            + to_decimal(attendance.overtime_hours)
            + DEFAULT_OVER_HOURS_TOLERANCE
        )
        if not exception and rd_hours > effective_cap:
            severity = self._rule_severity("OVER_HOURS", severity_overrides)
            return self._blocked_or_warn(
                severity=severity,
                rule_code="OVER_HOURS",
                message=(
                    f"当日累计研发工时 {rd_hours}h 超过在岗+加班+容差上限 {effective_cap}h"
                ),
                attendance=attendance,
                rd_hours=rd_hours,
                effective_cap=effective_cap,
            )

        return AttendanceCrossCheckResult(
            allowed=True,
            blocked=False,
            severity=None,
            rule_code=None,
            message="考勤-工时交叉校验通过",
            attendance_status=attendance.status,
            rd_hours=rd_hours,
            effective_cap=effective_cap,
            exception_id=exception.id if exception else None,
        )

    def _blocked_or_warn(
        self,
        *,
        severity: str,
        rule_code: str,
        message: str,
        attendance: RdAttendanceRecord,
        rd_hours: Decimal,
        effective_cap: Optional[Decimal] = None,
    ) -> AttendanceCrossCheckResult:
        blocked = severity == SEVERITY_BLOCK
        return AttendanceCrossCheckResult(
            allowed=not blocked,
            blocked=blocked,
            severity=severity,
            rule_code=rule_code,
            message=message,
            attendance_status=attendance.status,
            rd_hours=rd_hours,
            effective_cap=effective_cap,
        )

    def assert_timesheet_attendance_allowed(
        self,
        *,
        user_id: int,
        work_date: date,
        hours: Decimal,
        exclude_timesheet_id: Optional[int] = None,
    ) -> AttendanceCrossCheckResult:
        result = self.validate_timesheet_attendance(
            user_id=user_id,
            work_date=work_date,
            hours=hours,
            exclude_timesheet_id=exclude_timesheet_id,
        )
        if result.blocked:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": result.message,
                    "rule_code": result.rule_code,
                    "severity": result.severity,
                    "attendance_status": result.attendance_status,
                },
            )
        return result

    def build_consistency_report(
        self,
        *,
        year: int,
        month: int,
        department_id: Optional[int] = None,
        rd_project_id: Optional[int] = None,
    ) -> AttendanceConsistencyReport:
        start, end = get_month_range_by_ym(year, month)
        attendance_rows = self.list_attendance(start_date=start, end_date=end)
        ts_query = tenant_filter(
            self.db.query(Timesheet),
            Timesheet,
            self.tenant_id,
        ).filter(
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
            Timesheet.rd_project_id.isnot(None),
            Timesheet.status.in_(TIMESHEET_ACTIVE_STATUSES),
        )
        if rd_project_id is not None:
            ts_query = ts_query.filter(Timesheet.rd_project_id == rd_project_id)
        timesheets = ts_query.all()

        att_by_key = {(r.user_id, r.attendance_date): r for r in attendance_rows}
        rd_by_key: Dict[tuple, Decimal] = {}
        rd_names = {}
        rd_departments = {}
        for ts in timesheets:
            key = (ts.user_id, ts.work_date)
            rd_by_key[key] = rd_by_key.get(key, Decimal("0")) + to_decimal(ts.hours)
            rd_names[key] = ts.user_name
            rd_departments.setdefault(key, set()).add(ts.department_id)

        # Resolve one historical department per employee-day before filtering either source.
        # Importing attendance with an omitted department must not remove an R&D claim.
        # Without recorded attendance ownership, only an unambiguous historical timesheet
        # department can assign the entire employee-day and its attendance hours.
        department_by_key = {}
        department_source_by_key = {}
        for key in set(att_by_key) | set(rd_by_key):
            att = att_by_key.get(key)
            if att is not None and att.department_id is not None:
                department_by_key[key] = att.department_id
                department_source_by_key[key] = "ATTENDANCE"
            else:
                candidates = rd_departments.get(key, set())
                if len(candidates) == 1 and None not in candidates:
                    department_by_key[key] = next(iter(candidates))
                    department_source_by_key[key] = "TIMESHEET"
                else:
                    # Unknown or conflicting historical departments stay visible in the
                    # unfiltered report; don't duplicate full-day attendance across departments.
                    department_by_key[key] = None
                    department_source_by_key[key] = "UNRESOLVED"

        keys = sorted(
            key
            for key, resolved_department in department_by_key.items()
            if department_id is None or resolved_department == department_id
        )
        att_keys = set(keys) & set(att_by_key)
        exceptions = (
            tenant_filter(
                self.db.query(RdTimesheetAttendanceException),
                RdTimesheetAttendanceException,
                self.tenant_id,
            )
            .filter(
                RdTimesheetAttendanceException.attendance_date >= start,
                RdTimesheetAttendanceException.attendance_date <= end,
            )
            .all()
        )
        approved_exc = {
            (e.user_id, e.attendance_date) for e in exceptions if e.status == "APPROVED"
        }

        rows: List[AttendanceConsistencyRow] = []
        attendance_hours_total = Decimal("0")
        rd_hours_total = Decimal("0")
        for user_id, day in keys:
            att = att_by_key.get((user_id, day))
            rd_hours = rd_by_key.get((user_id, day), Decimal("0"))
            att_hours = to_decimal(att.effective_work_hours) if att else Decimal("0")
            ot_hours = to_decimal(att.overtime_hours) if att else Decimal("0")
            status = att.status if att else None
            reasons: List[str] = []
            has_exc = (user_id, day) in approved_exc
            if status in ATTENDANCE_BAN_STATUSES and rd_hours > 0 and not has_exc:
                reasons.append("全天请假/缺卡仍填报研发工时")
            if (
                status == ATTENDANCE_STATUS_HALF_LEAVE
                and rd_hours > DEFAULT_HALF_LEAVE_CAP
                and not has_exc
            ):
                reasons.append("半天请假超上限")
            cap = att_hours + ot_hours + DEFAULT_OVER_HOURS_TOLERANCE
            if att and rd_hours > cap and not has_exc:
                reasons.append("超在岗时长")
            if (user_id, day) not in rd_by_key:
                verification_status = "NOT_APPLICABLE"
                verification_note = "无研发工时申报"
            elif att is None:
                verification_status = "PENDING"
                verification_note = "缺少考勤记录，待核验"
            elif has_exc:
                verification_status = "APPROVED_EXCEPTION"
                verification_note = "已审批例外，单列不计普通通过"
            elif reasons:
                verification_status = "ANOMALY"
                verification_note = None
            else:
                verification_status = "PASS"
                verification_note = None
            attendance_hours_total += att_hours + ot_hours
            rd_hours_total += rd_hours
            rows.append(
                AttendanceConsistencyRow(
                    user_id=user_id,
                    employee_name=(att.employee_name if att else None) or rd_names.get((user_id, day)),
                    department_id=department_by_key[(user_id, day)],
                    department_source=department_source_by_key[(user_id, day)],
                    attendance_date=day,
                    attendance_status=status,
                    attendance_hours=att_hours + ot_hours if att is not None else None,
                    rd_hours=rd_hours,
                    diff_hours=rd_hours - (att_hours + ot_hours) if att is not None else None,
                    verification_status=verification_status,
                    verification_note=verification_note,
                    anomaly_reasons=reasons,
                    has_approved_exception=has_exc,
                )
            )

        counts = {
            status: sum(row.verification_status == status for row in rows)
            for status in ("PASS", "ANOMALY", "PENDING", "APPROVED_EXCEPTION")
        }
        total = sum(counts.values())
        checked = total - counts["PENDING"]
        exception_total = len(exceptions)
        approved_total = sum(1 for e in exceptions if e.status == "APPROVED")
        approval_rate = (
            round(approved_total / exception_total * 100, 2) if exception_total else 0.0
        )
        return AttendanceConsistencyReport(
            year=year,
            month=month,
            department_id=department_id,
            rd_project_id=rd_project_id,
            attendance_hours_total=attendance_hours_total if att_keys else None,
            attendance_hours_total_is_partial=bool(counts["PENDING"]),
            rd_hours_total=rd_hours_total,
            diff_hours_total=(
                rd_hours_total - attendance_hours_total if total and not counts["PENDING"] else None
            ),
            total_count=total,
            checked_count=checked,
            pass_count=counts["PASS"],
            anomaly_count=counts["ANOMALY"],
            pending_count=counts["PENDING"],
            approved_exception_count=counts["APPROVED_EXCEPTION"],
            coverage_rate=round(checked / total * 100, 2) if total else None,
            pass_rate=round(counts["PASS"] / checked * 100, 2) if checked else None,
            exception_count=exception_total,
            exception_approval_rate=approval_rate,
            rows=rows,
        )

    def export_consistency_csv(
        self,
        *,
        year: int,
        month: int,
        department_id: Optional[int] = None,
        rd_project_id: Optional[int] = None,
    ) -> str:
        report = self.build_consistency_report(
            year=year,
            month=month,
            department_id=department_id,
            rd_project_id=rd_project_id,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "user_id",
                "employee_name",
                "department_id",
                "attendance_date",
                "attendance_status",
                "attendance_hours",
                "rd_hours",
                "diff_hours",
                "anomaly_reasons",
                "has_approved_exception",
                "verification_status",
                "verification_note",
                "department_source",
            ]
        )
        for row in report.rows:
            writer.writerow(
                [
                    row.user_id,
                    row.employee_name or "",
                    row.department_id or "",
                    row.attendance_date.isoformat(),
                    row.attendance_status or "",
                    str(row.attendance_hours) if row.attendance_hours is not None else "",
                    str(row.rd_hours),
                    str(row.diff_hours) if row.diff_hours is not None else "",
                    ";".join(row.anomaly_reasons),
                    "Y" if row.has_approved_exception else "N",
                    row.verification_status,
                    row.verification_note or "",
                    row.department_source,
                ]
            )
        writer.writerow([])
        writer.writerow(
            [
                "SUMMARY",
                f"{year}-{month:02d}",
                f"attendance_total={report.attendance_hours_total if report.attendance_hours_total is not None else '无数据'}",
                f"attendance_total_is_partial={report.attendance_hours_total_is_partial}",
                f"rd_total={report.rd_hours_total}",
                f"diff={report.diff_hours_total if report.diff_hours_total is not None else ('待核验' if report.total_count else '无数据')}",
                f"rd_employee_days={report.total_count}",
                f"checked={report.checked_count}",
                f"passed={report.pass_count}",
                f"pending={report.pending_count}",
                f"approved_exception={report.approved_exception_count}",
                f"coverage_rate={str(report.coverage_rate) + '%' if report.coverage_rate is not None else '无数据'}",
                f"pass_rate={str(report.pass_rate) + '%' if report.pass_rate is not None else ('无可核验证据' if report.total_count else '无数据')}",
                f"anomaly={report.anomaly_count}",
                f"exception_rate={report.exception_approval_rate}%",
            ]
        )
        return buf.getvalue()

    def get_attendance_monthly_kpi(self, year: int, month: int) -> AttendanceMonthlyKpi:
        report = self.build_consistency_report(year=year, month=month)
        pending = (
            tenant_filter(
                self.db.query(func.count(RdTimesheetAttendanceException.id)),
                RdTimesheetAttendanceException,
                self.tenant_id,
            )
            .filter(RdTimesheetAttendanceException.status == "PENDING")
            .scalar()
            or 0
        )
        return AttendanceMonthlyKpi(
            year=year,
            month=month,
            total_count=report.total_count,
            checked_count=report.checked_count,
            pass_count=report.pass_count,
            pending_count=report.pending_count,
            approved_exception_count=report.approved_exception_count,
            coverage_rate=report.coverage_rate,
            pass_rate=report.pass_rate,
            anomaly_count=report.anomaly_count,
            blocked_rule_hint="LEAVE_ABSENT/OVER_HOURS/HALF_LEAVE default BLOCK",
            pending_exception_count=int(pending),
            exception_approval_rate=report.exception_approval_rate,
        )
