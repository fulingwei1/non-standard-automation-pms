# -*- coding: utf-8 -*-
"""客户信用额度与应收账龄/坏账准备 API。"""

from datetime import date
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.credit_aging_provision import (
    CapAuditLog,
    CapCollectionRecord,
    CapCreditProfile,
    CapIndividualProvision,
    CapOverrideRequest,
    CapProvisionRate,
    CapProvisionWorksheet,
    CapProvisionWorksheetLine,
)
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.credit_aging_provision import (
    CollectionCreateRequest,
    CreditCheckRequest,
    CreditProfileUpsert,
    IndividualProvisionCreate,
    OverrideReviewRequest,
    OverrideSubmitRequest,
    ProvisionRateUpdate,
    WorksheetCreateRequest,
)
from app.services.credit_aging_provision import (
    collection_service,
    credit_service,
    export_service,
    override_service,
    provision_service,
)
from app.services.credit_aging_provision.amounts import money

MODULE_MODELS = (
    CapCreditProfile,
    CapOverrideRequest,
    CapAuditLog,
    CapProvisionRate,
    CapIndividualProvision,
    CapProvisionWorksheet,
    CapProvisionWorksheetLine,
    CapCollectionRecord,
)


def _tables_ready(db: Session) -> bool:
    try:
        insp = sa_inspect(db.bind)
        return all(insp.has_table(m.__tablename__) for m in MODULE_MODELS)
    except Exception:
        return False


def ready(
    response: Response,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.get_current_active_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    if user.tenant_id is None and not user.is_superuser:
        raise HTTPException(403, "缺少租户上下文")
    if not _tables_ready(db):
        raise HTTPException(
            503,
            "信用账龄坏账表未安装，请执行 20261228_credit_aging_provision 增量迁移",
        )


router = APIRouter(
    prefix="/credit-aging-provision",
    tags=["客户信用与应收账龄"],
    dependencies=[
        Depends(security.require_permission("finance:read")),
        Depends(ready),
    ],
)

Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _tid(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "缺少租户上下文")
    return int(user.tenant_id)


def _call(db: Session, fn, *args, **kwargs):
    try:
        return fn(db, *args, **kwargs)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


def _json_money(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return float(money(obj))
    if isinstance(obj, dict):
        return {k: _json_money(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_money(v) for v in obj]
    return obj


def _csv(name: str, matrix):
    header, *rows = matrix
    content = export_service.rows_to_csv(header, rows)
    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{name}.csv"',
            "Cache-Control": "no-store",
        },
    )


# ---------- 授信档案 ----------


@router.get("/profiles", response_model=ResponseModel)
def list_profiles(db: Session = Database, user: User = Actor):
    data = credit_service.list_profiles(db, _tid(user))
    return ResponseModel(code=200, message="success", data=_json_money(data))


@router.put("/profiles", response_model=ResponseModel)
def upsert_profile(
    body: CreditProfileUpsert,
    db: Session = Database,
    user: User = Actor,
):
    profile = _call(
        db,
        credit_service.upsert_profile,
        _tid(user),
        body.customer_id,
        user.id,
        credit_grade=body.credit_grade,
        credit_limit=body.credit_limit,
        account_period_days=body.account_period_days,
        remark=body.remark,
    )
    db.commit()
    view = credit_service.enrich_profile(db, profile)
    return ResponseModel(code=200, message="success", data=_json_money(view))


@router.post("/credit-check", response_model=ResponseModel)
def credit_check(
    body: CreditCheckRequest,
    db: Session = Database,
    user: User = Actor,
):
    token = str(body.override_request_id) if body.override_request_id else None
    result = _call(
        db,
        credit_service.check_credit,
        _tid(user),
        body.customer_id,
        body.proposed_amount,
        allow_override_token=token,
    )
    return ResponseModel(code=200, message="success", data=_json_money(result))


# ---------- 特批 ----------


@router.get("/overrides", response_model=ResponseModel)
def list_overrides(
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    rows = override_service.list_overrides(db, _tid(user), status=status)
    total = len(rows)
    page = rows[pagination.offset : pagination.offset + pagination.limit]
    items = [override_service.serialize_override(r) for r in page]
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money(pagination.to_response(items, total)),
    )


@router.post("/overrides", response_model=ResponseModel)
def submit_override(
    body: OverrideSubmitRequest,
    db: Session = Database,
    user: User = Actor,
):
    row = _call(
        db,
        override_service.submit_override,
        _tid(user),
        user.id,
        customer_id=body.customer_id,
        proposed_amount=body.proposed_amount,
        justification=body.justification,
        business_type=body.business_type,
        business_ref=body.business_ref,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money(override_service.serialize_override(row)),
    )


@router.post("/overrides/{override_id}/review", response_model=ResponseModel)
def review_override(
    override_id: int,
    body: OverrideReviewRequest,
    db: Session = Database,
    user: User = Actor,
):
    row = _call(
        db,
        override_service.review_override,
        _tid(user),
        user.id,
        override_id,
        approve=body.approve,
        review_note=body.review_note,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money(override_service.serialize_override(row)),
    )


# ---------- 账龄与坏账 ----------


@router.get("/aging-provision", response_model=ResponseModel)
def aging_provision(
    as_of_date: Optional[date] = Query(None),
    aging_basis: str = Query("ISSUE_DATE"),
    customer_id: Optional[int] = Query(None),
    db: Session = Database,
    user: User = Actor,
):
    data = _call(
        db,
        provision_service.calculate_aging_provision,
        _tid(user),
        as_of=as_of_date,
        aging_basis=aging_basis,
        customer_id=customer_id,
    )
    return ResponseModel(code=200, message="success", data=_json_money(data))


@router.get("/provision-rates", response_model=ResponseModel)
def get_rates(db: Session = Database, user: User = Actor):
    rates = provision_service.get_rate_map(db, _tid(user))
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money({k: float(v) for k, v in rates.items()}),
    )


