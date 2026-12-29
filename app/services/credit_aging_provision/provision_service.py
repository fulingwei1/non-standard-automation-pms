# -*- coding: utf-8 -*-
"""账龄分层与坏账准备（预期信用损失）测算。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.credit_aging_provision import (
    CapIndividualProvision,
    CapProvisionRate,
    CapProvisionWorksheet,
    CapProvisionWorksheetLine,
)
from app.services.credit_aging_provision.aging import (
    bucket_for_dates,
    empty_bucket_totals,
)
from app.services.credit_aging_provision.amounts import ZERO, apply_rate, money, pct
from app.services.credit_aging_provision.ar_balance import list_open_ar_rows
from app.services.credit_aging_provision.audit import write_audit
from app.services.credit_aging_provision.constants import (
    AGING_BUCKETS,
    DEFAULT_PORTFOLIO_RATES,
    INDIVIDUAL_REASONS,
)


def ensure_default_rates(db: Session, tenant_id: int, actor_id: int = None) -> None:
    existing = {
        r.aging_bucket
        for r in db.query(CapProvisionRate)
        .filter(CapProvisionRate.tenant_id == tenant_id)
        .all()
    }
    for bucket in AGING_BUCKETS:
        if bucket in existing:
            continue
        db.add(
            CapProvisionRate(
                tenant_id=tenant_id,
                aging_bucket=bucket,
                rate_pct=DEFAULT_PORTFOLIO_RATES[bucket],
                updated_by=actor_id,
            )
        )
    db.flush()


def get_rate_map(db: Session, tenant_id: int) -> Dict[str, Decimal]:
    ensure_default_rates(db, tenant_id)
    rows = (
        db.query(CapProvisionRate)
        .filter(CapProvisionRate.tenant_id == tenant_id)
        .all()
    )
    return {r.aging_bucket: pct(r.rate_pct) for r in rows}


def update_rates(
    db: Session,
    tenant_id: int,
    actor_id: int,
    rates: Dict[str, Decimal],
) -> List[CapProvisionRate]:
    ensure_default_rates(db, tenant_id, actor_id)
    result = []
    for bucket, rate in rates.items():
        if bucket not in AGING_BUCKETS:
            raise ValueError(f"无效账龄段: {bucket}")
        row = (
            db.query(CapProvisionRate)
            .filter(
                CapProvisionRate.tenant_id == tenant_id,
                CapProvisionRate.aging_bucket == bucket,
            )
            .first()
        )
        row.rate_pct = pct(rate)
        row.updated_by = actor_id
        result.append(row)
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="UPDATE_RATES",
        entity_type="CapProvisionRate",
        detail=str({k: str(pct(v)) for k, v in rates.items()}),
    )
    db.flush()
    return result


def _active_individual_map(
    db: Session, tenant_id: int
) -> Dict[tuple, CapIndividualProvision]:
    """(customer_id, invoice_id|None) -> 最新有效单项。"""
    rows = (
        db.query(CapIndividualProvision)
        .filter(
            CapIndividualProvision.tenant_id == tenant_id,
            CapIndividualProvision.is_active.is_(True),
        )
        .order_by(CapIndividualProvision.id.desc())
        .all()
    )
    mapping: Dict[tuple, CapIndividualProvision] = {}
    for row in rows:
        key = (row.customer_id, row.invoice_id)
        if key not in mapping:
            mapping[key] = row
        if row.invoice_id is None and (row.customer_id, None) not in mapping:
            mapping[(row.customer_id, None)] = row
    return mapping


def _pick_individual(
    mapping: Dict[tuple, CapIndividualProvision],
    customer_id: int,
    invoice_id: Optional[int],
) -> Optional[CapIndividualProvision]:
    if invoice_id is not None and (customer_id, invoice_id) in mapping:
        return mapping[(customer_id, invoice_id)]
    return mapping.get((customer_id, None))


def _individual_amount(
    rule: CapIndividualProvision, unpaid: Decimal
) -> Decimal:
    if rule.provision_amount is not None:
        return min(money(rule.provision_amount), unpaid)
    return apply_rate(unpaid, rule.provision_pct)


def calculate_aging_provision(
    db: Session,
    tenant_id: int,
    *,
    as_of: Optional[date] = None,
    aging_basis: str = "ISSUE_DATE",
    customer_id: Optional[int] = None,
) -> Dict[str, Any]:
    """测算账龄分层与坏账准备（单项优先覆盖组合）。"""
    as_of = as_of or date.today()
    rates = get_rate_map(db, tenant_id)
    indiv = _active_individual_map(db, tenant_id)
    buckets = empty_bucket_totals()
    lines: List[Dict[str, Any]] = []
    total_ar = ZERO
    total_prov = ZERO

    for row in list_open_ar_rows(db, tenant_id, customer_id):
        inv = row["invoice"]
        unpaid = row["unpaid_amount"]
        cid = row["customer_id"]
        bucket, days, basis_date = bucket_for_dates(
            inv.issue_date, inv.due_date, as_of, aging_basis
        )
        rate = rates.get(bucket, DEFAULT_PORTFOLIO_RATES[bucket])
        portfolio_amt = apply_rate(unpaid, rate)
        rule = _pick_individual(indiv, cid, inv.id)
        if rule:
            ind_amt = _individual_amount(rule, unpaid)
            final_amt = ind_amt
            source = "INDIVIDUAL"
        else:
            ind_amt = ZERO
            final_amt = portfolio_amt
            source = "PORTFOLIO"

        buckets[bucket]["count"] += 1
        buckets[bucket]["amount"] = float(
            money(Decimal(str(buckets[bucket]["amount"])) + unpaid)
        )
        total_ar += unpaid
        total_prov += final_amt
        lines.append(
            {
                "customer_id": cid,
                "invoice_id": inv.id,
                "invoice_code": inv.invoice_code,
                "aging_bucket": bucket,
                "unpaid_amount": unpaid,
                "portfolio_rate_pct": rate,
                "portfolio_provision": portfolio_amt,
                "individual_provision": ind_amt,
                "final_provision": final_amt,
                "provision_source": source,
                "basis_date": basis_date,
                "aging_days": days,
            }
        )

    for key in buckets:
        buckets[key]["amount"] = float(money(buckets[key]["amount"]))

    return {
        "as_of_date": as_of.isoformat(),
        "aging_basis": aging_basis,
        "rates": {k: float(v) for k, v in rates.items()},
        "aging_buckets": buckets,
        "total_ar": money(total_ar),
        "total_provision": money(total_prov),
        "lines": lines,
    }


def create_worksheet(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    period: str,
    as_of: Optional[date] = None,
    aging_basis: str = "ISSUE_DATE",
    note: str = "",
) -> CapProvisionWorksheet:
    if len(period) != 7 or period[4] != "-":
        raise ValueError("会计期间格式应为 YYYY-MM")
    as_of = as_of or date.today()
    calc = calculate_aging_provision(
        db, tenant_id, as_of=as_of, aging_basis=aging_basis
    )
    last = (
        db.query(CapProvisionWorksheet)
        .filter(
            CapProvisionWorksheet.tenant_id == tenant_id,
            CapProvisionWorksheet.period == period,
        )
        .order_by(CapProvisionWorksheet.version.desc())
        .first()
    )
    version = (last.version + 1) if last else 1
    ws = CapProvisionWorksheet(
        tenant_id=tenant_id,
        period=period,
        version=version,
        as_of_date=as_of,
        aging_basis=aging_basis,
        status="DRAFT",
        total_ar=money(calc["total_ar"]),
        total_provision=money(calc["total_provision"]),
        created_by=actor_id,
        note=note or "",
    )
    db.add(ws)
    db.flush()
    for line in calc["lines"]:
        db.add(
            CapProvisionWorksheetLine(
                tenant_id=tenant_id,
                worksheet_id=ws.id,
                customer_id=line["customer_id"],
                invoice_id=line["invoice_id"],
                invoice_code=line["invoice_code"] or "",
                aging_bucket=line["aging_bucket"],
                unpaid_amount=line["unpaid_amount"],
                portfolio_rate_pct=line["portfolio_rate_pct"],
                portfolio_provision=line["portfolio_provision"],
                individual_provision=line["individual_provision"],
                final_provision=line["final_provision"],
                provision_source=line["provision_source"],
                basis_date=line["basis_date"],
                aging_days=line["aging_days"],
            )
        )
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="CREATE_WORKSHEET",
        entity_type="CapProvisionWorksheet",
        entity_id=ws.id,
        detail=f"{period}v{version}",
    )
    db.flush()
    return ws


def finalize_worksheet(
    db: Session, tenant_id: int, actor_id: int, worksheet_id: int
) -> CapProvisionWorksheet:
    ws = (
        db.query(CapProvisionWorksheet)
        .filter(
            CapProvisionWorksheet.id == worksheet_id,
            CapProvisionWorksheet.tenant_id == tenant_id,
        )
        .first()
    )
    if not ws:
        raise ValueError("底稿不存在")
    if ws.status != "DRAFT":
        raise ValueError("仅草稿可定稿")
    ws.status = "FINALIZED"
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="FINALIZE_WORKSHEET",
        entity_type="CapProvisionWorksheet",
        entity_id=ws.id,
        detail=ws.period,
    )
    db.flush()
    return ws


def add_individual_provision(
    db: Session,
    tenant_id: int,
    actor_id: int,
    *,
    customer_id: int,
    reason: str,
    provision_pct: Decimal = Decimal("100"),
    provision_amount: Optional[Decimal] = None,
    invoice_id: Optional[int] = None,
    note: str = "",
) -> CapIndividualProvision:
    if reason not in INDIVIDUAL_REASONS:
        raise ValueError(f"无效单项原因: {reason}")
    row = CapIndividualProvision(
        tenant_id=tenant_id,
        customer_id=customer_id,
        invoice_id=invoice_id,
        reason=reason,
        provision_pct=pct(provision_pct),
        provision_amount=money(provision_amount) if provision_amount is not None else None,
        is_active=True,
        note=note or "",
        created_by=actor_id,
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="ADD_INDIVIDUAL",
        entity_type="CapIndividualProvision",
        entity_id=row.id,
        customer_id=customer_id,
        detail=reason,
    )
    return row


def worksheet_lines(
    db: Session, tenant_id: int, worksheet_id: int
) -> List[CapProvisionWorksheetLine]:
    return (
        db.query(CapProvisionWorksheetLine)
        .filter(
            CapProvisionWorksheetLine.tenant_id == tenant_id,
            CapProvisionWorksheetLine.worksheet_id == worksheet_id,
        )
        .order_by(CapProvisionWorksheetLine.id)
        .all()
    )
