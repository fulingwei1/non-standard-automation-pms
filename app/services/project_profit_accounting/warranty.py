# -*- coding: utf-8 -*-
"""预计负债—产品质量保证：计提、冲减、转回。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_profit_accounting import (
    ProjectPostAcceptanceExpense,
    WarrantyProvisionLedger,
    WarrantyProvisionRateConfig,
)
from app.services.project_profit_accounting.constants import (
    DEFAULT_PROVISION_RATE,
    ENTRY_ACCRUAL,
    ENTRY_REVERSE,
    ENTRY_UTILIZE,
    MAX_PROVISION_RATE,
    MIN_PROVISION_RATE,
    TREATMENT_PROVISION,
    TREATMENT_SELLING,
)
from app.services.project_profit_accounting.revenue import money, resolve_revenue_ex_tax


ZERO = Decimal("0.00")


def get_provision_rate(
    db: Session,
    tenant_id: int,
    project_type: Optional[str] = None,
) -> Decimal:
    """按租户/项目类型取计提比例，缺省 2%。"""
    if project_type:
        typed = (
            db.query(WarrantyProvisionRateConfig)
            .filter(
                WarrantyProvisionRateConfig.tenant_id == tenant_id,
                WarrantyProvisionRateConfig.project_type == project_type,
                WarrantyProvisionRateConfig.is_active.is_(True),
            )
            .first()
        )
        if typed:
            return money(typed.provision_rate)
    default_row = (
        db.query(WarrantyProvisionRateConfig)
        .filter(
            WarrantyProvisionRateConfig.tenant_id == tenant_id,
            WarrantyProvisionRateConfig.project_type.is_(None),
            WarrantyProvisionRateConfig.is_active.is_(True),
        )
        .first()
    )
    if default_row:
        return money(default_row.provision_rate)
    return DEFAULT_PROVISION_RATE


def upsert_provision_rate(
    db: Session,
    tenant_id: int,
    provision_rate: Decimal,
    project_type: Optional[str] = None,
    created_by: Optional[int] = None,
    remark: Optional[str] = None,
) -> WarrantyProvisionRateConfig:
    rate = money(provision_rate)
    if rate < MIN_PROVISION_RATE or rate > MAX_PROVISION_RATE:
        raise ValueError(
            f"计提比例应在 {MIN_PROVISION_RATE}%–{MAX_PROVISION_RATE}% 之间"
        )
    query = db.query(WarrantyProvisionRateConfig).filter(
        WarrantyProvisionRateConfig.tenant_id == tenant_id,
    )
    if project_type is None:
        query = query.filter(WarrantyProvisionRateConfig.project_type.is_(None))
    else:
        query = query.filter(WarrantyProvisionRateConfig.project_type == project_type)
    row = query.first()
    if row:
        row.provision_rate = rate
        row.is_active = True
        if remark is not None:
            row.remark = remark
    else:
        row = WarrantyProvisionRateConfig(
            tenant_id=tenant_id,
            project_type=project_type,
            provision_rate=rate,
            is_active=True,
            remark=remark,
            created_by=created_by,
        )
        db.add(row)
    db.flush()
    return row


def current_balance(db: Session, project_id: int, tenant_id: Optional[int] = None) -> Decimal:
    query = db.query(WarrantyProvisionLedger).filter(
        WarrantyProvisionLedger.project_id == project_id
    )
    if tenant_id is not None:
        query = query.filter(WarrantyProvisionLedger.tenant_id == tenant_id)
    latest = query.order_by(
        WarrantyProvisionLedger.id.desc()
    ).first()
    if latest:
        return money(latest.balance_after)
    return ZERO


def _append_entry(
    db: Session,
    *,
    tenant_id: int,
    project_id: int,
    entry_type: str,
    amount: Decimal,
    entry_date: date,
    created_by: Optional[int] = None,
    provision_rate: Optional[Decimal] = None,
    revenue_base: Optional[Decimal] = None,
    source_type: Optional[str] = None,
    source_id: Optional[int] = None,
    source_no: Optional[str] = None,
    expense_id: Optional[int] = None,
    remark: Optional[str] = None,
) -> WarrantyProvisionLedger:
    amount = money(amount)
    if amount <= 0:
        raise ValueError("台账金额必须为正数")
    balance = current_balance(db, project_id, tenant_id)
    if entry_type == ENTRY_ACCRUAL:
        new_balance = balance + amount
    elif entry_type in (ENTRY_UTILIZE, ENTRY_REVERSE):
        if amount > balance:
            raise ValueError("冲减/转回金额不能超过预计负债余额")
        new_balance = balance - amount
    else:
        raise ValueError(f"未知台账类型: {entry_type}")

    entry = WarrantyProvisionLedger(
        tenant_id=tenant_id,
        project_id=project_id,
        entry_type=entry_type,
        entry_date=entry_date,
        amount=amount,
        balance_after=new_balance,
        provision_rate=provision_rate,
        revenue_base=revenue_base,
        source_type=source_type,
        source_id=source_id,
        source_no=source_no,
        expense_id=expense_id,
        remark=remark,
        created_by=created_by,
    )
    db.add(entry)
    db.flush()
    return entry


def accrue_on_final_acceptance(
    db: Session,
    project: Project,
    entry_date: Optional[date] = None,
    created_by: Optional[int] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """终验确认收入时计提产品质量保证预计负债。"""
    if project.tenant_id is None:
        raise ValueError("项目缺少租户，无法计提预计负债")
    existing = (
        db.query(WarrantyProvisionLedger)
        .filter(
            WarrantyProvisionLedger.tenant_id == project.tenant_id,
            WarrantyProvisionLedger.project_id == project.id,
            WarrantyProvisionLedger.entry_type == ENTRY_ACCRUAL,
        )
        .first()
    )
    if existing and not force:
        return {
            "accrued": False,
            "reason": "already_accrued",
            "entry_id": existing.id,
            "amount": float(money(existing.amount)),
            "balance": float(current_balance(db, project.id, project.tenant_id)),
        }

    revenue = resolve_revenue_ex_tax(db, project)
    if revenue.revenue_ex_tax <= 0:
        raise ValueError("缺少不含税确认收入，无法计提预计负债")

    project_type = getattr(project, "project_type", None) or getattr(
        project, "product_category", None
    )
    rate = get_provision_rate(db, project.tenant_id, project_type)
    amount = money(revenue.revenue_ex_tax * rate / Decimal("100"))
    entry = _append_entry(
        db,
        tenant_id=project.tenant_id,
        project_id=project.id,
        entry_type=ENTRY_ACCRUAL,
        amount=amount,
        entry_date=entry_date or date.today(),
        created_by=created_by,
        provision_rate=rate,
        revenue_base=revenue.revenue_ex_tax,
        source_type="FINAL_ACCEPTANCE",
        remark=f"按不含税收入 {revenue.revenue_ex_tax} × {rate}% 计提",
    )
    return {
        "accrued": True,
        "entry_id": entry.id,
        "amount": float(amount),
        "provision_rate": float(rate),
        "revenue_base": float(revenue.revenue_ex_tax),
        "balance": float(money(entry.balance_after)),
    }


def offset_with_expense(
    db: Session,
    expense: ProjectPostAcceptanceExpense,
    created_by: Optional[int] = None,
) -> Dict[str, Any]:
    """
    质保期内支出优先冲减预计负债；超额部分计入销售费用-售后质保费。
    """
    amount = money(expense.amount)
    balance = current_balance(db, expense.project_id, expense.tenant_id)
    offset = money(min(amount, balance))
    excess = money(amount - offset)

    expense.provision_offset_amount = offset
    expense.excess_selling_amount = excess
    if offset > 0:
        expense.accounting_treatment = TREATMENT_PROVISION
        _append_entry(
            db,
            tenant_id=expense.tenant_id,
            project_id=expense.project_id,
            entry_type=ENTRY_UTILIZE,
            amount=offset,
            entry_date=expense.expense_date or date.today(),
            created_by=created_by,
            source_type=expense.source_type,
            source_id=expense.source_id,
            source_no=expense.source_no,
            expense_id=expense.id,
            remark="质保支出冲减预计负债",
        )
    else:
        expense.accounting_treatment = TREATMENT_SELLING
    if excess > 0 and offset <= 0:
        expense.accounting_treatment = TREATMENT_SELLING
    elif excess > 0 and offset > 0:
        expense.accounting_treatment = TREATMENT_PROVISION

    db.add(expense)
    db.flush()
    return {
        "offset_amount": float(offset),
        "excess_selling_amount": float(excess),
        "balance": float(current_balance(db, expense.project_id, expense.tenant_id)),
        "accounting_treatment": expense.accounting_treatment,
    }


def reverse_remaining(
    db: Session,
    project: Project,
    entry_date: Optional[date] = None,
    created_by: Optional[int] = None,
    remark: Optional[str] = None,
) -> Dict[str, Any]:
    """质保期满剩余余额转回（审计留痕）。"""
    if project.tenant_id is None:
        raise ValueError("项目缺少租户")
    balance = current_balance(db, project.id, project.tenant_id)
    if balance <= 0:
        return {"reversed": False, "amount": 0.0, "reason": "zero_balance"}
    entry = _append_entry(
        db,
        tenant_id=project.tenant_id,
        project_id=project.id,
        entry_type=ENTRY_REVERSE,
        amount=balance,
        entry_date=entry_date or date.today(),
        created_by=created_by,
        source_type="WARRANTY_EXPIRE",
        remark=remark or "质保期满预计负债转回",
    )
    return {
        "reversed": True,
        "entry_id": entry.id,
        "amount": float(balance),
        "balance": float(money(entry.balance_after)),
    }


def provision_net_impact(db: Session, project_id: int, tenant_id: Optional[int] = None) -> Dict[str, Decimal]:
    """
    预计负债对净利润的净影响：
    - 计提计入费用（减少净利润）
    - 冲减不重复计费用（支出已在期间费用中，冲减只是重分类）
    - 转回冲减费用（增加净利润）
    净利润公式中：warranty_provision_net = 计提 − 转回
    （冲减对应的支出已计入 post_acceptance / excess selling）
    """
    query = db.query(
        WarrantyProvisionLedger.entry_type,
        func.coalesce(func.sum(WarrantyProvisionLedger.amount), 0),
    ).filter(WarrantyProvisionLedger.project_id == project_id)
    if tenant_id is not None:
        query = query.filter(WarrantyProvisionLedger.tenant_id == tenant_id)
    rows = {etype: money(total) for etype, total in query.group_by(WarrantyProvisionLedger.entry_type)}
    accrual = rows.get(ENTRY_ACCRUAL, ZERO)
    utilize = rows.get(ENTRY_UTILIZE, ZERO)
    reverse = rows.get(ENTRY_REVERSE, ZERO)
    return {
        "accrual": accrual,
        "utilize": utilize,
        "reverse": reverse,
        "balance": accrual - utilize - reverse,
        "net_expense": accrual - reverse,
    }


def list_ledger(
    db: Session, project_id: int, tenant_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    query = db.query(WarrantyProvisionLedger).filter(
        WarrantyProvisionLedger.project_id == project_id
    )
    if tenant_id is not None:
        query = query.filter(WarrantyProvisionLedger.tenant_id == tenant_id)
    rows = query.order_by(WarrantyProvisionLedger.id.asc()).all()
    return [
        {
            "id": r.id,
            "entry_type": r.entry_type,
            "entry_date": r.entry_date.isoformat() if r.entry_date else None,
            "amount": float(money(r.amount)),
            "balance_after": float(money(r.balance_after)),
            "provision_rate": float(money(r.provision_rate)) if r.provision_rate is not None else None,
            "revenue_base": float(money(r.revenue_base)) if r.revenue_base is not None else None,
            "source_type": r.source_type,
            "source_id": r.source_id,
            "source_no": r.source_no,
            "expense_id": r.expense_id,
            "remark": r.remark,
        }
        for r in rows
    ]
