# -*- coding: utf-8 -*-
"""双边项目物料成本冲回/补计。"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.project import ProjectCost
from app.services.cost.cost_basis import COST_BASIS_ACTUAL, sync_project_actual_cost
from app.services.cross_project_transfer_bridge.money import as_money


SOURCE_TYPE_TRANSFER = "CROSS_PROJECT_TRANSFER"
SOURCE_TYPE_RETURN = "CROSS_PROJECT_RETURN"
SOURCE_MODULE = "cross_project_transfer_bridge"


def post_material_cost(
    db: Session,
    *,
    tenant_id: int,
    project_id: int,
    amount: Decimal,
    source_type: str,
    source_id: int,
    source_no: str,
    description: str,
    created_by: int,
) -> ProjectCost:
    cost = ProjectCost(
        tenant_id=tenant_id,
        project_id=project_id,
        cost_type="MATERIAL",
        cost_category="TRANSFER",
        cost_basis=COST_BASIS_ACTUAL,
        source_module=SOURCE_MODULE,
        source_type=source_type,
        source_id=source_id,
        source_no=source_no,
        amount=as_money(amount),
        tax_amount=Decimal("0.00"),
        cost_date=date.today(),
        description=description,
        created_by=created_by,
    )
    db.add(cost)
    db.flush()
    sync_project_actual_cost(db, project_id)
    return cost


def reverse_source_cost(
    db: Session,
    tenant_id: int,
    project_id: int,
    amount: Decimal,
    transfer_id: int,
    transfer_no: str,
    actor_id: int,
) -> ProjectCost:
    return post_material_cost(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        amount=-abs(as_money(amount)),
        source_type=SOURCE_TYPE_TRANSFER,
        source_id=transfer_id,
        source_no=f"{transfer_no}-REV",
        description=f"跨项目调拨红字冲回 {transfer_no}",
        created_by=actor_id,
    )


def supplement_target_cost(
    db: Session,
    tenant_id: int,
    project_id: int,
    amount: Decimal,
    transfer_id: int,
    transfer_no: str,
    actor_id: int,
) -> ProjectCost:
    return post_material_cost(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        amount=abs(as_money(amount)),
        source_type=SOURCE_TYPE_TRANSFER,
        source_id=transfer_id,
        source_no=f"{transfer_no}-ADD",
        description=f"跨项目调拨成本补计 {transfer_no}",
        created_by=actor_id,
    )


def reverse_return_cost(
    db: Session,
    tenant_id: int,
    project_id: int,
    amount: Decimal,
    return_id: int,
    return_no: str,
    actor_id: int,
) -> ProjectCost:
    return post_material_cost(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        amount=-abs(as_money(amount)),
        source_type=SOURCE_TYPE_RETURN,
        source_id=return_id,
        source_no=return_no,
        description=f"余料退库成本冲回 {return_no}",
        created_by=actor_id,
    )
