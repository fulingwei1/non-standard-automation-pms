# -*- coding: utf-8 -*-
"""证据挂接目标校验与确认/解除。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.ai_evidence import AiEvidenceDocument, AiEvidenceLink
from app.models.project.core import Project
from app.models.user import User
from app.services.ai_evidence.constants import LINK_CONFIRMED, LINK_REJECTED, STATUS_LINKED, STATUS_PENDING_REVIEW
from app.services.ai_evidence.storage import dumps_json, require_tenant_id


def resolve_link_target(
    db: Session,
    tenant_id: int,
    *,
    target_type: str,
    target_id: int,
    target_ref: Optional[str] = None,
    project_id: Optional[int] = None,
) -> Dict[str, Any]:
    """校验挂接目标存在且属于当前租户，并推导项目关联。"""
    resolved_ref = target_ref
    resolved_project_id = project_id

    if target_type == "PROJECT":
        proj = (
            db.query(Project)
            .filter(Project.tenant_id == tenant_id, Project.id == target_id)
            .first()
        )
        if not proj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="挂接项目不存在或越权",
            )
        return {
            "target_ref": resolved_ref or proj.project_code,
            "project_id": proj.id,
            "project": proj,
        }

    if target_type == "ACCEPTANCE":
        try:
            from app.models.acceptance import AcceptanceOrder

            q = db.query(AcceptanceOrder).filter(AcceptanceOrder.id == target_id)
            if hasattr(AcceptanceOrder, "tenant_id"):
                q = q.filter(AcceptanceOrder.tenant_id == tenant_id)
            order = q.first()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="验收单据不可用",
            ) from exc
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="挂接验收单不存在或越权",
            )
        resolved_ref = resolved_ref or getattr(order, "order_no", None)
        resolved_project_id = resolved_project_id or getattr(order, "project_id", None)
    elif target_type in {"CONTRACT", "INVOICE", "SHIPMENT", "PAYMENT"}:
        try:
            from app.models.business_support.sales_order import SalesOrder

            q = db.query(SalesOrder).filter(SalesOrder.id == target_id)
            if hasattr(SalesOrder, "tenant_id"):
                q = q.filter(SalesOrder.tenant_id == tenant_id)
            so = q.first()
            if so:
                resolved_ref = (
                    resolved_ref
                    or getattr(so, "contract_no", None)
                    or getattr(so, "order_no", None)
                )
                resolved_project_id = resolved_project_id or getattr(
                    so, "project_id", None
                )
            elif not project_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"挂接目标 {target_type}#{target_id} 不存在或越权",
                )
        except HTTPException:
            raise
        except Exception:
            if not project_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"挂接目标 {target_type}#{target_id} 不可校验",
                )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的挂接类型: {target_type}",
        )

    linked_project = None
    if resolved_project_id:
        linked_project = (
            db.query(Project)
            .filter(
                Project.tenant_id == tenant_id,
                Project.id == resolved_project_id,
            )
            .first()
        )
        if not linked_project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="关联项目不存在或越权",
            )

    return {
        "target_ref": resolved_ref,
        "project_id": resolved_project_id,
        "project": linked_project,
    }


def confirm_evidence_link(
    service: Any,
    user: User,
    document_id: int,
    *,
    target_type: str,
    target_id: int,
    target_ref: Optional[str] = None,
    project_id: Optional[int] = None,
    match_score: Optional[Decimal] = None,
    match_reasons: Optional[List[str]] = None,
) -> AiEvidenceLink:
    """确认挂接：校验目标后写入 CONFIRMED 关联。"""
    tenant_id = require_tenant_id(user)
    doc = service._get_doc(tenant_id, document_id)
    resolved = resolve_link_target(
        service.db,
        tenant_id,
        target_type=target_type,
        target_id=target_id,
        target_ref=target_ref,
        project_id=project_id,
    )
    if resolved.get("project_id"):
        doc.project_id = resolved["project_id"]

    link = (
        service.db.query(AiEvidenceLink)
        .filter(
            AiEvidenceLink.tenant_id == tenant_id,
            AiEvidenceLink.document_id == document_id,
            AiEvidenceLink.target_type == target_type,
            AiEvidenceLink.target_id == target_id,
        )
        .first()
    )
    now = datetime.utcnow()
    if not link:
        link = AiEvidenceLink(
            tenant_id=tenant_id,
            document_id=document_id,
            project_id=resolved.get("project_id") or doc.project_id,
            target_type=target_type,
            target_id=target_id,
            target_ref=resolved.get("target_ref"),
            match_score=match_score or Decimal("1"),
            match_reasons_json=dumps_json(match_reasons or ["manual"]),
        )
        service.db.add(link)
    link.link_status = LINK_CONFIRMED
    link.confirmed_by = getattr(user, "id", None)
    link.confirmed_at = now
    if resolved.get("target_ref"):
        link.target_ref = resolved["target_ref"]
    if resolved.get("project_id"):
        link.project_id = resolved["project_id"]
    doc.status = STATUS_LINKED
    service._write_audit(
        tenant_id=tenant_id,
        document_id=document_id,
        actor_id=getattr(user, "id", None),
        event_type="CONFIRM_LINK",
        message=f"确认挂接 {target_type}#{target_id}",
        detail={
            "target_type": target_type,
            "target_id": target_id,
            "project_id": resolved.get("project_id"),
        },
    )
    service._refresh_conflicts(
        tenant_id, doc, linked_project=resolved.get("project")
    )
    service.db.commit()
    service.db.refresh(link)
    return link


def unlink_evidence(
    service: Any, user: User, document_id: int, link_id: int
) -> AiEvidenceDocument:
    """解除挂接。"""
    tenant_id = require_tenant_id(user)
    doc = service._get_doc(tenant_id, document_id)
    link = (
        service.db.query(AiEvidenceLink)
        .filter(
            AiEvidenceLink.tenant_id == tenant_id,
            AiEvidenceLink.document_id == document_id,
            AiEvidenceLink.id == link_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="关联记录不存在"
        )
    link.link_status = LINK_REJECTED
    service._write_audit(
        tenant_id=tenant_id,
        document_id=document_id,
        actor_id=getattr(user, "id", None),
        event_type="UNLINK",
        message=f"解除挂接 link#{link_id}",
        detail={
            "target_type": link.target_type,
            "target_id": link.target_id,
        },
    )
    remaining = (
        service.db.query(AiEvidenceLink)
        .filter(
            AiEvidenceLink.tenant_id == tenant_id,
            AiEvidenceLink.document_id == document_id,
            AiEvidenceLink.link_status == LINK_CONFIRMED,
            AiEvidenceLink.id != link_id,
        )
        .count()
    )
    if remaining == 0:
        doc.status = STATUS_PENDING_REVIEW
    service._refresh_conflicts(tenant_id, doc)
    service.db.commit()
    service.db.refresh(doc)
    return doc
