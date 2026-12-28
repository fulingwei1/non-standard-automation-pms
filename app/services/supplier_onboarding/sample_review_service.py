# -*- coding: utf-8 -*-
"""打样/试产三方会签服务。"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.supplier_onboarding import SupplierSampleReview
from app.services.supplier_onboarding.application_service import get_application
from app.services.supplier_onboarding.audit import write_audit_log
from app.services.supplier_onboarding.constants import (
    PASSING_SAMPLE_RESULTS,
    SAMPLE_RESULTS,
    SupplierOnboardingError,
)

PARTY_FIELDS = {
    "quality": ("quality_result", "quality_comment", "quality_by", "quality_at"),
    "engineering": (
        "engineering_result",
        "engineering_comment",
        "engineering_by",
        "engineering_at",
    ),
    "procurement": (
        "procurement_result",
        "procurement_comment",
        "procurement_by",
        "procurement_at",
    ),
}


def create_sample_review(
    db: Session,
    *,
    tenant_id: int,
    application_id: int,
    actor_id: Optional[int],
    sample_batch_no: str,
    rectification_items: Optional[str] = None,
) -> SupplierSampleReview:
    """创建打样评审单。"""
    app = get_application(db, tenant_id, application_id)
    if app.status not in {"SUBMITTED", "IN_SAMPLE", "PENDING_AVL"}:
        raise SupplierOnboardingError(
            "仅已提交申请可发起打样评审", "INVALID_STATUS"
        )
    review = SupplierSampleReview(
        tenant_id=tenant_id,
        application_id=app.id,
        sample_batch_no=sample_batch_no,
        rectification_items=rectification_items,
        status="IN_PROGRESS",
    )
    db.add(review)
    app.status = "IN_SAMPLE"
    db.flush()
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="sample_review",
        entity_id=review.id,
        action="CREATE",
        actor_id=actor_id,
        detail={"application_id": app.id, "sample_batch_no": sample_batch_no},
    )
    db.commit()
    db.refresh(review)
    return review


def get_sample_review(
    db: Session, tenant_id: int, review_id: int
) -> SupplierSampleReview:
    review = (
        db.query(SupplierSampleReview)
        .filter(
            SupplierSampleReview.tenant_id == tenant_id,
            SupplierSampleReview.id == review_id,
        )
        .first()
    )
    if not review:
        raise SupplierOnboardingError("打样评审不存在", "SAMPLE_REVIEW_NOT_FOUND")
    return review


def record_party_opinion(
    db: Session,
    *,
    tenant_id: int,
    review_id: int,
    party: str,
    result: str,
    comment: Optional[str],
    actor_id: Optional[int],
    rectification_items: Optional[str] = None,
) -> SupplierSampleReview:
    """记录一方会签意见，并刷新三方门禁状态。"""
    if party not in PARTY_FIELDS:
        raise SupplierOnboardingError("无效会签方", "INVALID_PARTY")
    if result not in SAMPLE_RESULTS:
        raise SupplierOnboardingError("无效会签结论", "INVALID_RESULT")

    review = get_sample_review(db, tenant_id, review_id)
    if review.status not in {"IN_PROGRESS", "PASSED", "REJECTED"}:
        raise SupplierOnboardingError("评审已关闭", "INVALID_STATUS")

    result_f, comment_f, by_f, at_f = PARTY_FIELDS[party]
    setattr(review, result_f, result)
    setattr(review, comment_f, comment)
    setattr(review, by_f, actor_id)
    setattr(review, at_f, datetime.now())
    if rectification_items is not None:
        review.rectification_items = rectification_items

    _refresh_review_gate(db, review, actor_id)
    db.commit()
    db.refresh(review)
    return review


def _refresh_review_gate(
    db: Session, review: SupplierSampleReview, actor_id: Optional[int]
) -> None:
    """三方齐全后判定通过/驳回，并推进申请状态。"""
    results = [
        review.quality_result,
        review.engineering_result,
        review.procurement_result,
    ]
    if any(r is None for r in results):
        review.status = "IN_PROGRESS"
        return

    app = get_application(db, review.tenant_id, review.application_id)
    if any(r == "REJECT" for r in results):
        review.status = "REJECTED"
        app.status = "REJECTED"
        app.reject_reason = "打样三方会签存在驳回"
        action = "SAMPLE_REJECTED"
    elif all(r in PASSING_SAMPLE_RESULTS for r in results):
        review.status = "PASSED"
        app.status = "PENDING_AVL"
        action = "SAMPLE_PASSED"
    else:
        review.status = "IN_PROGRESS"
        return

    write_audit_log(
        db,
        tenant_id=review.tenant_id,
        entity_type="sample_review",
        entity_id=review.id,
        action=action,
        actor_id=actor_id,
        detail={
            "quality": review.quality_result,
            "engineering": review.engineering_result,
            "procurement": review.procurement_result,
        },
    )


def list_sample_reviews(
    db: Session,
    *,
    tenant_id: int,
    application_id: Optional[int] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    query = db.query(SupplierSampleReview).filter(
        SupplierSampleReview.tenant_id == tenant_id
    )
    if application_id:
        query = query.filter(SupplierSampleReview.application_id == application_id)
    total = query.count()
    items = (
        query.order_by(SupplierSampleReview.id.desc()).offset(offset).limit(limit).all()
    )
    return {"items": items, "total": total}
