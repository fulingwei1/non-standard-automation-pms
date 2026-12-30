# -*- coding: utf-8 -*-
"""北交所 IPO 研发成本硬隔离服务包"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.services.rd_cost_isolation.attendance import AttendanceLedgerMixin
from app.services.rd_cost_isolation.attendance_crosscheck import AttendanceCrossCheckMixin
from app.services.rd_cost_isolation.boundary import BoundaryMixin
from app.services.rd_cost_isolation.dashboard import DashboardMixin
from app.services.rd_cost_isolation.expense import ExpenseMixin
from app.services.rd_cost_isolation.timesheet import TimesheetMixin


class RdCostIsolationService(
    BoundaryMixin,
    TimesheetMixin,
    ExpenseMixin,
    DashboardMixin,
    AttendanceLedgerMixin,
    AttendanceCrossCheckMixin,
):
    """研发成本硬隔离业务服务入口"""

    def __init__(self, db: Session, tenant_id: int, user_id: Optional[int] = None):
        if tenant_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="缺少租户上下文",
            )
        self.db = db
        self.tenant_id = tenant_id
        self.user_id = user_id


__all__ = ["RdCostIsolationService"]
