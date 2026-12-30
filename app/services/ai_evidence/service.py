# -*- coding: utf-8 -*-
"""AI 文档识别及证据关联服务。"""

from __future__ import annotations

import math
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.ai_evidence import (
    AiEvidenceAuditLog,
    AiEvidenceDocument,
    AiEvidenceLink,
)
from app.models.project.core import Project
from app.models.user import User
from app.services.ai_evidence.conflicts import detect_conflicts
from app.services.ai_evidence.constants import (
    ALLOWED_EXTENSIONS,
    AUTO_MATCH_THRESHOLD,
    DOC_TYPE_UNKNOWN,
    LINK_AUTO,
    LINK_CANDIDATE,
    LINK_CONFIRMED,
    LINK_REJECTED,
    STATUS_EXTRACTED,
    STATUS_LINKED,
    STATUS_PENDING_REVIEW,
    STATUS_UPLOADED,
)
from app.services.ai_evidence.extractors import (
    DocumentExtractorProvider,
    get_default_extractor,
)
from app.services.ai_evidence.matching import find_match_candidates
from app.services.ai_evidence.storage import (
    compute_sha256,
    dumps_json,
    guess_mime,
    loads_json,
    require_tenant_id,
    resolve_storage_path,
    store_file,
)


class AiEvidenceService:
    """证据上传、识别、匹配、红灯与人工复核。"""

    def __init__(
        self,
        db: Session,
        extractor: Optional[DocumentExtractorProvider] = None,
    ):
        self.db = db
        self.extractor = extractor or get_default_extractor()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _write_audit(
        self,
        *,
        tenant_id: int,
        event_type: str,
        message: str,
        actor_id: Optional[int] = None,
        document_id: Optional[int] = None,
        field_name: Optional[str] = None,
        old_value: Optional[str] = None,
        new_value: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> AiEvidenceAuditLog:
        row = AiEvidenceAuditLog(
            tenant_id=tenant_id,
            document_id=document_id,
            actor_id=actor_id,
            event_type=event_type,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
            message=message,
            detail_json=dumps_json(detail) if detail is not None else None,
        )
        self.db.add(row)
        return row

    def _get_doc(self, tenant_id: int, document_id: int) -> AiEvidenceDocument:
        row = (
            self.db.query(AiEvidenceDocument)
            .filter(
                AiEvidenceDocument.tenant_id == tenant_id,
                AiEvidenceDocument.id == document_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="证据原件不存在"
            )
        return row

    def _apply_extraction(self, doc: AiEvidenceDocument, result) -> None:
        snapshot = result.to_snapshot()
        doc.doc_type = result.doc_type or DOC_TYPE_UNKNOWN
        doc.doc_no = result.doc_no
        doc.counterparty_name = result.counterparty_name
        doc.amount = result.amount
        doc.doc_date = result.doc_date
        doc.has_seal_or_signature = result.has_seal_or_signature
        doc.confidence = result.confidence
        doc.extracted_fields_json = dumps_json(
            {
                **result.extracted_fields,
                "evidence_snippets": result.evidence_snippets,
            }
        )
        doc.ai_snapshot_json = dumps_json(snapshot)
        doc.extractor_provider = result.provider
        doc.source_text = result.source_text[:50000] if result.source_text else None
        doc.status = STATUS_EXTRACTED

    def _refresh_conflicts(
        self,
        tenant_id: int,
        doc: AiEvidenceDocument,
        *,
        linked_project: Optional[Project] = None,
        linked_amount=None,
        linked_counterparty=None,
        reference_dates=None,
    ) -> List[Dict[str, Any]]:
        if linked_project is None and doc.project_id:
            linked_project = (
                self.db.query(Project)
                .filter(
                    Project.tenant_id == tenant_id,
                    Project.id == doc.project_id,
                )
                .first()
            )
        conflicts = detect_conflicts(
            self.db,
            tenant_id=tenant_id,
            document=doc,
            linked_project=linked_project,
            linked_amount=linked_amount,
            linked_counterparty=linked_counterparty,
            reference_dates=reference_dates,
        )
        codes = sorted({c["code"] for c in conflicts})
        doc.has_conflict = bool(conflicts)
        doc.conflict_codes_json = dumps_json(codes)
        if conflicts and doc.status == STATUS_EXTRACTED:
            doc.status = STATUS_PENDING_REVIEW
        return conflicts

    def _persist_candidates(
        self,
        tenant_id: int,
        doc: AiEvidenceDocument,
        candidates: List[Dict[str, Any]],
        actor_id: Optional[int],
    ) -> None:
        # 清除旧候选（保留已确认）
        stale = (
            self.db.query(AiEvidenceLink)
            .filter(
                AiEvidenceLink.tenant_id == tenant_id,
                AiEvidenceLink.document_id == doc.id,
                AiEvidenceLink.link_status.in_([LINK_CANDIDATE, LINK_AUTO]),
            )
            .all()
        )
        for row in stale:
            self.db.delete(row)

        auto_linked = False
        for cand in candidates:
            link = AiEvidenceLink(
                tenant_id=tenant_id,
                document_id=doc.id,
                project_id=cand.get("project_id"),
                target_type=cand["target_type"],
                target_id=cand["target_id"],
                target_ref=cand.get("target_ref"),
                match_score=cand["match_score"],
                match_reasons_json=dumps_json(cand.get("match_reasons") or []),
                link_status=cand.get("link_status") or LINK_CANDIDATE,
            )
            self.db.add(link)
            if (
                cand.get("link_status") == LINK_AUTO
                and cand["match_score"] >= AUTO_MATCH_THRESHOLD
                and not auto_linked
            ):
                # 自动挂接最高分
                link.link_status = LINK_CONFIRMED
                link.confirmed_at = datetime.utcnow()
                link.confirmed_by = actor_id
                if cand.get("project_id"):
                    doc.project_id = cand["project_id"]
                doc.status = STATUS_LINKED
                auto_linked = True
                self._write_audit(
                    tenant_id=tenant_id,
                    document_id=doc.id,
                    actor_id=actor_id,
                    event_type="AUTO_LINK",
                    message=f"自动挂接 {cand['target_type']}#{cand['target_id']}",
                    detail=cand,
                )

    def _validate_upload_name(self, filename: str) -> None:
        ext = Path(filename or "").suffix.lower()
        if ext and ext not in ALLOWED_EXTENSIONS and ext != ".txt":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的文件类型: {ext}",
            )

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def dashboard_summary(self, user: User) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        base = self.db.query(AiEvidenceDocument).filter(
            AiEvidenceDocument.tenant_id == tenant_id
        )
        total = base.count()
        pending = base.filter(
            AiEvidenceDocument.status == STATUS_PENDING_REVIEW
        ).count()
        conflict = base.filter(AiEvidenceDocument.has_conflict.is_(True)).count()
        auto_linked = (
            self.db.query(AiEvidenceLink)
            .filter(
                AiEvidenceLink.tenant_id == tenant_id,
                AiEvidenceLink.link_status == LINK_CONFIRMED,
            )
            .count()
        )
        by_type_rows = (
            self.db.query(
                AiEvidenceDocument.doc_type, func.count(AiEvidenceDocument.id)
            )
            .filter(AiEvidenceDocument.tenant_id == tenant_id)
            .group_by(AiEvidenceDocument.doc_type)
            .all()
        )
        by_doc_type = {k: int(v) for k, v in by_type_rows}
        by_conflict: Dict[str, int] = {}
        conflict_rows = (
            self.db.query(AiEvidenceDocument.conflict_codes_json)
            .filter(
                AiEvidenceDocument.tenant_id == tenant_id,
                AiEvidenceDocument.has_conflict.is_(True),
            )
            .all()
        )
        for (codes_json,) in conflict_rows:
            for code in loads_json(codes_json, []) or []:
                by_conflict[code] = by_conflict.get(code, 0) + 1
        return {
            "total_documents": total,
            "auto_linked_count": auto_linked,
            "pending_review_count": pending,
            "conflict_count": conflict,
            "by_doc_type": by_doc_type,
            "by_conflict_code": by_conflict,
        }

    def list_documents(
        self,
        user: User,
        pagination: PaginationParams,
        *,
        keyword: Optional[str] = None,
        doc_type: Optional[str] = None,
        status_filter: Optional[str] = None,
        conflict_code: Optional[str] = None,
        project_id: Optional[int] = None,
        has_conflict: Optional[bool] = None,
    ) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        query = self.db.query(AiEvidenceDocument).filter(
            AiEvidenceDocument.tenant_id == tenant_id
        )
        if doc_type:
            query = query.filter(AiEvidenceDocument.doc_type == doc_type)
        if status_filter:
            query = query.filter(AiEvidenceDocument.status == status_filter)
        if project_id is not None:
            query = query.filter(AiEvidenceDocument.project_id == project_id)
        if has_conflict is not None:
            query = query.filter(AiEvidenceDocument.has_conflict.is_(has_conflict))
        if conflict_code:
            query = query.filter(
                AiEvidenceDocument.conflict_codes_json.contains(conflict_code)
            )
        query = apply_keyword_filter(
            query,
            AiEvidenceDocument,
            keyword,
            ["original_filename", "doc_no", "counterparty_name"],
        )
        total = query.count()
        query = query.order_by(AiEvidenceDocument.id.desc())
        items = apply_pagination(query, pagination.offset, pagination.limit).all()
        pages = math.ceil(total / pagination.limit) if pagination.limit else 0
        return {
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.limit,
            "pages": pages,
        }

    def get_document(self, user: User, document_id: int) -> Dict[str, Any]:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        links = (
            self.db.query(AiEvidenceLink)
            .filter(
                AiEvidenceLink.tenant_id == tenant_id,
                AiEvidenceLink.document_id == document_id,
            )
            .all()
        )
        conflicts = detect_conflicts(
            self.db, tenant_id=tenant_id, document=doc
        )
        candidates = find_match_candidates(
            self.db, tenant_id=tenant_id, document=doc
        )
        return {
            "document": doc,
            "links": links,
            "conflicts": conflicts,
            "candidates": candidates,
        }

    def upload_and_extract(
        self,
        user: User,
        *,
        file_bytes: bytes,
        filename: str,
        mime_type: Optional[str] = None,
        hinted_doc_type: Optional[str] = None,
        text: Optional[str] = None,
    ) -> AiEvidenceDocument:
        tenant_id = require_tenant_id(user)
        self._validate_upload_name(filename)
        mime = mime_type or guess_mime(filename)
        digest = compute_sha256(file_bytes)

        existing = (
            self.db.query(AiEvidenceDocument)
            .filter(
                AiEvidenceDocument.tenant_id == tenant_id,
                AiEvidenceDocument.file_sha256 == digest,
            )
            .first()
        )
        if existing:
            # 去重：保留原件，触发重新识别可选；此处返回已有并记审计
            self._write_audit(
                tenant_id=tenant_id,
                document_id=existing.id,
                actor_id=getattr(user, "id", None),
                event_type="DUPLICATE_UPLOAD",
                message="相同 SHA-256 原件已存在，跳过重复落盘",
                detail={"sha256": digest, "filename": filename},
            )
            self.db.commit()
            self.db.refresh(existing)
            return existing

        digest, size, storage_path = store_file(
            tenant_id, file_bytes, filename, sha256=digest
        )
        now = datetime.utcnow()
        doc = AiEvidenceDocument(
            tenant_id=tenant_id,
            doc_type=hinted_doc_type or DOC_TYPE_UNKNOWN,
            status=STATUS_UPLOADED,
            original_filename=filename,
            mime_type=mime,
            file_size_bytes=size,
            file_sha256=digest,
            storage_path=storage_path,
            uploaded_by=getattr(user, "id", None),
            uploaded_at=now,
            has_seal_or_signature="UNKNOWN",
            confidence=Decimal("0"),
            has_conflict=False,
        )
        self.db.add(doc)
        self.db.flush()
        self._write_audit(
            tenant_id=tenant_id,
            document_id=doc.id,
            actor_id=getattr(user, "id", None),
            event_type="UPLOAD",
            message=f"上传证据原件 {filename}",
            detail={"sha256": digest, "size": size},
        )

        result = self.extractor.extract(
            file_bytes=file_bytes,
            filename=filename,
            mime_type=mime,
            text=text,
            hinted_doc_type=hinted_doc_type,
        )
        self._apply_extraction(doc, result)
        self._write_audit(
            tenant_id=tenant_id,
            document_id=doc.id,
            actor_id=getattr(user, "id", None),
            event_type="EXTRACT",
            message=f"完成抽取 provider={result.provider}",
            detail=result.to_snapshot(),
        )

        candidates = find_match_candidates(
            self.db, tenant_id=tenant_id, document=doc
        )
        self._persist_candidates(
            tenant_id, doc, candidates, getattr(user, "id", None)
        )
        linked_project = None
        if doc.project_id:
            linked_project = (
                self.db.query(Project)
                .filter(
                    Project.tenant_id == tenant_id, Project.id == doc.project_id
                )
                .first()
            )
        self._refresh_conflicts(
            tenant_id, doc, linked_project=linked_project
        )
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def upload_batch(
        self,
        user: User,
        files: Sequence[Dict[str, Any]],
        *,
        hinted_doc_type: Optional[str] = None,
    ) -> List[AiEvidenceDocument]:
        docs = []
        for item in files:
            docs.append(
                self.upload_and_extract(
                    user,
                    file_bytes=item["content"],
                    filename=item["filename"],
                    mime_type=item.get("mime_type"),
                    hinted_doc_type=hinted_doc_type or item.get("doc_type"),
                    text=item.get("text"),
                )
            )
        return docs

    def extract_from_text(
        self,
        user: User,
        *,
        text: str,
        filename: str = "manual_text.txt",
        mime_type: str = "text/plain",
        hinted_doc_type: Optional[str] = None,
    ) -> AiEvidenceDocument:
        content = text.encode("utf-8")
        return self.upload_and_extract(
            user,
            file_bytes=content,
            filename=filename,
            mime_type=mime_type,
            hinted_doc_type=hinted_doc_type,
            text=text,
        )

    def re_extract(
        self,
        user: User,
        document_id: int,
        *,
        text: Optional[str] = None,
        hinted_doc_type: Optional[str] = None,
    ) -> AiEvidenceDocument:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        path = resolve_storage_path(doc.storage_path)
        file_bytes = path.read_bytes() if path.exists() else b""
        result = self.extractor.extract(
            file_bytes=file_bytes or None,
            filename=doc.original_filename,
            mime_type=doc.mime_type,
            text=text or doc.source_text,
            hinted_doc_type=hinted_doc_type or doc.doc_type,
        )
        old_snapshot = doc.ai_snapshot_json
        self._apply_extraction(doc, result)
        self._write_audit(
            tenant_id=tenant_id,
            document_id=doc.id,
            actor_id=getattr(user, "id", None),
            event_type="RE_EXTRACT",
            message="重新识别",
            old_value=old_snapshot,
            new_value=doc.ai_snapshot_json,
        )
        candidates = find_match_candidates(
            self.db, tenant_id=tenant_id, document=doc
        )
        self._persist_candidates(
            tenant_id, doc, candidates, getattr(user, "id", None)
        )
        self._refresh_conflicts(tenant_id, doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def review_fields(
        self,
        user: User,
        document_id: int,
        updates: Dict[str, Any],
    ) -> AiEvidenceDocument:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        editable = {
            "doc_type",
            "doc_no",
            "counterparty_name",
            "amount",
            "doc_date",
            "has_seal_or_signature",
            "review_note",
        }
        for field, new_val in updates.items():
            if field not in editable or new_val is None:
                continue
            old_val = getattr(doc, field, None)
            if str(old_val) == str(new_val):
                continue
            setattr(doc, field, new_val)
            self._write_audit(
                tenant_id=tenant_id,
                document_id=doc.id,
                actor_id=getattr(user, "id", None),
                event_type="FIELD_CORRECTION",
                field_name=field,
                old_value=str(old_val) if old_val is not None else None,
                new_value=str(new_val),
                message=f"人工修正字段 {field}",
            )
        doc.reviewed_by = getattr(user, "id", None)
        doc.reviewed_at = datetime.utcnow()
        if doc.status == STATUS_PENDING_REVIEW:
            doc.status = STATUS_EXTRACTED
        self._refresh_conflicts(tenant_id, doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def list_candidates(self, user: User, document_id: int) -> List[Dict[str, Any]]:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        return find_match_candidates(self.db, tenant_id=tenant_id, document=doc)

    def confirm_link(
        self,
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
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        if project_id:
            proj = (
                self.db.query(Project)
                .filter(Project.tenant_id == tenant_id, Project.id == project_id)
                .first()
            )
            if not proj:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在或越权"
                )
            doc.project_id = project_id

        link = (
            self.db.query(AiEvidenceLink)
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
                project_id=project_id or doc.project_id,
                target_type=target_type,
                target_id=target_id,
                target_ref=target_ref,
                match_score=match_score or Decimal("1"),
                match_reasons_json=dumps_json(match_reasons or ["manual"]),
            )
            self.db.add(link)
        link.link_status = LINK_CONFIRMED
        link.confirmed_by = getattr(user, "id", None)
        link.confirmed_at = now
        if target_ref:
            link.target_ref = target_ref
        if project_id:
            link.project_id = project_id
        doc.status = STATUS_LINKED
        self._write_audit(
            tenant_id=tenant_id,
            document_id=document_id,
            actor_id=getattr(user, "id", None),
            event_type="CONFIRM_LINK",
            message=f"确认挂接 {target_type}#{target_id}",
            detail={
                "target_type": target_type,
                "target_id": target_id,
                "project_id": project_id,
            },
        )
        linked_project = None
        if doc.project_id:
            linked_project = (
                self.db.query(Project)
                .filter(
                    Project.tenant_id == tenant_id, Project.id == doc.project_id
                )
                .first()
            )
        self._refresh_conflicts(tenant_id, doc, linked_project=linked_project)
        self.db.commit()
        self.db.refresh(link)
        return link

    def unlink(
        self, user: User, document_id: int, link_id: int
    ) -> AiEvidenceDocument:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        link = (
            self.db.query(AiEvidenceLink)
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
        self._write_audit(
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
            self.db.query(AiEvidenceLink)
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
        self._refresh_conflicts(tenant_id, doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def list_audit_logs(
        self, user: User, document_id: int
    ) -> List[AiEvidenceAuditLog]:
        tenant_id = require_tenant_id(user)
        self._get_doc(tenant_id, document_id)
        return (
            self.db.query(AiEvidenceAuditLog)
            .filter(
                AiEvidenceAuditLog.tenant_id == tenant_id,
                AiEvidenceAuditLog.document_id == document_id,
            )
            .order_by(AiEvidenceAuditLog.id.desc())
            .all()
        )

    def get_file_path(self, user: User, document_id: int) -> Path:
        tenant_id = require_tenant_id(user)
        doc = self._get_doc(tenant_id, document_id)
        path = resolve_storage_path(doc.storage_path)
        if not path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="原件文件不存在"
            )
        return path
