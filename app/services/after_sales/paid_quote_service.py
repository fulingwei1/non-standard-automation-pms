# -*- coding: utf-8 -*-
"""有偿售后 / 备件报价单与毛利核算。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session, joinedload

from app.models.warranty_spare_profit import AfterSalesPaidQuote, AfterSalesPaidQuoteLine
from app.services.after_sales.constants import (
    CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE,
    CHARGE_BILLABLE_OUT_OF_WARRANTY,
    CHARGE_BOUNDARIES,
    LINE_SERVICE_DAY,
    LINE_SPARE_PART,
    LINE_TRAVEL,
    LINE_TYPES,
    MONEY_QUANT,
    PAYMENT_PAID,
    PAYMENT_PARTIAL,
    PAYMENT_UNPAID,
    QUOTE_CANCELLED,
    QUOTE_CONFIRMED,
    QUOTE_DRAFT,
    QUOTE_FULFILLED,
    QUOTE_SENT,
)
from app.services.after_sales.warranty_cost_service import (
    ENTRY_TYPE_EXPENSE,
    ENTRY_TYPE_REVENUE,
    EXPENSE_CATEGORY_AFTER_SALES,
    REVENUE_CATEGORY_AFTER_SALES,
    post_after_sales_cost,
)


def _d(value, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value)).quantize(MONEY_QUANT)


def _money(value: Decimal) -> Decimal:
    return _d(value).quantize(MONEY_QUANT)


class PaidQuoteService:
    """有偿售后报价：草稿 → 发送 → 客户确认 → 完工出库 → 收款。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = int(tenant_id)

    def _base(self):
        return self.db.query(AfterSalesPaidQuote).filter(
            AfterSalesPaidQuote.tenant_id == self.tenant_id,
            AfterSalesPaidQuote.is_active.is_(True),
        )

    def get(self, quote_id: int) -> AfterSalesPaidQuote:
        quote = (
            self._base()
            .options(joinedload(AfterSalesPaidQuote.lines))
            .filter(AfterSalesPaidQuote.id == quote_id)
            .first()
        )
        if not quote:
            raise ValueError("报价单不存在")
        return quote

    def list_quotes(
        self,
        *,
        status: Optional[str] = None,
        project_id: Optional[int] = None,
        customer_id: Optional[int] = None,
    ) -> list[AfterSalesPaidQuote]:
        q = self._base().options(joinedload(AfterSalesPaidQuote.lines))
        if status:
            q = q.filter(AfterSalesPaidQuote.status == status)
        if project_id:
            q = q.filter(AfterSalesPaidQuote.project_id == project_id)
        if customer_id:
            q = q.filter(AfterSalesPaidQuote.customer_id == customer_id)
        return q.order_by(AfterSalesPaidQuote.id.desc()).all()

    def _next_quote_no(self) -> str:
        today = date.today().strftime("%Y%m%d")
        prefix = f"ASQ{today}"
        count = (
            self.db.query(AfterSalesPaidQuote)
            .filter(
                AfterSalesPaidQuote.tenant_id == self.tenant_id,
                AfterSalesPaidQuote.quote_no.like(f"{prefix}%"),
            )
            .count()
        )
        return f"{prefix}{count + 1:04d}"

    def _recalc(self, quote: AfterSalesPaidQuote) -> None:
        service_amt = Decimal("0")
        travel_amt = Decimal("0")
        spare_sale = Decimal("0")
        spare_cost = Decimal("0")
        total_sale = Decimal("0")
        total_cost = Decimal("0")
        for line in quote.lines:
            sale = _money(line.sale_amount)
            cost = _money(line.cost_amount)
            total_sale += sale
            total_cost += cost
            if line.line_type == LINE_SERVICE_DAY:
                service_amt += sale
            elif line.line_type == LINE_TRAVEL:
                travel_amt += sale
            elif line.line_type == LINE_SPARE_PART:
                spare_sale += sale
                spare_cost += cost
            else:
                # OTHER 计入总售价/成本，不拆入服务/差旅/备件桶
                pass

        quote.service_days_amount = service_amt
        quote.travel_amount = travel_amt
        quote.spare_parts_sale_amount = spare_sale
        quote.spare_parts_cost_amount = spare_cost
        quote.total_sale_amount = total_sale
        quote.total_cost_amount = total_cost
        quote.gross_profit = _money(total_sale - total_cost)
        if total_sale > 0:
            quote.gross_margin_pct = (
                (quote.gross_profit / total_sale) * Decimal("100")
            ).quantize(Decimal("0.0001"))
        else:
            quote.gross_margin_pct = Decimal("0")

    def create_quote(
        self,
        data: dict[str, Any],
        lines: list[dict[str, Any]],
        *,
        created_by: Optional[int] = None,
    ) -> AfterSalesPaidQuote:
        charge_boundary = data.get("charge_boundary")
        if charge_boundary not in CHARGE_BOUNDARIES:
            raise ValueError("charge_boundary 非法")
        if charge_boundary == "WARRANTY_FREE":
            raise ValueError("免费质保单不应生成有偿报价，请改用质保费用归集")
        if charge_boundary not in {
            CHARGE_BILLABLE_OUT_OF_WARRANTY,
            CHARGE_BILLABLE_MISUSE_OR_CONSUMABLE,
        }:
            raise ValueError("仅过保或误操作/耗材可生成有偿报价")

        project_id = data.get("project_id")
        if not project_id:
            raise ValueError("project_id 必填")
        if not lines:
            raise ValueError("报价明细不能为空")

        quote = AfterSalesPaidQuote(
            tenant_id=self.tenant_id,
            quote_no=self._next_quote_no(),
            project_id=int(project_id),
            machine_id=data.get("machine_id"),
            customer_id=data.get("customer_id"),
            ticket_id=data.get("ticket_id"),
            field_service_id=data.get("field_service_id"),
            charge_boundary=charge_boundary,
            title=str(data.get("title") or "有偿售后报价"),
            status=QUOTE_DRAFT,
            payment_status=PAYMENT_UNPAID,
            created_by=created_by,
            remark=data.get("remark"),
        )
        self.db.add(quote)
        self.db.flush()

        for raw in lines:
            line_type = raw.get("line_type") or LINE_OTHER
            if line_type not in LINE_TYPES:
                raise ValueError(f"非法明细类型: {line_type}")
            qty = Decimal(str(raw.get("quantity") or 1))
            unit_sale = _d(raw.get("unit_sale_price"))
            unit_cost = _d(raw.get("unit_cost"))
            # 仅通过 relationship.append 关联，避免 quote_id + append 双重入集合
            line = AfterSalesPaidQuoteLine(
                tenant_id=self.tenant_id,
                line_type=line_type,
                item_code=raw.get("item_code"),
                item_name=str(raw.get("item_name") or line_type),
                quantity=qty,
                unit=raw.get("unit") or "EA",
                unit_sale_price=unit_sale,
                unit_cost=unit_cost,
                sale_amount=_money(qty * unit_sale),
                cost_amount=_money(qty * unit_cost),
                spare_part_id=raw.get("spare_part_id"),
                remark=raw.get("remark"),
            )
            quote.lines.append(line)

        self.db.flush()
        self._recalc(quote)
        self.db.flush()
        return quote

    def send(self, quote_id: int) -> AfterSalesPaidQuote:
        quote = self.get(quote_id)
        if quote.status not in {QUOTE_DRAFT, QUOTE_SENT}:
            raise ValueError("仅草稿/已发送状态可发送客户")
        quote.status = QUOTE_SENT
        self.db.add(quote)
        self.db.flush()
        return quote

    def confirm(self, quote_id: int) -> AfterSalesPaidQuote:
        quote = self.get(quote_id)
        if quote.status not in {QUOTE_SENT, QUOTE_DRAFT}:
            raise ValueError("当前状态不可客户确认")
        quote.status = QUOTE_CONFIRMED
        quote.customer_confirmed_at = datetime.utcnow()
        self.db.add(quote)
        self.db.flush()
        return quote

    def fulfill(self, quote_id: int, *, actor_id: Optional[int] = None) -> AfterSalesPaidQuote:
        """服务完工 / 备件出库：记售后收入与备件成本到独立台账，绝不写入 ProjectCost。"""
        quote = self.get(quote_id)
        if quote.status not in {QUOTE_CONFIRMED, QUOTE_FULFILLED}:
            raise ValueError("须客户确认后方可完工出库")
        if quote.status == QUOTE_FULFILLED:
            return quote

        quote.status = QUOTE_FULFILLED
        quote.fulfilled_at = datetime.utcnow()
        self.db.add(quote)
        self.db.flush()

        # 收入：售价合计
        if _d(quote.total_sale_amount) > 0:
            post_after_sales_cost(
                self.db,
                project_id=quote.project_id,
                amount=_d(quote.total_sale_amount),
                cost_category="AFTER_SALES_REVENUE",
                is_warranty=False,
                source_type="after_sales_paid_quote",
                source_id=quote.id,
                source_no=quote.quote_no,
                description=f"有偿售后报价收入 {quote.quote_no}",
                cost_date=date.today(),
                tenant_id=self.tenant_id,
                ticket_id=quote.ticket_id,
                field_service_id=quote.field_service_id,
                created_by=actor_id,
                entry_type=ENTRY_TYPE_REVENUE,
                expense_category=REVENUE_CATEGORY_AFTER_SALES,
            )

        # 成本：备件 + 服务/差旅成本（期间售后费用，不进原项目 COGS）
        cost_total = _d(quote.total_cost_amount)
        if cost_total > 0:
            post_after_sales_cost(
                self.db,
                project_id=quote.project_id,
                amount=cost_total,
                cost_category="BILLABLE_FULFILLMENT_COST",
                is_warranty=False,
                source_type="after_sales_paid_quote_cost",
                source_id=quote.id,
                source_no=quote.quote_no,
                description=f"有偿售后履约成本 {quote.quote_no}",
                cost_date=date.today(),
                tenant_id=self.tenant_id,
                ticket_id=quote.ticket_id,
                field_service_id=quote.field_service_id,
                created_by=actor_id,
                entry_type=ENTRY_TYPE_EXPENSE,
                expense_category=EXPENSE_CATEGORY_AFTER_SALES,
            )
        self.db.flush()
        return quote

    def record_payment(
        self,
        quote_id: int,
        amount: Decimal,
        *,
        actor_id: Optional[int] = None,
    ) -> AfterSalesPaidQuote:
        quote = self.get(quote_id)
        if quote.status == QUOTE_CANCELLED:
            raise ValueError("已取消报价不可收款")
        pay = _d(amount)
        if pay <= 0:
            raise ValueError("收款金额须大于 0")
        total = _d(quote.total_sale_amount)
        already = _d(quote.paid_amount)
        outstanding = _d(total - already)
        if outstanding <= 0:
            raise ValueError("该报价已收齐，不可重复收款")
        if pay > outstanding:
            raise ValueError("收款金额不可超过未结余额")
        quote.paid_amount = _money(already + pay)
        if quote.paid_amount >= total and total > 0:
            quote.payment_status = PAYMENT_PAID
            quote.paid_at = datetime.utcnow()
        elif quote.paid_amount > 0:
            quote.payment_status = PAYMENT_PARTIAL
        else:
            quote.payment_status = PAYMENT_UNPAID
        self.db.add(quote)
        self.db.flush()
        return quote

    def cancel(self, quote_id: int) -> AfterSalesPaidQuote:
        quote = self.get(quote_id)
        if quote.status == QUOTE_FULFILLED:
            raise ValueError("已履约报价不可取消")
        quote.status = QUOTE_CANCELLED
        self.db.add(quote)
        self.db.flush()
        return quote
