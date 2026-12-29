# -*- coding: utf-8 -*-
"""模块使用实例与历史 BOM 映射（不回写已冻结旧基线）。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.standard_module import (
    AiModuleVersion,
    AiStandardModule,
    ModuleUsage,
    ModuleUsageHistoryItem,
)


class ModuleUsageService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def list_usages(
        self,
        *,
        project_id: Optional[int] = None,
        flow_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        query = self.db.query(ModuleUsage).filter(
            ModuleUsage.tenant_id == self.tenant_id,
            ModuleUsage.status != "DELETED",
        )
        if project_id is not None:
            query = query.filter(ModuleUsage.project_id == project_id)
        if flow_id is not None:
            query = query.filter(ModuleUsage.flow_id == flow_id)
        total = query.count()
        rows = apply_pagination(
            query.order_by(ModuleUsage.id.desc()), offset, limit
        ).all()
        items: List[Dict[str, Any]] = [
            {
                "id": r.id,
                "flow_id": r.flow_id,
                "project_id": r.project_id,
                "station_code": r.station_code,
                "module_id": r.module_id,
                "module_version_id": r.module_version_id,
                "decision": r.decision,
                "status": r.status,
                "candidate_for_library": bool(r.candidate_for_library),
            }
            for r in rows
        ]
        return {"total": total, "items": items}

    def create_usage(self, payload: Dict[str, Any]) -> ModuleUsage:
        module_id = payload.get("module_id")
        version_id = payload.get("module_version_id")
        if module_id:
            self._assert_selectable(int(module_id), version_id)
        row = ModuleUsage(
            tenant_id=self.tenant_id,
            flow_id=payload.get("flow_id"),
            project_id=payload.get("project_id"),
            machine_id=payload.get("machine_id"),
            station_code=payload.get("station_code"),
            module_id=module_id,
            module_version_id=version_id,
            version_label=payload.get("version_label"),
            quantity=Decimal(str(payload.get("quantity") or 1)),
            parameters_json=payload.get("parameters_json"),
            decision=payload.get("decision"),
            nonreuse_reason=payload.get("nonreuse_reason"),
            candidate_for_library=bool(payload.get("candidate_for_library")),
            delta_json=payload.get("delta_json"),
            snapshot_json=payload.get("snapshot_json"),
            risk_ack_json=payload.get("risk_ack_json"),
            status=payload.get("status") or "ACTIVE",
        )
        self.db.add(row)
        if module_id:
            mod = (
                self.db.query(AiStandardModule)
                .filter(
                    AiStandardModule.id == module_id,
                    AiStandardModule.tenant_id == self.tenant_id,
                )
                .first()
            )
            if mod:
                mod.usage_count = (mod.usage_count or 0) + 1
        self.db.commit()
        self.db.refresh(row)

        # Phase 3 M5：跨项目实际采用记复用贡献分（同项目同模块防刷）
        try:
            from app.services.standard_module.incentive_service import (
                ModuleIncentiveService,
            )

            ModuleIncentiveService(self.db, self.tenant_id).award_cross_project_reuse(
                usage=row
            )
        except Exception:  # noqa: BLE001 - 激励失败不影响用法写入
            pass
        return row

    def add_history_item(
        self,
        usage_id: int,
        *,
        bom_item_id: Optional[int] = None,
        baseline_item_id: Optional[int] = None,
    ) -> ModuleUsageHistoryItem:
        usage = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.id == usage_id,
                ModuleUsage.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not usage:
            raise HTTPException(status_code=404, detail="模块使用实例不存在")
        row = ModuleUsageHistoryItem(
            tenant_id=self.tenant_id,
            module_usage_id=usage.id,
            bom_item_id=bom_item_id,
            baseline_item_id=baseline_item_id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _assert_selectable(self, module_id: int, version_id: Optional[int]) -> None:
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
        if not version_id:
            return
        ver = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
                AiModuleVersion.module_id == module_id,
            )
            .first()
        )
        if not ver:
            raise HTTPException(status_code=404, detail="模块版本不存在")
        if ver.status == "DEPRECATED":
            raise HTTPException(
                status_code=400,
                detail="淘汰版本禁止新选，请改用替代模块",
            )
