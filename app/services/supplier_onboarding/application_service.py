# -*- coding: utf-8 -*-
"""供应商准入申请与资质核验服务。"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.models.supplier_onboarding import (
    SupplierOnboardingApplication,
    SupplierQualificationDoc,
)
from app.services.supplier_onboarding.audit import write_audit_log
from app.services.supplier_onboarding.constants import (
    REQUIRED_DOC_LABELS,
    REQUIRED_DOC_TYPES,
    SupplierOnboardingError,
)


def _tenant_filter(query, model, tenant_id: int):
    return query.filter(model.tenant_id == tenant_id)


def generate_application_no(db: Session, tenant_id: int) -> str:
    """生成申请单号：SOA + yymmdd + 序号。"""
    today = date.today().strftime("%y%m%d")
    prefix = f"SOA{today}"
    count = (
        db.query(SupplierOnboardingApplication)
        .filter(
            SupplierOnboardingApplication.tenant_id == tenant_id,
            SupplierOnboardingApplication.application_no.like(f"{prefix}%"),
        )
        .count()
    )
    return f"{prefix}{count + 1:03d}"


def _build_qual_docs(
    tenant_id: int,
    application_id: int,
    docs: Sequence[Dict[str, Any]],
) -> List[SupplierQualificationDoc]:
    rows: List[SupplierQualificationDoc] = []
    for item in docs:
        rows.append(
            SupplierQualificationDoc(
                tenant_id=tenant_id,
                application_id=application_id,
                doc_type=item["doc_type"],
                doc_name=item.get("doc_name") or REQUIRED_DOC_LABELS.get(item["doc_type"], item["doc_type"]),
                file_url=item.get("file_url"),
                issue_date=item.get("issue_date"),
                expiry_date=item.get("expiry_date"),
                is_required=bool(item.get("is_required", True)),
                remark=item.get("remark"),
            )
        )
    return rows


def create_application(
    db: Session,
    *,
    tenant_id: int,
    actor_id: Optional[int],
    payload: Dict[str, Any],
) -> SupplierOnboardingApplication:
    """创建准入申请草稿（含资质文件）。"""
    app = SupplierOnboardingApplication(
        tenant_id=tenant_id,
        application_no=generate_application_no(db, tenant_id),
        vendor_id=payload.get("vendor_id"),
        company_name=payload["company_name"],
        uscc=payload["uscc"],
        bank_name=payload.get("bank_name"),
        bank_account=payload.get("bank_account"),
        main_category=payload["main_category"],
        related_party_declared=bool(payload.get("related_party_declared", False)),
        related_party_note=payload.get("related_party_note"),
        status="DRAFT",
        created_by=actor_id,
    )
    db.add(app)
    db.flush()
    docs = _build_qual_docs(tenant_id, app.id, payload.get("qualifications") or [])
    for doc in docs:
        db.add(doc)
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="application",
        entity_id=app.id,
        action="CREATE",
        actor_id=actor_id,
        detail={"application_no": app.application_no},
    )
    db.commit()
    db.refresh(app)
    return app


def get_application(
    db: Session, tenant_id: int, application_id: int
) -> SupplierOnboardingApplication:
    app = (
        _tenant_filter(db.query(SupplierOnboardingApplication), SupplierOnboardingApplication, tenant_id)
        .filter(SupplierOnboardingApplication.id == application_id)
        .first()
    )
    if not app:
        raise SupplierOnboardingError("准入申请不存在", "APPLICATION_NOT_FOUND")
    return app


def list_applications(
    db: Session,
    *,
    tenant_id: int,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    query = _tenant_filter(
        db.query(SupplierOnboardingApplication), SupplierOnboardingApplication, tenant_id
    )
    if status:
        query = query.filter(SupplierOnboardingApplication.status == status)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            (SupplierOnboardingApplication.company_name.ilike(like))
            | (SupplierOnboardingApplication.application_no.ilike(like))
            | (SupplierOnboardingApplication.uscc.ilike(like))
        )
    total = query.count()
    items = (
        query.order_by(SupplierOnboardingApplication.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"items": items, "total": total}


def validate_qualifications_for_submit(
    docs: Sequence[SupplierQualificationDoc],
    today: Optional[date] = None,
) -> List[str]:
    """校验必传资质齐全且未过期，返回问题列表。"""
    today = today or date.today()
    by_type = {d.doc_type: d for d in docs}
    problems: List[str] = []
    for doc_type in REQUIRED_DOC_TYPES:
        label = REQUIRED_DOC_LABELS[doc_type]
        doc = by_type.get(doc_type)
        if not doc or not doc.file_url:
            problems.append(f"缺少必传资质：{label}")
            continue
        if doc.expiry_date and doc.expiry_date < today:
            problems.append(f"资质已过期：{label}（有效期至 {doc.expiry_date.isoformat()}）")
    return problems


def submit_application(
    db: Session,
    *,
    tenant_id: int,
    application_id: int,
    actor_id: Optional[int],
) -> SupplierOnboardingApplication:
    """提交终审：资质缺失或过期时硬拦截。"""
    app = get_application(db, tenant_id, application_id)
    if app.status not in {"DRAFT", "REJECTED"}:
        raise SupplierOnboardingError(
            f"当前状态 {app.status} 不可提交", "INVALID_STATUS"
        )
    problems = validate_qualifications_for_submit(app.qualifications or [])
    if problems:
        raise SupplierOnboardingError(
            "；".join(problems),
            "QUALIFICATION_INCOMPLETE",
        )
    if not app.related_party_declared:
        raise SupplierOnboardingError(
            "请完成关联方声明后再提交",
            "RELATED_PARTY_REQUIRED",
        )
    app.status = "SUBMITTED"
    app.submitted_at = datetime.now()
    app.submitted_by = actor_id
    app.reject_reason = None
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="application",
        entity_id=app.id,
        action="SUBMIT",
        actor_id=actor_id,
        detail={"status": "SUBMITTED"},
    )
    db.commit()
    db.refresh(app)
    return app


def add_qualification(
    db: Session,
    *,
    tenant_id: int,
    application_id: int,
    actor_id: Optional[int],
    payload: Dict[str, Any],
) -> SupplierQualificationDoc:
    """为申请单补充/更新资质文件。"""
    app = get_application(db, tenant_id, application_id)
    if app.status not in {"DRAFT", "REJECTED", "SUBMITTED"}:
        raise SupplierOnboardingError("当前状态不可修改资质", "INVALID_STATUS")
    existing = next(
        (d for d in (app.qualifications or []) if d.doc_type == payload["doc_type"]),
        None,
    )
    if existing:
        for key in ("doc_name", "file_url", "issue_date", "expiry_date", "remark"):
            if key in payload and payload[key] is not None:
                setattr(existing, key, payload[key])
        doc = existing
        action = "UPDATE_QUAL"
    else:
        doc = _build_qual_docs(tenant_id, app.id, [payload])[0]
        db.add(doc)
        action = "ADD_QUAL"
    write_audit_log(
        db,
        tenant_id=tenant_id,
        entity_type="application",
        entity_id=app.id,
        action=action,
        actor_id=actor_id,
        detail={"doc_type": payload["doc_type"]},
    )
    db.commit()
    db.refresh(doc)
    return doc
