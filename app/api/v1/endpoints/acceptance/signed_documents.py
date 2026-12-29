# -*- coding: utf-8 -*-
"""
验收报告 - 客户签署文件管理

包含客户签署文件的上传、下载，以及补传后正式完成终验闭环。
"""

import os
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.core.config import settings
from app.models.acceptance import AcceptanceOrder
from app.models.project import Project
from app.models.user import User
from app.schemas.acceptance import AcceptanceOrderResponse, SignedEvidenceCompleteRequest
from app.services.acceptance_signed_evidence import (
    apply_signed_evidence,
    has_valid_customer_signed_evidence,
    mark_officially_completed,
    record_evidence_audit,
    try_complete_final_with_evidence,
)
from app.utils.db_helpers import get_or_404

from .order_crud import read_acceptance_order

router = APIRouter()


def _ensure_uploadable(order: AcceptanceOrder) -> None:
    """校验验收单是否允许上传/补传签署件。"""
    allowed_statuses = {
        "COMPLETED",
        "PENDING_SIGN",
        "APPROVED",
        "CONDITIONAL_APPROVED",
    }
    if order.status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="只有已完成/待补签署件/已审批的验收单才能上传客户签署文件",
        )
    if order.overall_result not in ("PASSED", "CONDITIONAL"):
        raise HTTPException(
            status_code=400, detail="只有验收通过的验收单才能上传客户签署文件"
        )


@router.post(
    "/acceptance-orders/{order_id}/upload-signed-document",
    response_model=AcceptanceOrderResponse,
    status_code=status.HTTP_200_OK,
)
async def upload_customer_signed_document(
    *,
    db: Session = Depends(deps.get_db),
    order_id: int,
    file: UploadFile = File(..., description="客户签署的验收单文件"),
    evidence_type: str = Form(..., description="证据类型"),
    seal_type: str = Form(..., description="盖章类型"),
    customer_signed_at: date = Form(..., description="客户签署日期 YYYY-MM-DD"),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    上传客户签署的验收单文件

    强制校验证据类型、盖章类型、客户签署日期。
    终验在证据齐备后以客户签署日期作为正式完成/生效日期。
    """
    order = get_or_404(db, AcceptanceOrder, order_id, "验收单不存在")
    _ensure_uploadable(order)

    project = db.query(Project).filter(Project.id == order.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="关联的项目不存在")

    upload_dir = os.path.join(settings.UPLOAD_DIR, "acceptance_signed_documents")
    os.makedirs(upload_dir, exist_ok=True)

    file_ext = os.path.splitext(file.filename)[1] if file.filename else ".pdf"
    unique_filename = f"{order.order_no}_{uuid.uuid4().hex[:8]}{file_ext}"
    file_path = os.path.join(upload_dir, unique_filename)

    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="签署件附件不能为空")
        with open(file_path, "wb") as f:
            f.write(content)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件保存失败: {str(e)}")

    relative_path = os.path.relpath(file_path, settings.UPLOAD_DIR)
    previous_path = order.customer_signed_file_path

    apply_signed_evidence(
        order,
        evidence_type=evidence_type,
        seal_type=seal_type,
        customer_signed_at=customer_signed_at,
        file_path=relative_path,
    )

    completed = try_complete_final_with_evidence(order, require_final=False)
    action = "UPLOAD_AND_COMPLETE" if completed else "UPLOAD_SIGNED_DOCUMENT"
    record_evidence_audit(
        db,
        order,
        operator_id=current_user.id,
        action=action,
        detail=(
            f"上传签署件：{previous_path or '(无)'} -> {relative_path}；"
            f"正式完成={completed}"
        ),
    )

    db.add(order)
    db.commit()
    db.refresh(order)

    return read_acceptance_order(order_id, db, current_user)


@router.post(
    "/acceptance-orders/{order_id}/complete-with-signed-evidence",
    response_model=AcceptanceOrderResponse,
    status_code=status.HTTP_200_OK,
)
def complete_with_signed_evidence(
    *,
    db: Session = Depends(deps.get_db),
    order_id: int,
    body: SignedEvidenceCompleteRequest,
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    补传签署件元数据后显式完成终验正式完成闭环。

    正式完成时间以 customer_signed_at 为准；写入审计日志。
    """
    order = get_or_404(db, AcceptanceOrder, order_id, "验收单不存在")
    _ensure_uploadable(order)

    file_path = body.file_path or order.customer_signed_file_path
    if not file_path:
        raise HTTPException(
            status_code=400,
            detail="缺少客户签署件附件，请先上传签署文件",
        )

    apply_signed_evidence(
        order,
        evidence_type=body.evidence_type,
        seal_type=body.seal_type,
        customer_signed_at=body.customer_signed_at,
        file_path=file_path,
    )

    if not has_valid_customer_signed_evidence(order):
        raise HTTPException(
            status_code=400,
            detail="客户签署件未齐备：需同时具备附件、证据类型、盖章类型与客户签署日期",
        )

    mark_officially_completed(order)
    record_evidence_audit(
        db,
        order,
        operator_id=current_user.id,
        action="COMPLETE_WITH_SIGNED_EVIDENCE",
        detail=(
            f"显式完成终验正式完成；签署日期={order.customer_signed_at}；"
            f"附件={order.customer_signed_file_path}"
        ),
    )

    db.add(order)
    db.commit()
    db.refresh(order)
    return read_acceptance_order(order_id, db, current_user)


@router.get("/acceptance-orders/{order_id}/download-signed-document", response_class=FileResponse)
def download_customer_signed_document(
    order_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
) -> Any:
    """
    下载客户签署的验收单文件
    """
    order = get_or_404(db, AcceptanceOrder, order_id, "验收单不存在")

    if not order.customer_signed_file_path:
        raise HTTPException(status_code=404, detail="客户签署文件不存在")

    # 安全检查：解析为规范路径，防止路径遍历攻击
    upload_dir = os.path.abspath(settings.UPLOAD_DIR)
    file_path = os.path.abspath(os.path.join(settings.UPLOAD_DIR, order.customer_signed_file_path))

    if not file_path.startswith(upload_dir + os.sep):
        raise HTTPException(status_code=403, detail="访问被拒绝：文件路径不合法")

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="文件不存在")

    filename = os.path.basename(file_path)
    media_type = "application/pdf" if filename.endswith(".pdf") else "application/octet-stream"

    return FileResponse(path=file_path, filename=filename, media_type=media_type)
