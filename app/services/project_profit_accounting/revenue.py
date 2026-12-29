# -*- coding: utf-8 -*-
"""统一不含税确认收入口径。"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, NamedTuple, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.sales.contracts import Contract
from app.services.project_profit_accounting.constants import (
    DEFAULT_VAT_RATE,
    REVENUE_BASIS_CONTRACT_NET,
    REVENUE_BASIS_GROSS_DERIVED,
    REVENUE_BASIS_MISSING,
)


ZERO = Decimal("0.00")


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return ZERO


class RevenueResult(NamedTuple):
    revenue_ex_tax: Decimal
    revenue_basis: str
    tax_rate: Decimal
    revenue_with_tax: Decimal
    contract_id: Optional[int]
    note: str


def _contract_for_project(db: Session, project: Project) -> Optional[Contract]:
    if project.contract_id:
        ref = db.query(Contract).filter(Contract.id == project.contract_id).first()
        if ref:
            return ref
    query = db.query(Contract).filter(Contract.project_id == project.id)
    if project.tenant_id is not None:
        query = query.filter(Contract.tenant_id == project.tenant_id)
    rows = query.order_by(Contract.id.desc()).all()
    if len(rows) == 1:
        return rows[0]
    return None


def resolve_revenue_ex_tax(
    db: Session,
    project: Project,
    default_tax_rate: Decimal = DEFAULT_VAT_RATE,
) -> RevenueResult:
    """
    优先取合同未税金额；仅有含税合同额时按增值税率折算未税，并标注口径。
    """
    contract = _contract_for_project(db, project)
    if contract is not None:
        net = money(contract.amount_without_tax)
        gross = money(
            contract.amount_with_tax
            if contract.amount_with_tax is not None
            else contract.total_amount
        )
        rate = money(contract.tax_rate) if contract.tax_rate is not None else default_tax_rate
        if net > 0:
            return RevenueResult(
                revenue_ex_tax=net,
                revenue_basis=REVENUE_BASIS_CONTRACT_NET,
                tax_rate=rate,
                revenue_with_tax=gross if gross > 0 else money(net * (1 + rate / 100)),
                contract_id=contract.id,
                note="合同未税金额",
            )
        if gross > 0:
            derived = money(gross / (1 + rate / Decimal("100")))
            return RevenueResult(
                revenue_ex_tax=derived,
                revenue_basis=REVENUE_BASIS_GROSS_DERIVED,
                tax_rate=rate,
                revenue_with_tax=gross,
                contract_id=contract.id,
                note=f"合同含税金额按税率 {rate}% 折算未税",
            )

    gross = money(project.contract_amount)
    if gross > 0:
        derived = money(gross / (1 + default_tax_rate / Decimal("100")))
        return RevenueResult(
            revenue_ex_tax=derived,
            revenue_basis=REVENUE_BASIS_GROSS_DERIVED,
            tax_rate=default_tax_rate,
            revenue_with_tax=gross,
            contract_id=None,
            note=f"项目含税合同额按默认税率 {default_tax_rate}% 折算未税",
        )

    return RevenueResult(
        revenue_ex_tax=ZERO,
        revenue_basis=REVENUE_BASIS_MISSING,
        tax_rate=default_tax_rate,
        revenue_with_tax=ZERO,
        contract_id=None,
        note="缺少可确认收入",
    )


def revenue_dict(result: RevenueResult) -> Dict[str, Any]:
    return {
        "revenue_ex_tax": float(result.revenue_ex_tax),
        "revenue_basis": result.revenue_basis,
        "tax_rate": float(result.tax_rate),
        "revenue_with_tax": float(result.revenue_with_tax),
        "contract_id": result.contract_id,
        "note": result.note,
    }
