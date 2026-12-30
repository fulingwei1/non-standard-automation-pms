# -*- coding: utf-8 -*-
"""AI 文档识别及证据关联 API。"""

from pathlib import Path
from typing import Any, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.ai_evidence import (
    AuditLogResponse,
    ConflictItem,
    DashboardSummary,
    DocumentResponse,
    ExtractedFieldsUpdate,
    LinkConfirmRequest,
    LinkResponse,
    ManualLinkRequest,
    MatchCandidate,
    UploadTextExtractRequest,
)
from app.schemas.common import PaginatedResponse, ResponseModel
from app.services.ai_evidence.service import AiEvidenceService
from app.services.ai_evidence.storage import loads_json

router = APIRouter(
    prefix="/finance/ai-evidence",
    tags=["AI证据识别"],
)

Database = Depends(deps.get_db)


def _svc(db: Session) -> AiEvidenceService:
    return AiEvidenceService(db)


def _to_document_response(
    doc,
    *,
    conflicts=None,
    links=None,
    candidates=None,
) -> DocumentResponse:
    data = DocumentResponse.model_validate(doc)
    if conflicts is not None:
        data.conflicts = [
            c if isinstance(c, ConflictItem) else ConflictItem(**c)
            for c in conflicts
        ]
    elif doc.conflict_codes_json:
        codes = loads_json(doc.conflict_codes_json, []) or []
        data.conflicts = [
            ConflictItem(code=c, severity="WARNING", message=c) for c in codes
        ]
    if links is not None:
        data.links = [LinkResponse.model_validate(x) for x in links]
    if candidates is not None:
        data.candidates = [MatchCandidate(**c) for c in candidates]
    return data


