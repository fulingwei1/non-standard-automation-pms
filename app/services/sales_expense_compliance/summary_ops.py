# -*- coding: utf-8 -*-
"""销售费用汇总分析与 IPO 核查 CSV 导出。"""

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.common.date_range import get_month_range, get_month_range_by_ym
from app.models.sales_expense_compliance import SalesExpenseClaim
from app.models.user import User

from .base import SalesExpenseBaseService, to_money
from .constants import EXPENSE_TYPE_LABELS


class SummaryOpsMixin(SalesExpenseBaseService):
    """期间/项目/客户汇总与导出。"""

    def _period_bounds(self, period: Optional[str]):
        if not period:
            return get_month_range(date.today())
        year_s, month_s = period.split("-", 1)
        return get_month_range_by_ym(int(year_s), int(month_s))

    def summary(
        self,
        user: User,
        *,
        period: Optional[str] = None,
        group_by: str = "project",
    ) -> Dict[str, Any]:
        start, end = self._period_bounds(period)
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.is_active.is_(True),
            SalesExpenseClaim.expense_date >= start,
            SalesExpenseClaim.expense_date <= end,
            SalesExpenseClaim.status.in_(
                ["SUBMITTED", "ESCALATED", "APPROVED"]
            ),
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        rows = query.all()

        by_type: Dict[str, Decimal] = {}
        for row in rows:
            by_type[row.expense_type] = to_money(
                by_type.get(row.expense_type, Decimal("0")) + to_money(row.amount)
            )

        groups = self._group_rows(rows, group_by)
        alerts = self._alert_queue(user, start, end)
        return {
            "period": f"{start.isoformat()}~{end.isoformat()}",
            "total_amount": to_money(sum((to_money(r.amount) for r in rows), Decimal("0"))),
            "claim_count": len(rows),
            "redline_count": sum(1 for r in rows if r.has_redline),
            "by_type": [
                {
                    "expense_type": k,
                    "label": EXPENSE_TYPE_LABELS.get(k, k),
                    "amount": v,
                }
                for k, v in sorted(by_type.items())
            ],
            "groups": groups,
            "alerts": alerts,
        }

    def _group_rows(self, rows: List[SalesExpenseClaim], group_by: str):
        buckets: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            if group_by == "customer":
                key = str(row.customer_id or "NONE")
                label = row.customer_name or f"客户#{row.customer_id or '-'}"
            else:
                key = str(row.project_id or "NONE")
                label = row.project_code or f"项目#{row.project_id or '-'}"
            bucket = buckets.setdefault(
                key,
                {
                    "key": key,
                    "label": label,
                    "amount": Decimal("0.00"),
                    "count": 0,
                    "redline_count": 0,
                },
            )
            bucket["amount"] = to_money(bucket["amount"] + to_money(row.amount))
            bucket["count"] += 1
            if row.has_redline:
                bucket["redline_count"] += 1
        return sorted(buckets.values(), key=lambda x: x["amount"], reverse=True)

    def _alert_queue(self, user: User, start: date, end: date) -> List[Dict[str, Any]]:
        query = (
            self.db.query(SalesExpenseClaim)
            .filter(
                SalesExpenseClaim.is_active.is_(True),
                SalesExpenseClaim.has_redline.is_(True),
                SalesExpenseClaim.expense_date >= start,
                SalesExpenseClaim.expense_date <= end,
                SalesExpenseClaim.status.in_(["ESCALATED", "SUBMITTED", "APPROVED"]),
            )
            .order_by(SalesExpenseClaim.id.desc())
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        alerts = []
        for claim in query.limit(100).all():
            alerts.append(
                {
                    "claim_id": claim.id,
                    "claim_no": claim.claim_no,
                    "expense_type": claim.expense_type,
                    "amount": to_money(claim.amount),
                    "status": claim.status,
                    "project_code": claim.project_code,
                    "customer_name": claim.customer_name,
                    "exception_reason": claim.exception_reason,
                    "redlines": [
                        {
                            "rule_code": h.rule_code,
                            "severity": h.severity,
                            "message": h.message,
                        }
                        for h in claim.redline_hits
                    ],
                }
            )
        return alerts

    def list_redline_queue(
        self,
        user: User,
        *,
        period: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ):
        start, end = self._period_bounds(period)
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.is_active.is_(True),
            SalesExpenseClaim.has_redline.is_(True),
            SalesExpenseClaim.expense_date >= start,
            SalesExpenseClaim.expense_date <= end,
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        total = query.count()
        rows = (
            query.order_by(SalesExpenseClaim.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return rows, total

    def export_ipo_csv(
        self, user: User, *, period: Optional[str] = None
    ) -> str:
        """导出 IPO 销售费用核查底稿 CSV。"""
        start, end = self._period_bounds(period)
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.is_active.is_(True),
            SalesExpenseClaim.expense_date >= start,
            SalesExpenseClaim.expense_date <= end,
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        rows = query.order_by(
            SalesExpenseClaim.expense_date.asc(), SalesExpenseClaim.id.asc()
        ).all()
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(self._ipo_csv_headers())
        for row in rows:
            writer.writerow(self._ipo_csv_row(row))
        return buffer.getvalue()

    def _ipo_csv_headers(self) -> List[str]:
        return [
            "claim_no",
            "expense_date",
            "expense_type",
            "expense_type_label",
            "amount",
            "project_code",
            "customer_name",
            "invoice_no",
            "status",
            "has_redline",
            "exception_reason",
            "redline_rules",
            "redline_messages",
            "attendee_count",
            "has_travel_itinerary",
            "has_travel_approval",
            "has_intermediary_contract",
            "has_service_delivery_evidence",
            "purpose",
        ]

    def _ipo_csv_row(self, row: SalesExpenseClaim) -> List[Any]:
        rules = ";".join(h.rule_code for h in row.redline_hits)
        messages = ";".join(h.message for h in row.redline_hits)
        return [
            row.claim_no,
            row.expense_date.isoformat() if row.expense_date else "",
            row.expense_type,
            EXPENSE_TYPE_LABELS.get(row.expense_type, row.expense_type),
            str(to_money(row.amount)),
            row.project_code or "",
            row.customer_name or "",
            row.invoice_no or "",
            row.status,
            "Y" if row.has_redline else "N",
            row.exception_reason or "",
            rules,
            messages,
            row.attendee_count or "",
            "Y" if row.has_travel_itinerary else "N",
            "Y" if row.has_travel_approval else "N",
            "Y" if row.has_intermediary_contract else "N",
            "Y" if row.has_service_delivery_evidence else "N",
            (row.purpose or "").replace("\n", " "),
        ]

    def ensure_default_rules(self, user: User) -> int:
        """为租户写入默认红线配置（幂等）。"""
        from app.models.sales_expense_compliance import SalesExpenseComplianceRule
        from .constants import DEFAULT_THRESHOLDS

        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            raise ValueError("缺少租户")
        created = 0
        for code, cfg in DEFAULT_THRESHOLDS.items():
            exists = (
                self.db.query(SalesExpenseComplianceRule)
                .filter(
                    SalesExpenseComplianceRule.tenant_id == tenant_id,
                    SalesExpenseComplianceRule.rule_code == code,
                )
                .first()
            )
            if exists:
                continue
            self.db.add(
                SalesExpenseComplianceRule(
                    tenant_id=tenant_id,
                    rule_code=code,
                    rule_name=cfg["rule_name"],
                    threshold_amount=cfg.get("threshold_amount"),
                    threshold_count=cfg.get("threshold_count"),
                    severity=cfg.get("severity", "BLOCK"),
                    description=cfg.get("description"),
                    is_enabled=True,
                )
            )
            created += 1
        if created:
            self.db.commit()
        return created
