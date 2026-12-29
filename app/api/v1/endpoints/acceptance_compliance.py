# -*- coding: utf-8 -*-
"""验收防倒签存证与带条件验收 API。"""

from datetime import date
from typing import Any, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.acceptance_compliance import (
    AuditLogResponse,
    ConditionalItemResponse,
    ConditionalItemUpdate,
    ConditionalReleaseCreate,
    ConditionalReleaseResponse,
    ConditionalReleaseStatusUpdate,
    DashboardSummary,
    EvidenceCreate,
    EvidenceResponse,
    VerifyHashRequest,
    VerifyHashResponse,
)
from app.schemas.common import PaginatedResponse, ResponseModel
from app.services.acceptance_compliance_service import (
    AcceptanceComplianceService,
    release_to_response,
)

router = APIRouter(
    prefix="/acceptance-compliance",
    tags=["验收合规存证"],
)

Database = Depends(deps.get_db)
Actor = Depends(security.get_current_active_user)


def _svc(db: Session) -> AcceptanceComplianceService:
    return AcceptanceComplianceService(db)


@router.get("/dashboard", response_model=ResponseModel[DashboardSummary])
def dashboard(
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    """合规看板汇总。"""
    data = _svc(db).dashboard_summary(user)
    return ResponseModel(data=DashboardSummary(**data))


@router.get(
    "/evidences",
    response_model=ResponseModel[PaginatedResponse[EvidenceResponse]],
)
def list_evidences(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None, description="关键词"),
    risk_flag: Optional[str] = Query(None, description="风险标记过滤"),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    result = _svc(db).list_evidences(
        user, pagination, keyword=keyword, risk_flag=risk_flag
    )
    items = [EvidenceResponse.model_validate(i) for i in result["items"]]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )


@router.get("/evidences/{evidence_id}", response_model=ResponseModel[EvidenceResponse])
def get_evidence(
    evidence_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    row = _svc(db).get_evidence(user, evidence_id)
    return ResponseModel(data=EvidenceResponse.model_validate(row))


@router.post("/evidences", response_model=ResponseModel[EvidenceResponse])
def create_evidence(
    body: EvidenceCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:manage")),
) -> Any:
    """登记时间链存证（无文件）。"""
    row = _svc(db).create_or_update_evidence(
        user,
        acceptance_order_id=body.acceptance_order_id,
        shipped_at=body.shipped_at,
        logistics_signed_at=body.logistics_signed_at,
        sat_completed_at=body.sat_completed_at,
        customer_accepted_at=body.customer_accepted_at,
        finance_review_note=body.finance_review_note,
        project_id=body.project_id,
        order_no=body.order_no,
    )
    return ResponseModel(data=EvidenceResponse.model_validate(row))


@router.post(
    "/evidences/upload",
    response_model=ResponseModel[EvidenceResponse],
)
async def upload_evidence(
    acceptance_order_id: int = Form(...),
    file: UploadFile = File(...),
    shipped_at: Optional[date] = Form(None),
    logistics_signed_at: Optional[date] = Form(None),
    sat_completed_at: Optional[date] = Form(None),
    customer_accepted_at: Optional[date] = Form(None),
    finance_review_note: Optional[str] = Form(None),
    project_id: Optional[int] = Form(None),
    order_no: Optional[str] = Form(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:manage")),
) -> Any:
    """上传盖章验收单并落库 SHA-256。"""
    row = await _svc(db).upload_stamped_document(
        user,
        acceptance_order_id=acceptance_order_id,
        file=file,
        shipped_at=shipped_at,
        logistics_signed_at=logistics_signed_at,
        sat_completed_at=sat_completed_at,
        customer_accepted_at=customer_accepted_at,
        finance_review_note=finance_review_note,
        project_id=project_id,
        order_no=order_no,
    )
    return ResponseModel(data=EvidenceResponse.model_validate(row))


@router.post(
    "/evidences/{evidence_id}/verify",
    response_model=ResponseModel[VerifyHashResponse],
)
async def verify_evidence(
    evidence_id: int,
    body: Optional[VerifyHashRequest] = None,
    file: Optional[UploadFile] = File(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    """一键验真。"""
    file_bytes = await file.read() if file is not None else None
    expected = body.expected_sha256 if body else None
    result = _svc(db).verify_document_hash(
        user,
        evidence_id,
        expected_sha256=expected,
        file_bytes=file_bytes,
    )
    return ResponseModel(data=VerifyHashResponse(**result))


@router.get("/export/cutoff")
def export_cutoff(
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Response:
    """导出收入截止性审计底稿。"""
    media_type, filename, content = _svc(db).export_cutoff_worksheet(
        user, fmt=format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/conditional-releases",
    response_model=ResponseModel[ConditionalReleaseResponse],
)
def create_conditional_release(
    body: ConditionalReleaseCreate,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:manage")),
) -> Any:
    items = [item.model_dump() for item in body.items]
    release = _svc(db).create_conditional_release(
        user,
        acceptance_order_id=body.acceptance_order_id,
        acceptance_mode=body.acceptance_mode,
        withheld_amount=body.withheld_amount,
        withheld_ratio=body.withheld_ratio,
        planned_release_date=body.planned_release_date,
        project_id=body.project_id,
        items=items,
    )
    return ResponseModel(
        data=ConditionalReleaseResponse.model_validate(release_to_response(release))
    )


@router.get(
    "/conditional-releases",
    response_model=ResponseModel[PaginatedResponse[ConditionalReleaseResponse]],
)
def list_conditional_releases(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    release_status: Optional[str] = Query(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    result = _svc(db).list_conditional_releases(
        user, pagination, keyword=keyword, release_status=release_status
    )
    items = [
        ConditionalReleaseResponse.model_validate(release_to_response(i))
        for i in result["items"]
    ]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )


@router.get(
    "/conditional-releases/{release_id}",
    response_model=ResponseModel[ConditionalReleaseResponse],
)
def get_conditional_release(
    release_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    release = _svc(db).get_conditional_release(user, release_id)
    return ResponseModel(
        data=ConditionalReleaseResponse.model_validate(release_to_response(release))
    )


@router.patch(
    "/conditional-releases/{release_id}/status",
    response_model=ResponseModel[ConditionalReleaseResponse],
)
def update_release_status(
    release_id: int,
    body: ConditionalReleaseStatusUpdate,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:manage")),
) -> Any:
    release = _svc(db).update_release_status(
        user,
        release_id,
        release_status=body.release_status,
        unlock_note=body.unlock_note,
    )
    return ResponseModel(
        data=ConditionalReleaseResponse.model_validate(release_to_response(release))
    )


@router.patch(
    "/conditional-items/{item_id}",
    response_model=ResponseModel[ConditionalItemResponse],
)
def update_conditional_item(
    item_id: int,
    body: ConditionalItemUpdate,
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:manage")),
) -> Any:
    data = body.model_dump(exclude_unset=True)
    status_value = data.pop("status", None)
    item = _svc(db).update_item_status(
        user, item_id, status_value=status_value, **data
    )
    return ResponseModel(data=ConditionalItemResponse.model_validate(item))


@router.get(
    "/audit-logs",
    response_model=ResponseModel[PaginatedResponse[AuditLogResponse]],
)
def list_audit_logs(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("acceptance:read")),
) -> Any:
    result = _svc(db).list_audit_logs(user, pagination, keyword=keyword)
    items = [AuditLogResponse.model_validate(i) for i in result["items"]]
    return ResponseModel(
        data=PaginatedResponse(
            items=items,
            total=result["total"],
            page=result["page"],
            page_size=result["page_size"],
            pages=result["pages"],
        )
    )
