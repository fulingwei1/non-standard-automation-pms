"""项目经济测算。合同应收保持价税合计，毛利按照可复核的未税金额计算。"""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple

from sqlalchemy import or_, func

from app.models.project import FinancialProjectCost
from app.models.sales.contracts import Contract
from app.services.cost.cost_basis import additional_financial_filter
from app.services.sales.contract.status_service import normalize_contract_status

ZERO = Decimal("0.00")


def rounded(n):
    return Decimal(n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Basis(NamedTuple):
    contract: Contract | None
    gross: Decimal
    net: Decimal | None
    reason: str


def _one(project, rows):
    declared = rounded(project.contract_amount or ZERO)
    if len(rows) != 1:
        return Basis(
            None, declared, None, "多份合同待分配" if rows else "缺少已签销售合同"
        )
    ref = rows[0]
    if (
        (project.contract_id and project.contract_id != ref.id)
        or ref.project_id not in (None, project.id)
        or (project.customer_id and project.customer_id != ref.customer_id)
    ):
        return Basis(None, declared, None, "项目与合同关联待核对")
    if normalize_contract_status(ref.status) not in {
        "SIGNED",
        "EXECUTING",
        "COMPLETED",
    }:
        return Basis(None, declared, None, "合同未签署或已取消")
    gross = ref.total_amount or ZERO
    if (
        gross <= 0
        or (declared and declared != gross)
        or (ref.amount_with_tax is not None and ref.amount_with_tax != gross)
    ):
        return Basis(ref, declared or gross, None, "项目与合同总额待核对")
    net = ref.amount_without_tax
    if net is None or not ZERO < net <= gross:
        return Basis(ref, gross, None, "未税合同额待核对")
    tax = ref.tax_amount
    if (
        tax is None
        or net + tax != gross
        or tax < 0
        or (ref.tax_rate is not None and rounded(net * ref.tax_rate / 100) != tax)
    ):
        return Basis(ref, gross, None, "合同价税合计待核对")
    return Basis(ref, gross, net, "")


def contract_bases(db, projects):
    """仅使用同一租户、指向本项目且金额能核对的销售合同。"""
    if not projects:
        return {}
    pids = [p.id for p in projects]
    ids = {p.contract_id for p in projects if p.contract_id}
    by_id = {}
    by_project = defaultdict(dict)
    for c in db.query(Contract).filter(
        Contract.tenant_id == projects[0].tenant_id,
        func.lower(Contract.contract_type) == "sales",
        or_(Contract.id.in_(ids), Contract.project_id.in_(pids)),
    ):
        by_id[c.id] = c
        if c.project_id and normalize_contract_status(c.status) in {
            "SIGNED",
            "EXECUTING",
            "COMPLETED",
        }:
            by_project[c.project_id][c.id] = c
    results = {}
    for p in projects:
        if p.tenant_id != projects[0].tenant_id:
            raise ValueError("合同测算须限定在同一公司")
        refs = by_project[p.id].copy()
        if p.contract_id and p.contract_id in by_id:
            refs[p.contract_id] = by_id[p.contract_id]
        results[p.id] = _one(p, list(refs.values()))
    return results


def unreconciled(db, projects):
    if not projects:
        return set()
    return {
        pid
        for (pid,) in db.query(FinancialProjectCost.project_id)
        .filter(
            FinancialProjectCost.tenant_id == projects[0].tenant_id,
            FinancialProjectCost.project_id.in_([p.id for p in projects]),
            additional_financial_filter(),
        )
        .distinct()
    }


def cost_check(project, actual, pending):
    if project.id in pending:
        return "财务原单尚未对齐"
    if actual <= 0:
        return "缺少实际成本明细"
    if project.actual_cost is None or project.actual_cost != actual:
        return "项目主档与实际成本明细未对平"
    return ""


def margin(net, cost):
    if net is None or net <= 0 or cost is None or cost <= 0:
        return None
    return rounded((net - cost) * 100 / net)
