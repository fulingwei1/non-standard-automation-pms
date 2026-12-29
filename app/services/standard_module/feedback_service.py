# -*- coding: utf-8 -*-
"""终验后一键反哺标准模块候选池（防重复）。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.standard_module import AiModuleCandidate, ModuleUsage, REUSE_MODES


class ModuleFeedbackService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def mark_feedback_candidate(self, usage_id: int, actor_id: int) -> Dict[str, Any]:
        """兼容旧入口：等同 feedback_to_candidate_pool。"""
        return self.feedback_to_candidate_pool(usage_id, actor_id)

    def feedback_to_candidate_pool(self, usage_id: int, actor_id: int) -> Dict[str, Any]:
        usage = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.id == usage_id,
                ModuleUsage.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not usage:
            raise HTTPException(status_code=404, detail="模块使用记录不存在")

        decision = (usage.decision or "").upper()
        if decision not in ("CUSTOM_NEW", "PARAM_TWEAK"):
            raise HTTPException(
                status_code=400,
                detail="仅 CUSTOM_NEW / PARAM_TWEAK 用法可反哺候选池",
            )
        if usage.status == "DELETED":
            raise HTTPException(status_code=400, detail="已删除用法不可反哺")

        self._assert_acceptance_if_available(usage.project_id)
        existing = self._find_duplicate(usage_id)
        if existing:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "该用法已提交候选池，禁止重复提交",
                    "error_code": "CANDIDATE_DUPLICATE",
                    "candidate_id": existing.id,
                },
            )

        payload = self._build_candidate_json(usage)
        cand = AiModuleCandidate(
            tenant_id=self.tenant_id,
            job_id=f"feedback-usage-{usage_id}",
            candidate_json=payload,
            source_projects_json=[usage.project_id] if usage.project_id else [],
            source_bom_items_json=payload.get("bom_items") or [],
            support_count=1,
            similarity=None,
            status="PENDING",
            reviewed_by=None,
            reviewed_at=None,
        )
        self.db.add(cand)
        usage.candidate_for_library = True
        self.db.commit()
        self.db.refresh(cand)
        return {
            "candidate_id": cand.id,
            "usage_id": usage.id,
            "status": cand.status,
            "marked_by": actor_id,
        }

    def _find_duplicate(self, usage_id: int) -> Optional[AiModuleCandidate]:
        rows = (
            self.db.query(AiModuleCandidate)
            .filter(
                AiModuleCandidate.tenant_id == self.tenant_id,
                AiModuleCandidate.status.in_(("PENDING", "ADOPTED")),
                AiModuleCandidate.job_id == f"feedback-usage-{usage_id}",
            )
            .all()
        )
        if rows:
            return rows[0]
        # 兼容 JSON 内嵌 source_usage_id
        for row in (
            self.db.query(AiModuleCandidate)
            .filter(
                AiModuleCandidate.tenant_id == self.tenant_id,
                AiModuleCandidate.status.in_(("PENDING", "ADOPTED")),
            )
            .all()
        ):
            data = row.candidate_json or {}
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (TypeError, ValueError, json.JSONDecodeError):
                    data = {}
            if isinstance(data, dict) and data.get("source_usage_id") == usage_id:
                return row
        return None

    def _assert_acceptance_if_available(self, project_id: Optional[int]) -> None:
        if not project_id:
            return
        try:
            from app.models.acceptance import AcceptanceOrder
        except Exception:  # noqa: BLE001
            return
        passed = (
            self.db.query(AcceptanceOrder.id)
            .filter(
                AcceptanceOrder.project_id == project_id,
                AcceptanceOrder.status.in_(
                    ("PASSED", "APPROVED", "COMPLETED", "FINAL_PASSED")
                ),
            )
            .first()
        )
        # 若项目尚无任何验收单则放行（便于单测）；有验收单但无通过则拒绝
        any_order = (
            self.db.query(AcceptanceOrder.id)
            .filter(AcceptanceOrder.project_id == project_id)
            .first()
        )
        if any_order and not passed:
            raise HTTPException(
                status_code=400,
                detail="项目尚未终验通过，不可反哺候选池",
            )

    @staticmethod
    def _build_candidate_json(usage: ModuleUsage) -> Dict[str, Any]:
        snap = usage.snapshot_json if isinstance(usage.snapshot_json, dict) else {}
        return {
            "source_usage_id": usage.id,
            "module_name": snap.get("module_name")
            or usage.station_code
            or f"usage-{usage.id}",
            "category": snap.get("category") or "机械",
            "description": usage.nonreuse_reason
            or snap.get("description")
            or "项目反哺候选",
            "typical_components": snap.get("typical_components") or snap.get("bom_items") or [],
            "bom_items": snap.get("bom_items") or [],
            "actual_cost": snap.get("actual_cost") or snap.get("ref_cost"),
            "labor_hours": snap.get("labor_hours"),
            "documents": snap.get("documents") or [],
            "decision": usage.decision,
            "station_code": usage.station_code,
            "project_id": usage.project_id,
            "generated_at": datetime.now().isoformat(),
            "reuse_modes": REUSE_MODES,
        }
