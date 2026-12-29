# -*- coding: utf-8 -*-
"""考勤台账导入/查询与例外审批留痕"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.rd_cost_isolation import (
    RdAttendanceRecord,
    RdTimesheetAttendanceException,
)
from app.models.user import User
from app.schemas.rd_cost_isolation import (
    AttendanceExceptionAction,
    AttendanceExceptionCreate,
    AttendanceImportItem,
    AttendanceImportResult,
)
from app.services.rd_cost_isolation.constants import (
    ATTENDANCE_SOURCES,
    ATTENDANCE_STATUSES,
    tenant_filter,
    to_decimal,
)


class AttendanceLedgerMixin:
    """考勤台账与例外审批 CRUD"""

    db: Session
    tenant_id: int
    user_id: Optional[int]

    def upsert_attendance_records(
        self,
        items: Sequence[AttendanceImportItem],
        source: str = "MANUAL",
    ) -> AttendanceImportResult:
        if source not in ATTENDANCE_SOURCES:
            raise HTTPException(status_code=400, detail="无效考勤来源")
        created = 0
        updated = 0
        for item in items:
            self._validate_attendance_item(item)
            row = self._find_attendance(item.user_id, item.attendance_date)
            if row:
                self._apply_attendance_fields(row, item, source)
                updated += 1
            else:
                row = RdAttendanceRecord(
                    tenant_id=self.tenant_id,
                    created_by=self.user_id,
                    source=source,
                )
                self._apply_attendance_fields(row, item, source)
                self.db.add(row)
                created += 1
        self.db.commit()
        return AttendanceImportResult(created=created, updated=updated, total=created + updated)

    def _validate_attendance_item(self, item: AttendanceImportItem) -> None:
        if item.status not in ATTENDANCE_STATUSES:
            raise HTTPException(status_code=400, detail=f"无效考勤状态: {item.status}")
        if to_decimal(item.effective_work_hours) < 0 or to_decimal(item.overtime_hours) < 0:
            raise HTTPException(status_code=400, detail="工时不能为负数")
        user = (
            tenant_filter(self.db.query(User), User, self.tenant_id)
            .filter(User.id == item.user_id)
            .first()
        )
        if not user:
            user = (
                self.db.query(User)
                .filter(
                    User.id == item.user_id,
                    (User.tenant_id == self.tenant_id) | (User.tenant_id.is_(None)),
                )
                .first()
            )
            if not user:
                raise HTTPException(status_code=404, detail=f"用户不存在: {item.user_id}")

    def _find_attendance(self, user_id: int, attendance_date: date) -> Optional[RdAttendanceRecord]:
        return (
            tenant_filter(
                self.db.query(RdAttendanceRecord),
                RdAttendanceRecord,
                self.tenant_id,
            )
            .filter(
                RdAttendanceRecord.user_id == user_id,
                RdAttendanceRecord.attendance_date == attendance_date,
            )
            .first()
        )

    def _apply_attendance_fields(
        self, row: RdAttendanceRecord, item: AttendanceImportItem, source: str
    ) -> None:
        row.user_id = item.user_id
        row.attendance_date = item.attendance_date
        row.employee_name = item.employee_name
        row.department_id = item.department_id
        row.clock_in_at = item.clock_in_at
        row.clock_out_at = item.clock_out_at
        row.effective_work_hours = to_decimal(item.effective_work_hours)
        row.overtime_hours = to_decimal(item.overtime_hours)
        row.status = item.status
        row.source = source
        row.notes = item.notes

    def import_attendance_csv(self, content: str) -> AttendanceImportResult:
        reader = csv.DictReader(io.StringIO(content))
        items: List[AttendanceImportItem] = []
        for raw in reader:
            items.append(self._csv_row_to_item(raw))
        return self.upsert_attendance_records(items, source="CSV_IMPORT")

    def _csv_row_to_item(self, raw: Dict[str, str]) -> AttendanceImportItem:
        def _get(*keys: str) -> Optional[str]:
            for key in keys:
                if key in raw and raw[key] not in (None, ""):
                    return str(raw[key]).strip()
            return None

        user_id = _get("user_id", "用户ID", "员工ID")
        day = _get("attendance_date", "日期", "考勤日期")
        if not user_id or not day:
            raise HTTPException(status_code=400, detail="CSV 缺少 user_id/attendance_date")
        status = (_get("status", "状态") or "NORMAL").upper()
        return AttendanceImportItem(
            user_id=int(user_id),
            attendance_date=date.fromisoformat(day),
            employee_name=_get("employee_name", "姓名"),
            department_id=int(_get("department_id", "部门ID") or 0) or None,
            effective_work_hours=Decimal(_get("effective_work_hours", "在岗工时") or "0"),
            overtime_hours=Decimal(_get("overtime_hours", "加班工时") or "0"),
            status=status,
            notes=_get("notes", "备注"),
        )

    def list_attendance(
        self,
        *,
        user_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        department_id: Optional[int] = None,
    ) -> List[RdAttendanceRecord]:
        query = tenant_filter(
            self.db.query(RdAttendanceRecord),
            RdAttendanceRecord,
            self.tenant_id,
        )
        if user_id is not None:
            query = query.filter(RdAttendanceRecord.user_id == user_id)
        if start_date is not None:
            query = query.filter(RdAttendanceRecord.attendance_date >= start_date)
        if end_date is not None:
            query = query.filter(RdAttendanceRecord.attendance_date <= end_date)
        if department_id is not None:
            query = query.filter(RdAttendanceRecord.department_id == department_id)
        return query.order_by(
            RdAttendanceRecord.attendance_date.desc(),
            RdAttendanceRecord.user_id.asc(),
        ).all()

    def _approved_exception(
        self, user_id: int, attendance_date: date
    ) -> Optional[RdTimesheetAttendanceException]:
        return (
            tenant_filter(
                self.db.query(RdTimesheetAttendanceException),
                RdTimesheetAttendanceException,
                self.tenant_id,
            )
            .filter(
                RdTimesheetAttendanceException.user_id == user_id,
                RdTimesheetAttendanceException.attendance_date == attendance_date,
                RdTimesheetAttendanceException.status == "APPROVED",
            )
            .first()
        )

    def create_attendance_exception(
        self, data: AttendanceExceptionCreate
    ) -> RdTimesheetAttendanceException:
        if not (data.reason or "").strip():
            raise HTTPException(status_code=400, detail="例外原因不能为空")
        requester = self.user_id or data.user_id
        row = RdTimesheetAttendanceException(
            tenant_id=self.tenant_id,
            user_id=data.user_id,
            attendance_date=data.attendance_date,
            timesheet_ref=data.timesheet_ref,
            rd_project_id=data.rd_project_id,
            exception_type=data.exception_type,
            reason=data.reason.strip(),
            requested_hours=(
                to_decimal(data.requested_hours) if data.requested_hours is not None else None
            ),
            status="PENDING",
            requested_by=requester,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def approve_attendance_exception(
        self, exception_id: int, payload: AttendanceExceptionAction
    ) -> RdTimesheetAttendanceException:
        row = self._get_exception(exception_id)
        if row.status != "PENDING":
            raise HTTPException(status_code=400, detail="仅待审批例外可审批")
        if self.user_id is None:
            raise HTTPException(status_code=400, detail="缺少审批人上下文")
        if self.user_id in (row.requested_by, row.user_id):
            raise HTTPException(
                status_code=400,
                detail="审批人不能是填报人/申请人，严禁自我放行",
            )
        row.status = "APPROVED"
        row.approved_by = self.user_id
        row.approved_at = datetime.now()
        row.approval_notes = payload.approval_notes
        self.db.commit()
        self.db.refresh(row)
        return row

    def reject_attendance_exception(
        self, exception_id: int, payload: AttendanceExceptionAction
    ) -> RdTimesheetAttendanceException:
        row = self._get_exception(exception_id)
        if row.status != "PENDING":
            raise HTTPException(status_code=400, detail="仅待审批例外可驳回")
        if self.user_id is None:
            raise HTTPException(status_code=400, detail="缺少审批人上下文")
        if self.user_id in (row.requested_by, row.user_id):
            raise HTTPException(
                status_code=400,
                detail="审批人不能是填报人/申请人，严禁自我放行",
            )
        row.status = "REJECTED"
        row.approved_by = self.user_id
        row.approved_at = datetime.now()
        row.approval_notes = payload.approval_notes
        self.db.commit()
        self.db.refresh(row)
        return row

    def _get_exception(self, exception_id: int) -> RdTimesheetAttendanceException:
        row = (
            tenant_filter(
                self.db.query(RdTimesheetAttendanceException),
                RdTimesheetAttendanceException,
                self.tenant_id,
            )
            .filter(RdTimesheetAttendanceException.id == exception_id)
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="例外审批记录不存在")
        return row

    def list_attendance_exceptions(
        self, status_filter: Optional[str] = None
    ) -> List[RdTimesheetAttendanceException]:
        query = tenant_filter(
            self.db.query(RdTimesheetAttendanceException),
            RdTimesheetAttendanceException,
            self.tenant_id,
        )
        if status_filter:
            query = query.filter(RdTimesheetAttendanceException.status == status_filter)
        return query.order_by(RdTimesheetAttendanceException.id.desc()).all()


# 兼容旧导入名
AttendanceMixin = AttendanceLedgerMixin
