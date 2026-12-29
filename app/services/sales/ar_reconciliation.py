# -*- coding: utf-8 -*-
"""
合同 / 开票 / 回款 / 应收对账闭环服务

统一金额精度（Decimal）、超额硬校验、合同与收款计划状态同步。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import InvoiceStatusEnum
from app.models.project.financial import ProjectPaymentPlan
from app.models.sales import Contract, Invoice

MONEY_QUANT = Decimal("0.01")
ZERO = Decimal("0.00")
CANCELLED = InvoiceStatusEnum.CANCELLED.value
ISSUED = InvoiceStatusEnum.ISSUED.value
RED_CREDIT = "RED_CREDIT"


class ArValidationError(ValueError):
    """对账硬校验失败"""


def money(value: Any) -> Decimal:
    """金额统一量化到分（四舍五入）。"""
    return Decimal(str(value if value is not None else 0)).quantize(
        MONEY_QUANT, rounding=ROUND_HALF_UP
    )


def invoice_total(invoice: Invoice) -> Decimal:
    if invoice.total_amount is not None:
        return money(invoice.total_amount)
    return money(invoice.amount)


def invoice_paid(invoice: Invoice) -> Decimal:
    return money(invoice.paid_amount)


def invoice_unpaid(invoice: Invoice) -> Decimal:
    return money(invoice_total(invoice) - invoice_paid(invoice))


def sync_invoice_payment_status(invoice: Invoice) -> str:
    """按已收/总额同步 payment_status，返回新状态。"""
    paid = invoice_paid(invoice)
    total = invoice_total(invoice)
    if total < ZERO:
        # 红冲票：已冲减视为 REVERSED
        invoice.payment_status = "REVERSED"
    elif paid >= total and total > ZERO:
        invoice.payment_status = "PAID"
    elif paid > ZERO:
        invoice.payment_status = "PARTIAL"
    else:
        invoice.payment_status = "PENDING"
    return invoice.payment_status


def validate_payment_amount(invoice: Invoice, amount: Any) -> Decimal:
    """校验回款金额：必须 >0 且累计不得超过发票含税总额。"""
    pay = money(amount)
    if pay <= ZERO:
        raise ArValidationError("回款金额必须大于0")
    unpaid = invoice_unpaid(invoice)
    if pay > unpaid:
        raise ArValidationError(f"回款金额不能超过未收金额 {unpaid}")
    return pay


def _active_invoice_total_expr():
    """累计开票含税：含红冲负数，排除作废原票。"""
    return func.coalesce(
        func.sum(
            func.coalesce(Invoice.total_amount, Invoice.amount, 0)
        ),
        0,
    )


def contracted_invoiced_total(
    db: Session,
    contract_id: int,
    *,
    exclude_invoice_id: Optional[int] = None,
) -> Decimal:
    query = db.query(_active_invoice_total_expr()).filter(
        Invoice.contract_id == contract_id,
        func.upper(func.coalesce(Invoice.status, "")) != CANCELLED,
    )
    if exclude_invoice_id is not None:
        query = query.filter(Invoice.id != exclude_invoice_id)
    return money(query.scalar() or 0)


def validate_invoice_against_contract(
    db: Session,
    contract: Contract,
    new_invoice_total: Any,
    *,
    exclude_invoice_id: Optional[int] = None,
) -> Decimal:
    """
    累计开票含税总额不得超过合同含税总额。
    红冲（负金额）允许冲减占用额度。
    """
    new_total = money(new_invoice_total)
    contract_amount = money(contract.total_amount) if contract.total_amount is not None else ZERO
    if contract_amount <= ZERO:
        return new_total

    # 红冲冲减不触发上限
    if new_total <= ZERO:
        return new_total

    invoiced = contracted_invoiced_total(
        db, contract.id, exclude_invoice_id=exclude_invoice_id
    )
    after = money(invoiced + new_total)
    if after > contract_amount:
        raise ArValidationError(
            f"累计开票金额({after})超过合同含税总额({contract_amount})"
        )
    return new_total


def validate_payment_plans_sum(
    plan_amounts: Iterable[Any],
    contract_total: Any,
) -> Decimal:
    """各付款节点金额之和不得超过合同总额。"""
    total = money(sum((money(a) for a in plan_amounts), ZERO))
    limit = money(contract_total)
    if limit > ZERO and total > limit:
        raise ArValidationError(
            f"付款节点金额合计({total})超过合同总额({limit})"
        )
    return total


def sync_contract_from_invoices(db: Session, contract_id: int) -> Optional[Contract]:
    """
    按合同下有效发票重算已回款 / 未回款。
    已回款 = 所有非 CANCELLED 发票 paid_amount 之和（含红冲负数回滚）。
    """
    if not contract_id:
        return None

    contract = (
        db.query(Contract)
        .filter(Contract.id == contract_id)
        .with_for_update()
        .first()
    )
    if not contract:
        return None

    paid_sum = money(
        db.query(func.coalesce(func.sum(Invoice.paid_amount), 0))
        .filter(
            Invoice.contract_id == contract_id,
            func.upper(func.coalesce(Invoice.status, "")) != CANCELLED,
        )
        .scalar()
        or 0
    )

    contract.received_amount = paid_sum
    contract_total = money(contract.total_amount) if contract.total_amount is not None else ZERO
    contract.unreceived_amount = money(max(contract_total - paid_sum, ZERO))
    return contract


def _plan_status(planned: Decimal, actual: Decimal, invoice_amount: Decimal) -> str:
    if actual >= planned and planned > ZERO:
        return "COMPLETED"
    if actual > ZERO:
        return "PARTIAL"
    if invoice_amount > ZERO:
        return "INVOICED"
    return "PENDING"


def sync_payment_plan_from_invoice(db: Session, invoice: Invoice) -> Optional[ProjectPaymentPlan]:
    """同步发票关联的收款计划 actual_amount / status / invoice_*。"""
    plan: Optional[ProjectPaymentPlan] = None
    if invoice.payment_id:
        plan = (
            db.query(ProjectPaymentPlan)
            .filter(ProjectPaymentPlan.id == invoice.payment_id)
            .with_for_update()
            .first()
        )
    if plan is None and invoice.id:
        plan = (
            db.query(ProjectPaymentPlan)
            .filter(ProjectPaymentPlan.invoice_id == invoice.id)
            .with_for_update()
            .first()
        )
    if not plan:
        return None

    paid = invoice_paid(invoice)
    inv_total = invoice_total(invoice)
    # 红冲后原票 CANCELLED：计划回滚已收
    if (invoice.status or "").upper() == CANCELLED:
        paid = ZERO
        inv_total = ZERO

    plan.actual_amount = paid
    plan.invoice_amount = inv_total if inv_total > ZERO else plan.invoice_amount
    plan.invoice_id = invoice.id if (invoice.status or "").upper() != CANCELLED else plan.invoice_id
    if invoice.invoice_code:
        plan.invoice_no = invoice.invoice_code
    if invoice.issue_date:
        plan.invoice_date = invoice.issue_date
    if paid > ZERO and invoice.paid_date:
        plan.actual_date = invoice.paid_date

    planned = money(plan.planned_amount)
    plan.status = _plan_status(planned, paid, money(plan.invoice_amount or 0))
    return plan


def apply_payment_to_invoice(
    db: Session,
    invoice: Invoice,
    paid_amount: Any,
    paid_date: date,
    *,
    remark: Optional[str] = None,
    replace: bool = False,
) -> Invoice:
    """
    登记或覆盖发票回款（带行锁 + 超额硬校验），并同步合同与收款计划。

    replace=False：累加；replace=True：覆盖 paid_amount。
    """
    locked = (
        db.query(Invoice)
        .filter(Invoice.id == invoice.id)
        .with_for_update()
        .first()
    )
    if not locked:
        raise ArValidationError("发票不存在")
    if (locked.status or "").upper() != ISSUED:
        raise ArValidationError("只有已开票的发票才能记录收款")

    if replace:
        target = money(paid_amount)
        if target < ZERO:
            raise ArValidationError("已收款金额不能为负")
        total = invoice_total(locked)
        if target > total:
            raise ArValidationError(f"已收款金额不能超过发票金额 {total}")
        locked.paid_amount = target
    else:
        pay = validate_payment_amount(locked, paid_amount)
        locked.paid_amount = money(invoice_paid(locked) + pay)

    locked.paid_date = paid_date
    sync_invoice_payment_status(locked)
    if remark:
        locked.remark = f"{locked.remark or ''}\n{remark}".strip()

    sync_contract_from_invoices(db, locked.contract_id)
    sync_payment_plan_from_invoice(db, locked)
    return locked


def clear_invoice_payment(db: Session, invoice: Invoice) -> Invoice:
    """撤销发票回款并同步合同 / 收款计划。"""
    locked = (
        db.query(Invoice)
        .filter(Invoice.id == invoice.id)
        .with_for_update()
        .first()
    )
    if not locked:
        raise ArValidationError("发票不存在")

    locked.paid_amount = ZERO
    locked.paid_date = None
    locked.payment_status = "PENDING"
    sync_contract_from_invoices(db, locked.contract_id)
    sync_payment_plan_from_invoice(db, locked)
    return locked


def ensure_not_already_paid(invoice: Invoice) -> None:
    if (invoice.payment_status or "").upper() == "PAID" and invoice_unpaid(invoice) <= ZERO:
        raise ArValidationError("发票已结清，不能重复核销")


def compute_tax_fields(
    amount: Any,
    tax_rate: Any,
    *,
    tax_amount: Any = None,
    total_amount: Any = None,
) -> tuple[Decimal, Decimal, Decimal]:
    """按不含税金额与税率补齐税额、价税合计。"""
    base = money(amount)
    rate = money(tax_rate) if tax_rate is not None else ZERO
    # tax_rate 存百分数（如 13）或小数（0.13）
    rate_factor = rate / Decimal("100") if rate > Decimal("1") else rate
    tax = money(tax_amount) if tax_amount is not None else money(base * rate_factor)
    total = money(total_amount) if total_amount is not None else money(base + tax)
    return base, tax, total


def existing_plan_amounts_for_contract(
    db: Session,
    contract_id: int,
    *,
    exclude_plan_id: Optional[int] = None,
) -> list[Decimal]:
    query = db.query(ProjectPaymentPlan.planned_amount).filter(
        ProjectPaymentPlan.contract_id == contract_id
    )
    if exclude_plan_id is not None:
        query = query.filter(ProjectPaymentPlan.id != exclude_plan_id)
    return [money(row[0]) for row in query.all()]
