"""BOM 计划成本 vs 净领料成本 vs 账面项目直接材料成本三账核对。"""

import csv
import json
from decimal import Decimal
from io import StringIO
from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.project import Project, ProjectCost
from app.models.workshop_material_cost_bridge import WmcBomQuota
from .constants import SOURCE_TYPE, SOURCE_TYPE_REV
from .quota import money, qty, net_cost, net_qty_map, require_tenant


def _bom_standard_cost(db: Session, tenant_id: int, project_id: int) -> Decimal:
    rows = (
        db.query(WmcBomQuota)
        .filter_by(tenant_id=tenant_id, project_id=project_id, is_active=True)
        .all()
    )
    total = Decimal("0.00")
    for row in rows:
        total += money(qty(row.planned_qty) * qty(row.standard_unit_price))
    return money(total)


def _booked_direct_material(db: Session, tenant_id: int, project_id: int) -> Decimal:
    value = (
        db.query(func.coalesce(func.sum(ProjectCost.amount), 0))
        .filter(
            ProjectCost.tenant_id == tenant_id,
            ProjectCost.project_id == project_id,
            ProjectCost.cost_type == "MATERIAL",
            ProjectCost.cost_basis == "ACTUAL",
            ProjectCost.source_type.in_([SOURCE_TYPE, SOURCE_TYPE_REV]),
        )
        .scalar()
    )
    return money(value)


def _loss_rate(db: Session, tenant_id: int, project_id: int) -> tuple:
    quotas = (
        db.query(WmcBomQuota)
        .filter_by(tenant_id=tenant_id, project_id=project_id, is_active=True)
        .all()
    )
    if not quotas:
        return Decimal("0"), Decimal("0.05")
    nets = net_qty_map(db, tenant_id, project_id)
    planned_total = Decimal("0")
    net_total = Decimal("0")
    limit = qty(quotas[0].loss_rate_limit)
    for row in quotas:
        planned_total += qty(row.planned_qty)
        net_total += nets.get(row.material_id, Decimal("0"))
        if qty(row.loss_rate_limit) > limit:
            limit = qty(row.loss_rate_limit)
    if planned_total <= 0:
        return Decimal("0"), limit
    rate = (net_total - planned_total) / planned_total
    if rate < 0:
        rate = Decimal("0")
    return qty(rate), limit


def variance_board(
    db: Session,
    user,
    project_id: Optional[int] = None,
    month: Optional[str] = None,
) -> dict:
    tid = require_tenant(user)
    q = db.query(Project).filter(Project.tenant_id == tid)
    if project_id:
        q = q.filter(Project.id == project_id)
    projects = q.order_by(Project.id).all()

    rows: List[dict] = []
    mismatch = 0
    over_loss = 0
    for project in projects:
        bom_cost = _bom_standard_cost(db, tid, project.id)
        issue_cost = net_cost(db, tid, project.id, period=month)
        booked = _booked_direct_material(db, tid, project.id)
        loss, limit = _loss_rate(db, tid, project.id)
        flags = []
        if bom_cost != issue_cost or issue_cost != booked or bom_cost != booked:
            if bom_cost or issue_cost or booked:
                flags.append("THREE_WAY_MISMATCH")
                mismatch += 1
        if loss > limit:
            flags.append("OVER_LOSS")
            over_loss += 1
        if not flags and not (bom_cost or issue_cost or booked):
            continue
        rows.append(
            {
                "project_id": project.id,
                "project_code": getattr(project, "code", "") or "",
                "project_name": getattr(project, "name", "") or "",
                "bom_standard_cost": bom_cost,
                "net_issue_cost": issue_cost,
                "booked_direct_material": booked,
                "loss_rate": loss,
                "loss_rate_limit": limit,
                "flags": flags,
            }
        )
    return {
        "month": month,
        "rows": rows,
        "summary": {
            "projects": len(rows),
            "mismatch": mismatch,
            "over_loss": over_loss,
        },
    }


def export_ipo_workbook(db: Session, user, fmt: str = "json", month: Optional[str] = None):
    board = variance_board(db, user, month=month)
    headers = [
        "project_id",
        "project_code",
        "project_name",
        "bom_standard_cost",
        "net_issue_cost",
        "booked_direct_material",
        "loss_rate",
        "loss_rate_limit",
        "flags",
    ]
    if fmt == "csv":
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        for row in board["rows"]:
            writer.writerow(
                [
                    row["project_id"],
                    row["project_code"],
                    row["project_name"],
                    str(row["bom_standard_cost"]),
                    str(row["net_issue_cost"]),
                    str(row["booked_direct_material"]),
                    str(row["loss_rate"]),
                    str(row["loss_rate_limit"]),
                    "|".join(row["flags"]),
                ]
            )
        return buf.getvalue(), "text/csv", "ipo-material-reconcile.csv"
    payload = json.dumps(board, ensure_ascii=False, default=str, indent=2)
    return payload, "application/json", "ipo-material-reconcile.json"
