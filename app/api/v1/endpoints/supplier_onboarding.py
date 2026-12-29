# -*- coding: utf-8 -*-
"""供应商准入、打样三方会签、AVL 与采购硬拦截 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.core import security
from app.models.supplier_onboarding import SupplierOnboardingApplication
from app.models.user import User
from app.schemas.common import PaginatedResponse, ResponseModel
from app.schemas.supplier_onboarding import (
    ApplicationCreate,
    ApplicationOut,
    AvlApproveIn,
    AvlEntryOut,
    AvlStatusUpdateIn,
    PartyOpinionIn,
    PoGuardCheckIn,
    PoGuardCheckOut,
    QualificationDocIn,
    QualificationDocOut,
    SampleReviewCreate,
    SampleReviewOut,
)
from app.services import supplier_onboarding as svc
from app.services.supplier_onboarding.constants import SupplierOnboardingError

router = APIRouter(prefix="/supplier-onboarding", tags=["supplier-onboarding"])


def _tenant_id(user: User) -> int:
    tid = getattr(user, "tenant_id", None)
    if tid is None:
        raise HTTPException(status_code=400, detail="当前用户缺少租户上下文")
    return int(tid)


def _raise_biz(exc: SupplierOnboardingError) -> None:
    code = 422
    if exc.error_code in {
        "APPLICATION_NOT_FOUND",
        "SAMPLE_REVIEW_NOT_FOUND",
        "AVL_NOT_FOUND",
        "VENDOR_NOT_FOUND",
    }:
        code = 404
    raise HTTPException(
        status_code=code,
        detail={"message": exc.message, "error_code": exc.error_code},
    )


def _ok(data: Any, message: str = "ok") -> ResponseModel:
    return ResponseModel(code=200, message=message, data=data)


@router.get("/applications", response_model=ResponseModel[PaginatedResponse[ApplicationOut]])
def list_applications(
    pagination: PaginationParams = Depends(get_pagination_query),
    status_filter: Optional[str] = Query(None, alias="status"),
    keyword: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
):
    tenant_id = _tenant_id(current_user)
    query = db.query(SupplierOnboardingApplication).filter(
        SupplierOnboardingApplication.tenant_id == tenant_id
    )
    if status_filter:
        query = query.filter(SupplierOnboardingApplication.status == status_filter)
    query = apply_keyword_filter(
        query,
        SupplierOnboardingApplication,
        keyword,
        ["company_name", "application_no", "uscc"],
    )
    total = query.count()
    items = apply_pagination(
        query.order_by(SupplierOnboardingApplication.id.desc()),
        pagination.offset,
        pagination.limit,
    ).all()
    return _ok(
        PaginatedResponse(
            items=[ApplicationOut.model_validate(i) for i in items],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
            pages=pagination.pages_for_total(total),
        ),
        "获取准入申请列表成功",
    )


@router.post("/applications", response_model=ResponseModel[ApplicationOut])
def create_application(
    body: ApplicationCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:create")),
):
    try:
        app = svc.create_application(
            db,
            tenant_id=_tenant_id(current_user),
            actor_id=current_user.id,
            payload=body.model_dump(),
        )
        return _ok(ApplicationOut.model_validate(app), "创建准入申请成功")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.get("/applications/{application_id}", response_model=ResponseModel[ApplicationOut])
def get_application(
    application_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
):
    try:
        app = svc.get_application(db, _tenant_id(current_user), application_id)
        return _ok(ApplicationOut.model_validate(app))
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.post(
    "/applications/{application_id}/submit",
    response_model=ResponseModel[ApplicationOut],
)
def submit_application(
    application_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
):
    try:
        app = svc.submit_application(
            db,
            tenant_id=_tenant_id(current_user),
            application_id=application_id,
            actor_id=current_user.id,
        )
        return _ok(ApplicationOut.model_validate(app), "提交准入申请成功")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.post(
    "/applications/{application_id}/qualifications",
    response_model=ResponseModel[QualificationDocOut],
)
def upsert_qualification(
    application_id: int,
    body: QualificationDocIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
):
    try:
        doc = svc.add_qualification(
            db,
            tenant_id=_tenant_id(current_user),
            application_id=application_id,
            actor_id=current_user.id,
            payload=body.model_dump(),
        )
        return _ok(QualificationDocOut.model_validate(doc), "资质文件已保存")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.post("/sample-reviews", response_model=ResponseModel[SampleReviewOut])
def create_sample_review(
    body: SampleReviewCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:create")),
):
    try:
        review = svc.create_sample_review(
            db,
            tenant_id=_tenant_id(current_user),
            application_id=body.application_id,
            actor_id=current_user.id,
            sample_batch_no=body.sample_batch_no,
            rectification_items=body.rectification_items,
        )
        return _ok(SampleReviewOut.model_validate(review), "创建打样评审成功")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.post(
    "/sample-reviews/{review_id}/opinions",
    response_model=ResponseModel[SampleReviewOut],
)
def record_party_opinion(
    review_id: int,
    body: PartyOpinionIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
):
    try:
        review = svc.record_party_opinion(
            db,
            tenant_id=_tenant_id(current_user),
            review_id=review_id,
            party=body.party,
            result=body.result,
            comment=body.comment,
            actor_id=current_user.id,
            rectification_items=body.rectification_items,
        )
        return _ok(SampleReviewOut.model_validate(review), "会签意见已记录")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.get(
    "/sample-reviews",
    response_model=ResponseModel[PaginatedResponse[SampleReviewOut]],
)
def list_sample_reviews(
    pagination: PaginationParams = Depends(get_pagination_query),
    application_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
):
    result = svc.list_sample_reviews(
        db,
        tenant_id=_tenant_id(current_user),
        application_id=application_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return _ok(
        PaginatedResponse(
            items=[SampleReviewOut.model_validate(i) for i in result["items"]],
            total=result["total"],
            page=pagination.page,
            page_size=pagination.page_size,
            pages=pagination.pages_for_total(result["total"]),
        )
    )


@router.post("/avl/approve", response_model=ResponseModel[AvlEntryOut])
def approve_to_avl(
    body: AvlApproveIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
):
    try:
        entry = svc.approve_to_avl(
            db,
            tenant_id=_tenant_id(current_user),
            application_id=body.application_id,
            sample_review_id=body.sample_review_id,
            actor_id=current_user.id,
            vendor_id=body.vendor_id,
            status=body.status,
            effective_days=body.effective_days,
        )
        return _ok(AvlEntryOut.model_validate(entry), "已核准进入 AVL")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.get("/avl", response_model=ResponseModel[PaginatedResponse[AvlEntryOut]])
def list_avl(
    pagination: PaginationParams = Depends(get_pagination_query),
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
):
    result = svc.list_avl_entries(
        db,
        tenant_id=_tenant_id(current_user),
        status=status_filter,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return _ok(
        PaginatedResponse(
            items=[AvlEntryOut.model_validate(i) for i in result["items"]],
            total=result["total"],
            page=pagination.page,
            page_size=pagination.page_size,
            pages=pagination.pages_for_total(result["total"]),
        ),
        "获取 AVL 名录成功",
    )


@router.put("/avl/{avl_id}/status", response_model=ResponseModel[AvlEntryOut])
def update_avl_status(
    avl_id: int,
    body: AvlStatusUpdateIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:update")),
):
    try:
        entry = svc.update_avl_status(
            db,
            tenant_id=_tenant_id(current_user),
            avl_id=avl_id,
            new_status=body.status,
            actor_id=current_user.id,
            reason=body.reason,
        )
        return _ok(AvlEntryOut.model_validate(entry), "AVL 状态已更新")
    except SupplierOnboardingError as exc:
        _raise_biz(exc)


@router.post("/po-guard/check", response_model=ResponseModel[PoGuardCheckOut])
def check_po_guard(
    body: PoGuardCheckIn,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("supplier:read")),
):
    """采购下单前置硬拦截校验接口。"""
    result = svc.check_supplier_po_allowed(
        db,
        tenant_id=_tenant_id(current_user),
        vendor_id=body.vendor_id,
        enforce_if_inactive=True,
    )
    return _ok(PoGuardCheckOut(**result), "校验完成")
