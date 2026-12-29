# -*- coding: utf-8 -*-
"""候选池管理：列表 / 采纳为草稿（不覆盖已发布版本）。"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_pagination
from app.models.standard_module import (
    AiModuleCandidate,
    AiModuleVersion,
    AiStandardModule,
)
from app.services.standard_module.category import normalize_category


class CandidateService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_candidates(
        self,
        *,
        status: Optional[str] = None,
        pagination: Optional[PaginationParams] = None,
    ) -> Dict[str, Any]:
        query = self.db.query(AiModuleCandidate).filter(
            AiModuleCandidate.tenant_id == self.tenant_id
        )
        if status:
            query = query.filter(AiModuleCandidate.status == status.upper())
        query = query.order_by(
            AiModuleCandidate.support_count.desc(), AiModuleCandidate.id.desc()
        )
        total = query.count()
        offset = pagination.offset if pagination else 0
        limit = pagination.limit if pagination else 50
        rows = apply_pagination(query, offset, limit).all()
        return {
            "total": total,
            "items": [self._serialize(r) for r in rows],
        }

    def adopt(
        self,
        candidate_id: int,
        *,
        actor_id: int,
        merge_module_id: Optional[int] = None,
        module_code: Optional[str] = None,
        version: str = "v1.0",
    ) -> Dict[str, Any]:
        cand = (
            self.db.query(AiModuleCandidate)
            .filter(
                AiModuleCandidate.id == candidate_id,
                AiModuleCandidate.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not cand:
            raise HTTPException(status_code=404, detail="候选不存在")
        if cand.status == "ADOPTED":
            raise HTTPException(status_code=400, detail="候选已采纳")

        payload = cand.candidate_json or {}
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except (TypeError, ValueError, json.JSONDecodeError):
                payload = {}

        if merge_module_id:
            mod = (
                self.db.query(AiStandardModule)
                .filter(
                    AiStandardModule.id == merge_module_id,
                    AiStandardModule.tenant_id == self.tenant_id,
                )
                .first()
            )
            if not mod:
                raise HTTPException(status_code=404, detail="目标模块不存在")
            # 合并摘要，不覆盖已发布版本
            if payload.get("description"):
                mod.description = payload["description"]
            if payload.get("typical_components") is not None:
                mod.typical_components = json.dumps(
                    payload["typical_components"], ensure_ascii=False
                )
            mod.source_count = (mod.source_count or 0) + (cand.support_count or 1)
        else:
            name = (payload.get("module_name") or f"候选模块-{candidate_id}")[:100]
            existing = (
                self.db.query(AiStandardModule)
                .filter(
                    AiStandardModule.tenant_id == self.tenant_id,
                    AiStandardModule.module_name == name,
                )
                .first()
            )
            if existing:
                mod = existing
            else:
                mod = AiStandardModule(
                    tenant_id=self.tenant_id,
                    module_name=name,
                    module_code=(module_code or None),
                    category=normalize_category(payload.get("category")),
                    description=payload.get("description") or "",
                    typical_components=json.dumps(
                        payload.get("typical_components") or [], ensure_ascii=False
                    ),
                    ref_cost=Decimal(str(payload.get("ref_cost") or 0)),
                    source_count=cand.support_count or 1,
                    usage_count=0,
                    owner_id=actor_id,
                    created_by=actor_id,
                )
                self.db.add(mod)
                self.db.flush()

        # 仅创建 DRAFT 版本；若同版本已是 RECOMMENDED，则换新草稿号
        ver_label = version
        clash = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == mod.id,
                AiModuleVersion.version == ver_label,
            )
            .first()
        )
        if clash and clash.status in {"RECOMMENDED", "DEPRECATED", "REVIEWED"}:
            ver_label = f"{version}-draft-{candidate_id}"
        elif clash and clash.status == "DRAFT":
            row = clash
            cand.status = "ADOPTED"
            cand.target_module_id = mod.id
            cand.reviewed_by = actor_id
            cand.reviewed_at = datetime.now()
            self.db.commit()
            return {
                "module_id": mod.id,
                "version_id": row.id,
                "version": row.version,
                "status": row.status,
            }

        row = AiModuleVersion(
            tenant_id=self.tenant_id,
            module_id=mod.id,
            version=ver_label[:40],
            status="DRAFT",
            change_note=f"采纳候选 #{candidate_id}",
            source_project_id=(
                (cand.source_projects_json or [None])[0]
                if isinstance(cand.source_projects_json, list)
                else None
            ),
            labor_json={
                g: {"first_design_hours": 0, "reuse_hours": 0}
                for g in ["机械设计", "电气设计", "软件开发", "装配调试", "现场服务"]
            },
        )
        self.db.add(row)
        self.db.flush()

        cand.status = "ADOPTED"
        cand.target_module_id = mod.id
        cand.reviewed_by = actor_id
        cand.reviewed_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        comps = payload.get("typical_components") or []
        if isinstance(comps, list) and comps:
            from app.services.standard_module.content_service import ModuleContentService

            ModuleContentService(self.db, self.tenant_id).copy_components_as_bom(
                row.id, comps
            )
        return {
            "module_id": mod.id,
            "version_id": row.id,
            "version": row.version,
            "status": row.status,
        }

    @staticmethod
    def _serialize(row: AiModuleCandidate) -> Dict[str, Any]:
        return {
            "id": row.id,
            "job_id": row.job_id,
            "candidate": row.candidate_json,
            "source_projects": row.source_projects_json,
            "source_bom_items": row.source_bom_items_json,
            "support_count": row.support_count,
            "similarity": float(row.similarity or 0),
            "status": row.status,
            "target_module_id": row.target_module_id,
            "reviewed_by": row.reviewed_by,
            "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        }
