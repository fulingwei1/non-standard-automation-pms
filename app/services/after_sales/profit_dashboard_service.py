# -*- coding: utf-8 -*-
"""售后盈亏与质保看板聚合。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.after_sales import AfterSalesCostEntry
from app.models.service import ServiceTicket
from app.models.warranty_spare_profit import (
    AfterSalesPaidQuote,
    EquipmentWarrantyLedger,
    WearPartRepurchaseReminder,
)
from app.services.after_sales.constants import (
    MONEY_QUANT,
    QUOTE_CANCELLED,
    REMINDER_OPEN,
    STATUS_EXPIRING_SOON,
    STATUS_IN_WARRANTY,
    STATUS_OUT_OF_WARRANTY,
)
from app.services.after_sales.warranty_cost_service import (
    ENTRY_TYPE_REVENUE,
    EXPENSE_CATEGORY_WARRANTY,
    REVENUE_CATEGORY_AFTER_SALES,
)


def _d(value) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value)).quantize(MONEY_QUANT)


class ProfitDashboardService:
    """按时间窗口 / 客户 / 项目统计质保与售后盈亏 KPI。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = int(tenant_id)

    def _cost_q(
        self,
        *,
        date_from: Optional[date],
        date_to: Optional[date],
        project_id: Optional[int],
        customer_project_ids: Optional[list[int]],
    ):
        q = self.db.query(AfterSalesCostEntry).filter(
            (AfterSalesCostEntry.tenant_id == self.tenant_id)
            | (AfterSalesCostEntry.tenant_id.is_(None))
        )
        if date_from:
            q = q.filter(AfterSalesCostEntry.cost_date >= date_from)
        if date_to:
            q = q.filter(AfterSalesCostEntry.cost_date <= date_to)
        if project_id:
            q = q.filter(AfterSalesCostEntry.project_id == project_id)
        elif customer_project_ids is not None:
            if not customer_project_ids:
                return q.filter(AfterSalesCostEntry.id == -1)
            q = q.filter(AfterSalesCostEntry.project_id.in_(customer_project_ids))
        return q

    def _resolve_customer_projects(self, customer_id: Optional[int]) -> Optional[list[int]]:
        if not customer_id:
            return None
        from app.models.project import Project

        rows = (
            self.db.query(Project.id)
            .filter(Project.customer_id == customer_id)
            .all()
        )
        return [r[0] for r in rows]

    def summary(
        self,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        customer_id: Optional[int] = None,
        project_id: Optional[int] = None,
    ) -> dict[str, Any]:
        customer_projects = self._resolve_customer_projects(customer_id)

        # 质保台账计数
        ledger_q = self.db.query(
            EquipmentWarrantyLedger.status,
            func.count(EquipmentWarrantyLedger.id),
        ).filter(
            EquipmentWarrantyLedger.tenant_id == self.tenant_id,
            EquipmentWarrantyLedger.is_active.is_(True),
        )
        if project_id:
            ledger_q = ledger_q.filter(EquipmentWarrantyLedger.project_id == project_id)
        if customer_id:
            ledger_q = ledger_q.filter(EquipmentWarrantyLedger.customer_id == customer_id)
        status_counts = {STATUS_IN_WARRANTY: 0, STATUS_EXPIRING_SOON: 0, STATUS_OUT_OF_WARRANTY: 0}
        for status, cnt in ledger_q.group_by(EquipmentWarrantyLedger.status).all():
            status_counts[status] = int(cnt)

        # 费用/收入口径
        cost_q = self._cost_q(
            date_from=date_from,
            date_to=date_to,
            project_id=project_id,
            customer_project_ids=customer_projects,
        )
        free_warranty_expense = Decimal("0")
        after_sales_expense = Decimal("0")
        after_sales_revenue = Decimal("0")
        for entry_type, expense_category, amount in (
            cost_q.with_entities(
                AfterSalesCostEntry.entry_type,
                AfterSalesCostEntry.expense_category,
                func.coalesce(func.sum(AfterSalesCostEntry.amount), 0),
            )
            .group_by(
                AfterSalesCostEntry.entry_type,
                AfterSalesCostEntry.expense_category,
            )
            .all()
        ):
            amt = _d(amount)
            if entry_type == ENTRY_TYPE_REVENUE or expense_category == REVENUE_CATEGORY_AFTER_SALES:
                after_sales_revenue += amt
            elif expense_category == EXPENSE_CATEGORY_WARRANTY:
                free_warranty_expense += amt
            else:
                after_sales_expense += amt

        # 有偿报价（已确认/已履约）
        quote_q = self.db.query(AfterSalesPaidQuote).filter(
            AfterSalesPaidQuote.tenant_id == self.tenant_id,
            AfterSalesPaidQuote.is_active.is_(True),
            AfterSalesPaidQuote.status != QUOTE_CANCELLED,
        )
        if project_id:
            quote_q = quote_q.filter(AfterSalesPaidQuote.project_id == project_id)
        if customer_id:
            quote_q = quote_q.filter(AfterSalesPaidQuote.customer_id == customer_id)
        if date_from:
            quote_q = quote_q.filter(AfterSalesPaidQuote.created_at >= datetime_start(date_from))
        if date_to:
            quote_q = quote_q.filter(AfterSalesPaidQuote.created_at < datetime_end_exclusive(date_to))

        quote_sale = Decimal("0")
        quote_cost = Decimal("0")
        quote_count = 0
        for quote in quote_q.all():
            quote_count += 1
            quote_sale += _d(quote.total_sale_amount)
            quote_cost += _d(quote.total_cost_amount)

        # 优先用独立台账收入；若无台账则回退报价售价
        paid_revenue = after_sales_revenue if after_sales_revenue > 0 else quote_sale
        paid_cost = after_sales_expense if after_sales_expense > 0 else quote_cost
        net_gross = _d(paid_revenue - paid_cost)

        # 易损件待跟进
        reminder_q = self.db.query(func.count(WearPartRepurchaseReminder.id)).filter(
            WearPartRepurchaseReminder.tenant_id == self.tenant_id,
            WearPartRepurchaseReminder.status == REMINDER_OPEN,
        )
        if project_id:
            reminder_q = reminder_q.filter(WearPartRepurchaseReminder.project_id == project_id)
        if customer_id:
            reminder_q = reminder_q.filter(WearPartRepurchaseReminder.customer_id == customer_id)
        open_reminders = int(reminder_q.scalar() or 0)

        # 高频故障排行（按 problem_type）
        ticket_q = self.db.query(
            ServiceTicket.problem_type,
            func.count(ServiceTicket.id),
        ).filter(
            (ServiceTicket.tenant_id == self.tenant_id) | (ServiceTicket.tenant_id.is_(None))
        )
        if project_id:
            ticket_q = ticket_q.filter(ServiceTicket.project_id == project_id)
        if customer_id:
            ticket_q = ticket_q.filter(ServiceTicket.customer_id == customer_id)
        if date_from:
            ticket_q = ticket_q.filter(ServiceTicket.reported_time >= datetime_start(date_from))
        if date_to:
            ticket_q = ticket_q.filter(ServiceTicket.reported_time < datetime_end_exclusive(date_to))
        top_faults = [
            {"problem_type": pt or "UNKNOWN", "count": int(cnt)}
            for pt, cnt in (
                ticket_q.group_by(ServiceTicket.problem_type)
                .order_by(func.count(ServiceTicket.id).desc())
                .limit(10)
                .all()
            )
        ]

        return {
            "filters": {
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
                "customer_id": customer_id,
                "project_id": project_id,
            },
            "warranty": {
                "in_warranty": status_counts.get(STATUS_IN_WARRANTY, 0),
                "expiring_soon": status_counts.get(STATUS_EXPIRING_SOON, 0),
                "out_of_warranty": status_counts.get(STATUS_OUT_OF_WARRANTY, 0),
            },
            "finance": {
                "free_warranty_expense": float(free_warranty_expense),
                "after_sales_expense": float(after_sales_expense),
                "paid_after_sales_revenue": float(paid_revenue),
                "paid_after_sales_cost": float(paid_cost),
                "net_gross_profit": float(net_gross),
                "accounting_note": (
                    "免费质保费用归集为期间售后费用(WARRANTY_EXPENSE/AFTER_SALES_EXPENSE)，"
                    "绝不计入原项目 COGS / 冲减原项目毛利"
                ),
            },
            "quotes": {
                "count": quote_count,
                "sale_amount": float(quote_sale),
                "cost_amount": float(quote_cost),
                "gross_profit": float(_d(quote_sale - quote_cost)),
            },
            "wear_part_open_reminders": open_reminders,
            "top_faults": top_faults,
        }


def datetime_start(value: date):
    from datetime import datetime

    return datetime.combine(value, datetime.min.time())


def datetime_end_exclusive(value: date):
    from datetime import datetime, timedelta

    return datetime.combine(value + timedelta(days=1), datetime.min.time())
