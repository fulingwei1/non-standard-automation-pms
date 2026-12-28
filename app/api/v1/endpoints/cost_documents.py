"""财务成本登记、分配与复核台账。"""

from typing import Literal
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import Field, PositiveInt
from app.api import deps
from app.common.pagination import get_pagination_query, PaginationParams
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.payroll_cost import CostDocument
from app.models.user import User
from app.services.payroll_cost.rules import Input
from app.services.payroll_cost.locking import has_table
from app.services.cost import documents as svc
from app.services.cost.controls import require_project

router = APIRouter(
    prefix="/finance",
    tags=["成本管理"],
    dependencies=[
        Depends(security.require_permission("cost:manage")),
        Depends(deps.require_module("cost-finance")),
    ],
)
D = Depends(deps.get_db)
U = Depends(security.require_permission("cost:manage"))


class Pool(Input):
    source_no: str | None = Field(None, min_length=2, max_length=90)
    cost_date: date
    cost_category: str = Field(min_length=1, max_length=50)
    cost_type: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    description: str = Field(min_length=2, max_length=400)
    allocation_method: str = Field(min_length=2, max_length=80)


class Recipient(Input):
    project_id: PositiveInt
    machine_id: PositiveInt | None = None
    weight: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class PoolShare(Input):
    targets: list[Recipient] = Field(min_length=1, max_length=500)
    evidence: str = Field(min_length=2, max_length=200)


class Interval(Input):
    start_date: date
    end_date: date


class Variance(Input):
    project_id: PositiveInt
    report_period: Interval
    include_details: bool = False
    variance_threshold: Decimal = Field(Decimal(".10"), ge=0, le=10, decimal_places=4)


class Alert(Input):
    cost_category: str = Field(min_length=1, max_length=50)
    threshold_percentage: Decimal = Field(gt=0, le=1000, decimal_places=2)
    alert_level: Literal["warning", "critical", "info"]


class Rule(Input):
    project_id: PositiveInt
    rule_name: str = Field(min_length=1, max_length=90)
    alert_conditions: list[Alert] = Field(min_length=1, max_length=50)
    notification_recipients: list[PositiveInt] = Field(
        default_factory=list, max_length=50
    )
    enabled: bool = True


class Measure(Input):
    project_id: PositiveInt
    measure_type: str = Field(min_length=1, max_length=50)
    measure_name: str = Field(min_length=2, max_length=90)
    measure_description: str = Field(min_length=2, max_length=500)
    responsible_person: PositiveInt
    implement_date: date
    expected_savings: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class Effect(Input):
    project_id: PositiveInt
    measure_id: PositiveInt | None = None
    evaluation_date: date
    actual_savings: Decimal = Field(max_digits=14, decimal_places=2)
    effectiveness_rate: Decimal | None = Field(None, decimal_places=4)
    evaluation_comments: str = Field(min_length=2, max_length=500)
    evaluated_by: PositiveInt


class Batch(Input):
    project_id: PositiveInt
    work_order_id: PositiveInt
    started_qty: PositiveInt
    material_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    completion_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    conversion_ids: list[PositiveInt] = Field(default_factory=list, max_length=500)
    evidence: str = Field(min_length=2, max_length=200)


@router.post("/shared-costs")
def register(form: Pool, db: Session = D, user: User = U):
    return svc.save(db, user, svc.pool, form)


@router.post("/shared-costs/{pool_id}/allocate")
def allocate(pool_id: int, form: PoolShare, db: Session = D, user: User = U):
    return svc.save(db, user, svc.post_pool, pool_id, form)


@router.post("/variance-reports")
def compare(form: Variance, db: Session = D, user: User = U):
    return svc.save(db, user, svc.variance, form)


@router.post("/cost-alert-rules")
def rule(form: Rule, db: Session = D, user: User = U):
    return svc.save(db, user, svc.alert_rule, form)


@router.get("/cost-alert-rules/{project_id}/check")
def check(project_id: int, db: Session = D, user: User = U):
    return svc.evaluate(db, user, project_id)


@router.post("/cost-control-measures")
def measure(form: Measure, db: Session = D, user: User = U):
    return svc.save(db, user, svc.measure, form)


@router.post("/measure-effectiveness")
def effect(form: Effect, db: Session = D, user: User = U):
    return svc.save(db, user, svc.effect, form)


@router.post("/batch-costs")
def batch(form: Batch, db: Session = D, user: User = U):
    return svc.save(db, user, svc.batch, form)


@router.get("/cost-documents")
def documents(
    kind: Literal[
        "SHARED", "POOL_POST", "VARIANCE", "BATCH", "RULE", "MEASURE", "EFFECT"
    ],
    project_id: int | None = Query(None, gt=0),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = D,
    user: User = U,
):
    if not user.tenant_id or not has_table(db, CostDocument):
        raise HTTPException(503, "请核对公司及成本单据表")
    q = db.query(CostDocument).filter_by(tenant_id=user.tenant_id, kind=kind)
    if kind not in ("SHARED", "POOL_POST"):
        if not project_id:
            raise HTTPException(422, "请指定项目")
        require_project(db, user, project_id)
        q = q.filter_by(project_id=project_id)
    rows = apply_pagination(
        q.order_by(CostDocument.id.desc()), pagination.offset, pagination.limit
    )
    return pagination.to_response([svc.item(r) for r in rows], q.count())
