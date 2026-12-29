# -*- coding: utf-8 -*-
"""IPO 研发合规体检看板与审计底稿导出"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.schemas.rd_cost_isolation import AuditExportPayload, ComplianceDashboard
from app.services.rd_cost_isolation.constants import to_decimal


class DashboardMixin:
    db: Session
    tenant_id: int
    user_id: Optional[int]

    def get_dashboard(self) -> ComplianceDashboard:
        intercepts = self.list_intercept_logs()
        checks = self.list_timesheet_checks()
        expenses = self.list_expense_reclass()
        classifications = self.list_classifications()
        spinoffs = self.list_spinoffs()

        hit_count = len(checks)
        cleaned = sum(1 for c in checks if c.status in ("CLEANED", "RECLASSIFIED"))
        hit_rate = 100.0 if hit_count else 0.0

        reclassed = [e for e in expenses if e.status == "RECLASSIFIED"]
        reclass_amount = sum((to_decimal(e.amount) for e in reclassed), Decimal("0"))
        rd_before = sum((to_decimal(e.before_rd_amount) for e in reclassed), Decimal("0"))
        rd_after = sum((to_decimal(e.after_rd_amount) for e in reclassed), Decimal("0"))
        intercept_amount = sum((to_decimal(i.amount) for i in intercepts), Decimal("0"))

        delta = float(rd_after - rd_before)
        base = float(rd_before) if rd_before else 0.0
        rate_delta = (delta / base * 100.0) if base else float(delta)

        return ComplianceDashboard(
            intercept_count=len(intercepts),
            intercept_amount=intercept_amount,
            timesheet_hit_count=hit_count,
            timesheet_scanned_count=hit_count,
            timesheet_hit_rate=hit_rate,
            timesheet_cleaned_count=cleaned,
            expense_pending_count=sum(1 for e in expenses if e.status == "PENDING"),
            expense_reclass_amount=reclass_amount,
            rd_expense_before=rd_before,
            rd_expense_after=rd_after,
            rd_expense_rate_delta_pct=round(rate_delta, 4),
            customized_project_count=sum(
                1 for c in classifications if c.classification == "CUSTOMER_CUSTOMIZED"
            ),
            platform_rd_project_count=sum(
                1 for c in classifications if c.classification == "PLATFORM_RD"
            ),
            pending_spinoff_count=sum(1 for s in spinoffs if s.status == "PENDING"),
        )

    def export_audit_pack(self) -> AuditExportPayload:
        return AuditExportPayload(
            exported_at=datetime.now(),
            tenant_id=self.tenant_id,
            dashboard=self.get_dashboard(),
            intercept_logs=[self._row_dict(r) for r in self.list_intercept_logs()],
            timesheet_checks=[self._row_dict(r) for r in self.list_timesheet_checks()],
            expense_reclassifications=[
                self._row_dict(r) for r in self.list_expense_reclass()
            ],
            classifications=[self._row_dict(r) for r in self.list_classifications()],
        )

    def export_audit_csv(self) -> str:
        pack = self.export_audit_pack()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["section", "field", "value"])
        for key, value in pack.dashboard.model_dump().items():
            writer.writerow(["dashboard", key, value])
        for log in pack.intercept_logs:
            writer.writerow(
                [
                    "intercept",
                    log.get("id"),
                    f"{log.get('attempt_type')}|{log.get('amount')}|{log.get('forced_account')}",
                ]
            )
        for check in pack.timesheet_checks:
            writer.writerow(
                [
                    "timesheet",
                    check.get("id"),
                    f"{check.get('timesheet_ref')}|{check.get('status')}|{check.get('hit_keywords')}",
                ]
            )
        for exp in pack.expense_reclassifications:
            writer.writerow(
                [
                    "expense",
                    exp.get("id"),
                    f"{exp.get('expense_ref')}|{exp.get('status')}|{exp.get('amount')}",
                ]
            )
        return buf.getvalue()

    @staticmethod
    def _row_dict(row: Any) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for col in row.__table__.columns:
            val = getattr(row, col.name)
            if isinstance(val, Decimal):
                val = float(val)
            elif isinstance(val, (datetime, date)):
                val = val.isoformat()
            data[col.name] = val
        return data
