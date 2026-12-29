# -*- coding: utf-8 -*-
"""关账凭证金额汇总：实际成本口径、终验切分、期间收入去税。"""

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Optional, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

ZERO = Decimal("0.00")
DEFAULT_TAX_RATE = Decimal("13")
AFTER_SALES_TYPES = {"WARRANTY", "AFTER_SALES_BILLABLE"}
MONEY = Decimal("0.01")


def _q(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(MONEY, rounding=ROUND_HALF_UP)


def _as_date(value) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _in_period(value, start: date, end: date) -> bool:
    day = _as_date(value)
    return bool(day and start <= day <= end)


class VoucherAccountingHelper:
    """期间成本/收入会计口径汇总。"""

    def __init__(self, db: Session):
        self.db = db

    def project_final_cutoffs(self, tenant_id: int) -> Dict[int, date]:
        """项目终验截止日：优先质保开始日，其次终验单完成日。"""
        cutoffs: Dict[int, date] = {}
        try:
            from app.models.project import Project
        except Exception:
            return cutoffs

        q = self.db.query(Project.id, Project.warranty_start_date)
        if hasattr(Project, "tenant_id"):
            q = q.filter(Project.tenant_id == tenant_id)
        for pid, warranty_start in q.all():
            day = _as_date(warranty_start)
            if day:
                cutoffs[pid] = day

        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:
            return cutoffs

        aq = self.db.query(AcceptanceOrder).filter(
            AcceptanceOrder.acceptance_type == "FINAL",
            or_(
                AcceptanceOrder.overall_result.in_(["PASSED", "CONDITIONAL"]),
                AcceptanceOrder.status.in_(
                    ["PASSED", "COMPLETED", "ACCEPTED", "CLOSED"]
                ),
            ),
        )
        if hasattr(AcceptanceOrder, "tenant_id"):
            aq = aq.filter(AcceptanceOrder.tenant_id == tenant_id)
        for order in aq.all():
            day = _as_date(
                getattr(order, "actual_end_date", None)
                or getattr(order, "customer_signed_at", None)
                or getattr(order, "planned_date", None)
            )
            if not day:
                continue
            prev = cutoffs.get(order.project_id)
            if prev is None or day < prev:
                cutoffs[order.project_id] = day
        return cutoffs

    @staticmethod
    def is_after_sales_cost(row, cutoff: Optional[date]) -> bool:
        source_module = (getattr(row, "source_module", None) or "").lower()
        cost_type = (getattr(row, "cost_type", None) or "").upper()
        if source_module == "after_sales" or cost_type in AFTER_SALES_TYPES:
            return True
        cost_day = _as_date(getattr(row, "cost_date", None))
        return bool(cutoff and cost_day and cost_day >= cutoff)

    @staticmethod
    def is_actual_basis(row) -> bool:
        basis = getattr(row, "cost_basis", None)
        return basis in (None, "", "ACTUAL")

    def sum_split_costs(
        self, tenant_id: int, start: date, end: date
    ) -> Tuple[Decimal, Decimal, Decimal, Decimal]:
        """
        返回 (material, labor, cogs_5401, after_sales_6601)。

        - 仅 ACTUAL / NULL 口径
        - 终验前非售后 → 5401 候选（材料/人工先归 5001）
        - 终验后或售后标记 → 6601
        """
        try:
            from app.models.project import ProjectCost
        except Exception:
            return ZERO, ZERO, ZERO, ZERO

        cutoffs = self.project_final_cutoffs(tenant_id)
        q = self.db.query(ProjectCost).filter(
            ProjectCost.cost_date >= start,
            ProjectCost.cost_date <= end,
        )
        if hasattr(ProjectCost, "tenant_id"):
            q = q.filter(ProjectCost.tenant_id == tenant_id)

        material = labor = cogs = after_sales = ZERO
        for row in q.all():
            if not self.is_actual_basis(row):
                continue
            amount = _q(row.amount)
            if amount <= 0:
                continue
            if self.is_after_sales_cost(row, cutoffs.get(row.project_id)):
                after_sales += amount
                continue
            category = (getattr(row, "cost_category", None) or "").upper()
            cost_type = (getattr(row, "cost_type", None) or "").upper()
            if category == "MATERIAL" or cost_type == "MATERIAL":
                material += amount
            elif category == "LABOR" or cost_type == "LABOR":
                labor += amount
            else:
                cogs += amount
        return (
            material.quantize(MONEY),
            labor.quantize(MONEY),
            cogs.quantize(MONEY),
            after_sales.quantize(MONEY),
        )

    def sum_timesheet_cost(self, tenant_id: int, start: date, end: date) -> Decimal:
        try:
            from app.models.timesheet import Timesheet
        except Exception:
            return ZERO
        hours_col = getattr(Timesheet, "hours", None) or getattr(
            Timesheet, "work_hours", None
        )
        if hours_col is None:
            return ZERO
        q = self.db.query(func.coalesce(func.sum(hours_col), 0)).filter(
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
        )
        if hasattr(Timesheet, "tenant_id"):
            q = q.filter(Timesheet.tenant_id == tenant_id)
        hours = _q(q.scalar())
        return (hours * Decimal("100")).quantize(MONEY)

    def sum_revenue_receipt(
        self, tenant_id: int, start: date, end: date
    ) -> Tuple[Decimal, Decimal, Decimal]:
        """
        返回 (不含税收入, 销项税额, 收款)。

        严格按关账期间过滤，避免历史订单跨月重复入账；优先不含税金额。
        """
        net, tax = self._revenue_from_invoices(tenant_id, start, end)
        if net == ZERO and tax == ZERO:
            net, tax = self._revenue_from_final_acceptance(tenant_id, start, end)
        if net == ZERO and tax == ZERO:
            net, tax = self._revenue_from_sales_orders(tenant_id, start, end)
        receipt = self._sum_receipts(tenant_id, start, end)
        return net, tax, receipt

    def _split_tax(
        self, gross: Decimal, tax_rate: Optional[Decimal] = None
    ) -> Tuple[Decimal, Decimal]:
        rate = Decimal(str(tax_rate if tax_rate is not None else DEFAULT_TAX_RATE))
        if rate < 0:
            rate = DEFAULT_TAX_RATE
        # 含税拆不含税：net = gross / (1 + rate/100)
        divisor = Decimal("1") + (rate / Decimal("100"))
        net = (gross / divisor).quantize(MONEY, rounding=ROUND_HALF_UP)
        tax = (gross - net).quantize(MONEY, rounding=ROUND_HALF_UP)
        return net, tax

    def _revenue_from_invoices(
        self, tenant_id: int, start: date, end: date
    ) -> Tuple[Decimal, Decimal]:
        try:
            from app.models.business_support.invoice import InvoiceRequest
        except Exception:
            return ZERO, ZERO

        q = self.db.query(InvoiceRequest).filter(
            InvoiceRequest.status.in_(["APPROVED", "ISSUED", "COMPLETED"])
        )
        if hasattr(InvoiceRequest, "tenant_id"):
            q = q.filter(InvoiceRequest.tenant_id == tenant_id)

        net_total = tax_total = ZERO
        for row in q.all():
            day = _as_date(
                getattr(row, "approved_at", None)
                or getattr(row, "expected_issue_date", None)
                or getattr(row, "created_at", None)
            )
            if not _in_period(day, start, end):
                continue
            amount = getattr(row, "amount", None)
            tax_amount = getattr(row, "tax_amount", None)
            total = getattr(row, "total_amount", None)
            rate = getattr(row, "tax_rate", None)
            if amount is not None:
                net = _q(amount)
                if tax_amount is not None:
                    tax = _q(tax_amount)
                elif total is not None:
                    tax = max(ZERO, _q(total) - net)
                else:
                    tax = (
                        net * Decimal(str(rate or DEFAULT_TAX_RATE)) / Decimal("100")
                    ).quantize(MONEY)
            elif total is not None:
                net, tax = self._split_tax(_q(total), rate)
            else:
                continue
            net_total += net
            tax_total += tax
        return net_total.quantize(MONEY), tax_total.quantize(MONEY)

    def _revenue_from_final_acceptance(
        self, tenant_id: int, start: date, end: date
    ) -> Tuple[Decimal, Decimal]:
        try:
            from app.models.acceptance import AcceptanceOrder
            from app.models.project import Project
        except Exception:
            return ZERO, ZERO

        q = self.db.query(AcceptanceOrder).filter(
            AcceptanceOrder.acceptance_type == "FINAL",
            or_(
                AcceptanceOrder.overall_result.in_(["PASSED", "CONDITIONAL"]),
                AcceptanceOrder.status.in_(
                    ["PASSED", "COMPLETED", "ACCEPTED", "CLOSED"]
                ),
            ),
        )
        if hasattr(AcceptanceOrder, "tenant_id"):
            q = q.filter(AcceptanceOrder.tenant_id == tenant_id)

        net_total = tax_total = ZERO
        seen_projects = set()
        for order in q.all():
            day = _as_date(
                getattr(order, "actual_end_date", None)
                or getattr(order, "customer_signed_at", None)
                or getattr(order, "planned_date", None)
            )
            if not _in_period(day, start, end):
                continue
            if order.project_id in seen_projects:
                continue
            seen_projects.add(order.project_id)
            project = self.db.get(Project, order.project_id)
            if not project:
                continue
            gross = _q(getattr(project, "contract_amount", 0))
            if gross <= 0:
                continue
            # 合同优先取不含税
            net, tax = self._contract_amounts(project, gross)
            net_total += net
            tax_total += tax
        return net_total.quantize(MONEY), tax_total.quantize(MONEY)

    def _contract_amounts(self, project, fallback_gross: Decimal) -> Tuple[Decimal, Decimal]:
        try:
            from app.models.sales.contracts import Contract
        except Exception:
            return self._split_tax(fallback_gross)

        contract = None
        if getattr(project, "id", None):
            contract = (
                self.db.query(Contract)
                .filter(Contract.project_id == project.id)
                .order_by(Contract.id.desc())
                .first()
            )
        if contract is None:
            return self._split_tax(fallback_gross)

        if getattr(contract, "amount_without_tax", None) is not None:
            net = _q(contract.amount_without_tax)
            tax = _q(getattr(contract, "tax_amount", 0))
            if tax == ZERO and getattr(contract, "tax_rate", None) is not None:
                tax = (net * Decimal(str(contract.tax_rate)) / Decimal("100")).quantize(
                    MONEY
                )
            return net, tax
        gross = _q(
            getattr(contract, "amount_with_tax", None)
            or getattr(contract, "total_amount", None)
            or fallback_gross
        )
        return self._split_tax(gross, getattr(contract, "tax_rate", None))

    def _revenue_from_sales_orders(
        self, tenant_id: int, start: date, end: date
    ) -> Tuple[Decimal, Decimal]:
        try:
            from app.models.business_support.sales_order import SalesOrder
        except Exception:
            return ZERO, ZERO

        q = self.db.query(SalesOrder).filter(
            SalesOrder.order_status.in_(
                ["confirmed", "in_production", "ready", "shipped", "completed"]
            )
        )
        if hasattr(SalesOrder, "tenant_id"):
            q = q.filter(SalesOrder.tenant_id == tenant_id)

        net_total = tax_total = ZERO
        for row in q.all():
            day = _as_date(
                getattr(row, "project_no_assigned_date", None)
                or getattr(row, "created_at", None)
            )
            if not _in_period(day, start, end):
                continue
            gross = _q(getattr(row, "order_amount", None) or getattr(row, "amount", 0))
            if gross <= 0:
                continue
            net, tax = self._split_tax(gross)
            net_total += net
            tax_total += tax
        return net_total.quantize(MONEY), tax_total.quantize(MONEY)

    def _sum_receipts(self, tenant_id: int, start: date, end: date) -> Decimal:
        try:
            from app.models.finance import PaymentRecord  # type: ignore
        except Exception:
            PaymentRecord = None
        if PaymentRecord is None:
            return ZERO
        amount_col = getattr(PaymentRecord, "amount", None)
        date_col = getattr(PaymentRecord, "payment_date", None)
        if amount_col is None or date_col is None:
            return ZERO
        q = self.db.query(func.coalesce(func.sum(amount_col), 0)).filter(
            date_col >= start, date_col <= end
        )
        if hasattr(PaymentRecord, "tenant_id"):
            q = q.filter(PaymentRecord.tenant_id == tenant_id)
        return _q(q.scalar())