@router.get("/dashboard", response_model=ResponseModel[DashboardSummary])
def dashboard(
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> Any:
    """合规汇总看板。"""
    data = _svc(db).dashboard_summary(user)
    return ResponseModel(data=DashboardSummary(**data))


@router.get(
    "/documents",
    response_model=ResponseModel[PaginatedResponse[DocumentResponse]],
)
def list_documents(
    pagination: PaginationParams = Depends(get_pagination_query),
    keyword: Optional[str] = Query(None),
    doc_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None, alias="status"),
    conflict_code: Optional[str] = Query(None),
    project_id: Optional[int] = Query(None),
    has_conflict: Optional[bool] = Query(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> Any:
    result = _svc(db).list_documents(
        user,
        pagination,
        keyword=keyword,
        doc_type=doc_type,
        status_filter=status,
        conflict_code=conflict_code,
        project_id=project_id,
        has_conflict=has_conflict,
    )
    items = [_to_document_response(i) for i in result["items"]]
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
    "/documents/{document_id}",
    response_model=ResponseModel[DocumentResponse],
)
def get_document(
    document_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> Any:
    detail = _svc(db).get_document(user, document_id)
    return ResponseModel(
        data=_to_document_response(
            detail["document"],
            conflicts=detail["conflicts"],
            links=detail["links"],
            candidates=detail["candidates"],
        )
    )


@router.post(
    "/documents/upload",
    response_model=ResponseModel[DocumentResponse],
)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: Optional[str] = Form(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:write")),
) -> Any:
    """上传并识别单份原件。"""
    content = await file.read()
    doc = _svc(db).upload_and_extract(
        user,
        file_bytes=content,
        filename=file.filename or "upload.bin",
        mime_type=file.content_type,
        hinted_doc_type=doc_type,
    )
    return ResponseModel(data=_to_document_response(doc))


@router.post(
    "/documents/upload-batch",
    response_model=ResponseModel[List[DocumentResponse]],
)
async def upload_batch(
    files: List[UploadFile] = File(...),
    doc_type: Optional[str] = Form(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:write")),
) -> Any:
    """批量上传并识别。"""
    payload = []
    for f in files:
        payload.append(
            {
                "content": await f.read(),
                "filename": f.filename or "upload.bin",
                "mime_type": f.content_type,
            }
        )
    docs = _svc(db).upload_batch(user, payload, hinted_doc_type=doc_type)
    return ResponseModel(data=[_to_document_response(d) for d in docs])


@router.post(
    "/documents/extract-text",
    response_model=ResponseModel[DocumentResponse],
)
def extract_from_text(
    body: UploadTextExtractRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:write")),
) -> Any:
    """传入 OCR/文本结果做端到端抽取（离线/测试）。"""
    doc = _svc(db).extract_from_text(
        user,
        text=body.text,
        filename=body.original_filename,
        mime_type=body.mime_type,
        hinted_doc_type=body.doc_type,
    )
    return ResponseModel(data=_to_document_response(doc))


@router.post(
    "/documents/{document_id}/re-extract",
    response_model=ResponseModel[DocumentResponse],
)
def re_extract(
    document_id: int,
    doc_type: Optional[str] = Query(None),
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:write")),
) -> Any:
    doc = _svc(db).re_extract(user, document_id, hinted_doc_type=doc_type)
    return ResponseModel(data=_to_document_response(doc))


@router.patch(
    "/documents/{document_id}/fields",
    response_model=ResponseModel[DocumentResponse],
)
def review_fields(
    document_id: int,
    body: ExtractedFieldsUpdate,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:review")),
) -> Any:
    """人工修正抽取字段并留痕。"""
    updates = body.model_dump(exclude_unset=True)
    doc = _svc(db).review_fields(user, document_id, updates)
    return ResponseModel(data=_to_document_response(doc))


@router.get(
    "/documents/{document_id}/candidates",
    response_model=ResponseModel[List[MatchCandidate]],
)
def list_candidates(
    document_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> Any:
    items = _svc(db).list_candidates(user, document_id)
    return ResponseModel(data=[MatchCandidate(**c) for c in items])


@router.post(
    "/documents/{document_id}/links/confirm",
    response_model=ResponseModel[LinkResponse],
)
def confirm_link(
    document_id: int,
    body: LinkConfirmRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:review")),
) -> Any:
    link = _svc(db).confirm_link(
        user,
        document_id,
        target_type=body.target_type,
        target_id=body.target_id,
        target_ref=body.target_ref,
        project_id=body.project_id,
        match_score=body.match_score,
        match_reasons=body.match_reasons,
    )
    return ResponseModel(data=LinkResponse.model_validate(link))


@router.post(
    "/documents/{document_id}/links/manual",
    response_model=ResponseModel[LinkResponse],
)
def manual_link(
    document_id: int,
    body: ManualLinkRequest,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:review")),
) -> Any:
    link = _svc(db).confirm_link(
        user,
        document_id,
        target_type=body.target_type,
        target_id=body.target_id,
        target_ref=body.target_ref,
        project_id=body.project_id,
        match_score=None,
        match_reasons=["manual"],
    )
    return ResponseModel(data=LinkResponse.model_validate(link))


@router.delete(
    "/documents/{document_id}/links/{link_id}",
    response_model=ResponseModel[DocumentResponse],
)
def unlink(
    document_id: int,
    link_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:review")),
) -> Any:
    doc = _svc(db).unlink(user, document_id, link_id)
    return ResponseModel(data=_to_document_response(doc))


@router.get(
    "/documents/{document_id}/audit-logs",
    response_model=ResponseModel[List[AuditLogResponse]],
)
def list_audit_logs(
    document_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> Any:
    rows = _svc(db).list_audit_logs(user, document_id)
    return ResponseModel(
        data=[AuditLogResponse.model_validate(r) for r in rows]
    )


@router.get("/documents/{document_id}/file")
def download_file(
    document_id: int,
    db: Session = Database,
    user: User = Depends(security.require_permission("finance:ai_evidence:read")),
) -> FileResponse:
    """原件预览/下载。"""
    path: Path = _svc(db).get_file_path(user, document_id)
    doc = _svc(db).get_document(user, document_id)["document"]
    return FileResponse(
        path,
        filename=doc.original_filename,
        media_type=doc.mime_type or "application/octet-stream",
    )