@router.put("/provision-rates", response_model=ResponseModel)
def put_rates(
    body: ProvisionRateUpdate,
    db: Session = Database,
    user: User = Actor,
):
    _call(
        db,
        provision_service.update_rates,
        _tid(user),
        user.id,
        body.rates,
    )
    db.commit()
    rates = provision_service.get_rate_map(db, _tid(user))
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money({k: float(v) for k, v in rates.items()}),
    )


@router.post("/individual-provisions", response_model=ResponseModel)
def create_individual(
    body: IndividualProvisionCreate,
    db: Session = Database,
    user: User = Actor,
):
    row = _call(
        db,
        provision_service.add_individual_provision,
        _tid(user),
        user.id,
        customer_id=body.customer_id,
        reason=body.reason,
        provision_pct=body.provision_pct,
        provision_amount=body.provision_amount,
        invoice_id=body.invoice_id,
        note=body.note,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data={
            "id": row.id,
            "customer_id": row.customer_id,
            "reason": row.reason,
            "provision_pct": float(money(row.provision_pct)),
            "provision_amount": (
                float(money(row.provision_amount))
                if row.provision_amount is not None
                else None
            ),
            "is_active": row.is_active,
        },
    )


@router.post("/worksheets", response_model=ResponseModel)
def create_worksheet(
    body: WorksheetCreateRequest,
    db: Session = Database,
    user: User = Actor,
):
    ws = _call(
        db,
        provision_service.create_worksheet,
        _tid(user),
        user.id,
        period=body.period,
        as_of=body.as_of_date,
        aging_basis=body.aging_basis,
        note=body.note,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data={
            "id": ws.id,
            "period": ws.period,
            "version": ws.version,
            "status": ws.status,
            "total_ar": float(money(ws.total_ar)),
            "total_provision": float(money(ws.total_provision)),
            "as_of_date": ws.as_of_date.isoformat(),
        },
    )


@router.post("/worksheets/{worksheet_id}/finalize", response_model=ResponseModel)
def finalize_worksheet(
    worksheet_id: int,
    db: Session = Database,
    user: User = Actor,
):
    ws = _call(
        db,
        provision_service.finalize_worksheet,
        _tid(user),
        user.id,
        worksheet_id,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data={"id": ws.id, "status": ws.status, "period": ws.period},
    )


@router.get("/worksheets/{worksheet_id}/export.csv")
def export_worksheet(
    worksheet_id: int,
    db: Session = Database,
    user: User = Actor,
):
    ws = (
        db.query(CapProvisionWorksheet)
        .filter(
            CapProvisionWorksheet.id == worksheet_id,
            CapProvisionWorksheet.tenant_id == _tid(user),
        )
        .first()
    )
    if not ws:
        raise HTTPException(404, "底稿不存在")
    lines = provision_service.worksheet_lines(db, _tid(user), worksheet_id)
    return _csv(f"provision-worksheet-{ws.period}-v{ws.version}", export_service.worksheet_csv_rows(lines))


# ---------- 催收 ----------


@router.get("/collections", response_model=ResponseModel)
def list_collections(
    customer_id: Optional[int] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Database,
    user: User = Actor,
):
    rows = collection_service.list_collection_records(
        db, _tid(user), customer_id=customer_id
    )
    total = len(rows)
    page = rows[pagination.offset : pagination.offset + pagination.limit]
    items = [collection_service.serialize_collection(r) for r in page]
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money(pagination.to_response(items, total)),
    )


@router.post("/collections", response_model=ResponseModel)
def create_collection(
    body: CollectionCreateRequest,
    db: Session = Database,
    user: User = Actor,
):
    row = _call(
        db,
        collection_service.create_collection_record,
        _tid(user),
        user.id,
        customer_id=body.customer_id,
        action_type=body.action_type,
        action_date=body.action_date,
        content=body.content,
        overdue_amount=body.overdue_amount,
        invoice_id=body.invoice_id,
        channel=body.channel,
        follow_up_date=body.follow_up_date,
        result=body.result,
    )
    db.commit()
    return ResponseModel(
        code=200,
        message="success",
        data=_json_money(collection_service.serialize_collection(row)),
    )


@router.get("/collections/export.csv")
def export_collections(
    customer_id: Optional[int] = Query(None),
    db: Session = Database,
    user: User = Actor,
):
    rows = collection_service.list_collection_records(
        db, _tid(user), customer_id=customer_id
    )
    return _csv("collection-records", export_service.collection_csv_rows(rows))
