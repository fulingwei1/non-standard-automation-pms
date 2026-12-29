# -*- coding: utf-8 -*-
"""模块版本生命周期：创建 / 提交 / 流转；发布后不可变。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.standard_module import AiModuleVersion, AiStandardModule

IMMUTABLE_STATUSES = {"RECOMMENDED", "DEPRECATED"}
ALLOWED_TRANSITIONS = {
    # 进入 REVIEWED 只能走 /submit，避免绕过 submitted_by
    "DRAFT": {"DEPRECATED"},
    "REVIEWED": {"RECOMMENDED", "DRAFT", "DEPRECATED"},
    "RECOMMENDED": {"DEPRECATED"},
    "DEPRECATED": set(),
}


class ModuleVersionService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def create_version(
        self,
        module_id: int,
        *,
        version: str,
        actor_id: int,
        payload: Optional[Dict[str, Any]] = None,
    ) -> AiModuleVersion:
        mod = self._get_module(module_id)
        ver_label = (version or "").strip()
        if not ver_label:
            raise HTTPException(status_code=400, detail="version 不能为空")
        exists = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == module_id,
                AiModuleVersion.version == ver_label,
            )
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="同模块下版本号已存在")

        data = payload or {}
        row = AiModuleVersion(
            tenant_id=self.tenant_id,
            module_id=mod.id,
            version=ver_label[:40],
            status="DRAFT",
            interface_spec_json=data.get("interface_spec_json"),
            parameters_json=data.get("parameters_json"),
            conditions_json=data.get("conditions_json"),
            labor_json=data.get("labor_json") or self._default_labor(),
            acceptance_json=data.get("acceptance_json"),
            child_versions_json=data.get("child_versions_json"),
            cost_snapshot_json=data.get("cost_snapshot_json"),
            change_note=data.get("change_note"),
            source_project_id=data.get("source_project_id"),
            contributors_json=data.get("contributors_json"),
            submitted_by=None,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def submit(self, version_id: int, actor_id: int) -> AiModuleVersion:
        row = self._get_version(version_id)
        if row.status != "DRAFT":
            raise HTTPException(status_code=400, detail="仅草稿可提交审核")
        self._assert_mutable(row)
        row.submitted_at = datetime.now()
        row.submitted_by = actor_id
        row.status = "REVIEWED"
        self.db.commit()
        self.db.refresh(row)
        return row

    def transition(
        self,
        version_id: int,
        *,
        target_status: str,
        actor_id: int,
        replacement_module_id: Optional[int] = None,
    ) -> AiModuleVersion:
        row = self._get_version(version_id)
        target = (target_status or "").upper().strip()
        allowed = ALLOWED_TRANSITIONS.get(row.status, set())
        if target not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"不允许从 {row.status} 流转到 {target}",
            )

        # 审核人不得是提交人（进入 RECOMMENDED / 从 REVIEWED 驳回等）
        if row.status == "REVIEWED" and target in {"RECOMMENDED", "DRAFT", "DEPRECATED"}:
            if row.submitted_by is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="版本尚未记录提交人，请先通过 /submit 提交审核",
                )
            if int(row.submitted_by) == int(actor_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="审核人不得是提交人",
                )

        if target == "RECOMMENDED":
            self._assert_mutable(row)
            row.approved_by = actor_id
            row.approved_at = datetime.now()
            mod = self._get_module(row.module_id)
            mod.current_version_id = row.id
        elif target == "DEPRECATED":
            mod = self._get_module(row.module_id)
            if replacement_module_id:
                repl = self._get_module(replacement_module_id)
                mod.replacement_module_id = repl.id
            if mod.current_version_id == row.id:
                mod.current_version_id = None

        row.status = target
        self.db.commit()
        self.db.refresh(row)

        # Phase 3 M5：发布上线后给提交人记沉淀发布分
        if target == "RECOMMENDED":
            try:
                from app.services.standard_module.incentive_service import (
                    ModuleIncentiveService,
                )

                ModuleIncentiveService(self.db, self.tenant_id).award_publish(
                    version=row,
                    engineer_id=row.submitted_by,
                    event_at=row.approved_at,
                )
            except Exception:  # noqa: BLE001 - 激励失败不影响发布主流程
                pass
        return row

    def get_version(self, version_id: int) -> AiModuleVersion:
        return self._get_version(version_id)

    def list_versions(self, module_id: int) -> list:
        self._get_module(module_id)
        return (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == module_id,
            )
            .order_by(AiModuleVersion.id.desc())
            .all()
        )

    def _get_module(self, module_id: int) -> AiStandardModule:
        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not mod:
            raise HTTPException(status_code=404, detail="标准模块不存在")
        return mod

    def _get_version(self, version_id: int) -> AiModuleVersion:
        row = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="模块版本不存在")
        return row

    @staticmethod
    def _assert_mutable(row: AiModuleVersion) -> None:
        if row.status in IMMUTABLE_STATUSES:
            raise HTTPException(status_code=400, detail="已发布/淘汰版本内容不可修改")

    @staticmethod
    def _default_labor() -> Dict[str, Any]:
        groups = ["机械设计", "电气设计", "软件开发", "装配调试", "现场服务"]
        return {
            g: {"first_design_hours": 0, "reuse_hours": 0} for g in groups
        }
