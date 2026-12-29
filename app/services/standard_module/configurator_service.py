# -*- coding: utf-8 -*-
"""售前配置器（M2）：选型、冻结基线、立项带入。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter
from app.models.standard_module import (
    AiModuleVersion,
    AiStandardModule,
    ModuleSelectionBaseline,
    ModuleUsage,
    PUBLISHED_VERSION_STATUS,
    REUSE_MODES,
)
from app.services.standard_module.category import normalize_category
from app.services.standard_module.configurator_helpers import (
    compute_reuse_metrics,
    enrich_published,
    match_condition_text,
    prepare_selection_payload,
    resolve_published_version,
    usage_dict,
)
from app.services.standard_module.usage_service import ModuleUsageService


class PresaleConfiguratorService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def search_published_modules(
        self,
        *,
        category: Optional[str] = None,
        industry: Optional[str] = None,
        keyword: Optional[str] = None,
        pagination: PaginationParams,
    ) -> Dict[str, Any]:
        query = (
            self.db.query(AiStandardModule)
            .join(
                AiModuleVersion,
                and_(
                    AiModuleVersion.module_id == AiStandardModule.id,
                    AiModuleVersion.tenant_id == self.tenant_id,
                    AiModuleVersion.status == PUBLISHED_VERSION_STATUS,
                ),
            )
            .filter(AiStandardModule.tenant_id == self.tenant_id)
            .distinct()
        )
        if category:
            query = query.filter(
                AiStandardModule.category == normalize_category(category)
            )
        query = apply_keyword_filter(
            query,
            AiStandardModule,
            keyword,
            ["module_name", "module_code", "description", "category"],
        )
        query = query.order_by(
            AiStandardModule.usage_count.desc(), AiStandardModule.id.desc()
        )
        items = self._published_items(query.all(), industry)
        total = len(items)
        sliced = items[pagination.offset : pagination.offset + pagination.limit]
        return {"total": total, "items": sliced}

    def _published_items(self, rows, industry: Optional[str]) -> list:
        items = []
        for mod in rows:
            ver = resolve_published_version(self.db, self.tenant_id, mod.id)
            if not ver:
                continue
            if industry and not match_condition_text(ver, industry):
                continue
            items.append(enrich_published(self.db, self.tenant_id, mod, ver))
        return items

    def list_selections(self, flow_id: int) -> Dict[str, Any]:
        rows = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id.is_(None),
                ModuleUsage.status != "DELETED",
            )
            .order_by(ModuleUsage.station_code, ModuleUsage.id)
            .all()
        )
        return {"items": [usage_dict(r) for r in rows]}

    def upsert_selection(
        self, flow_id: int, payload: Dict[str, Any], _actor_id: int
    ) -> Dict[str, Any]:
        if self.has_active_baseline(flow_id):
            raise HTTPException(status_code=400, detail="选型基线已冻结，禁止修改")
        decision = (payload.get("decision") or "").strip().upper()
        if decision and decision not in REUSE_MODES:
            raise HTTPException(status_code=400, detail="decision 无效")
        station = (payload.get("station_code") or "").strip()
        if not station:
            raise HTTPException(status_code=400, detail="station_code 必填")
        decision = decision or "FULL_REUSE"
        enriched = prepare_selection_payload(
            self.db, self.tenant_id, payload, decision
        )
        usage_svc = ModuleUsageService(self.db, self.tenant_id)
        existing = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id.is_(None),
                ModuleUsage.station_code == station,
                ModuleUsage.status != "DELETED",
            )
            .first()
        )
        if existing:
            return self.update_selection(
                existing.id,
                {
                    **enriched,
                    **{k: v for k, v in payload.items() if k != "station_code"},
                },
            )
        row = usage_svc.create_usage(
            {
                **enriched,
                "flow_id": flow_id,
                "station_code": station,
                "decision": decision,
            }
        )
        return usage_dict(row)

    def update_selection(self, usage_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = self._get_usage(usage_id)
        if row.flow_id and self.has_active_baseline(row.flow_id):
            raise HTTPException(status_code=400, detail="选型基线已冻结，禁止修改")
        decision = row.decision
        if "decision" in payload and payload["decision"]:
            decision = str(payload["decision"]).strip().upper()
            if decision not in REUSE_MODES:
                raise HTTPException(status_code=400, detail="decision 无效")
            row.decision = decision
        merged = {**usage_dict(row), **payload, "decision": decision}
        prepared = prepare_selection_payload(
            self.db, self.tenant_id, merged, decision or "FULL_REUSE"
        )
        for field in (
            "module_id",
            "module_version_id",
            "parameters_json",
            "risk_ack_json",
            "nonreuse_reason",
            "snapshot_json",
            "version_label",
        ):
            if field in prepared:
                setattr(row, field, prepared[field])
            elif field in payload:
                setattr(row, field, payload[field])
        if "quantity" in payload and payload["quantity"] is not None:
            row.quantity = Decimal(str(payload["quantity"]))
        self.db.commit()
        self.db.refresh(row)
        return usage_dict(row)

    def delete_selection(self, usage_id: int) -> None:
        row = self._get_usage(usage_id)
        if row.flow_id and self.has_active_baseline(row.flow_id):
            raise HTTPException(status_code=400, detail="选型基线已冻结，禁止修改")
        row.status = "DELETED"
        self.db.commit()

    def flow_summary(self, flow_id: int) -> Dict[str, Any]:
        rows = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id.is_(None),
                ModuleUsage.status != "DELETED",
            )
            .all()
        )
        return self._compute_reuse_metrics(rows, enrich_costs=True)

    def freeze_baseline(self, flow_id: int, actor_id: int) -> Dict[str, Any]:
        summary = self.flow_summary(flow_id)
        if not summary.get("station_count"):
            raise HTTPException(status_code=400, detail="请先完成工位选型")
        (
            self.db.query(ModuleSelectionBaseline)
            .filter(
                ModuleSelectionBaseline.tenant_id == self.tenant_id,
                ModuleSelectionBaseline.flow_id == flow_id,
                ModuleSelectionBaseline.status == "ACTIVE",
            )
            .update({"status": "SUPERSEDED"}, synchronize_session=False)
        )
        rows = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id.is_(None),
                ModuleUsage.status != "DELETED",
            )
            .all()
        )
        for row in rows:
            row.status = "BASELINE_FROZEN"
        baseline = ModuleSelectionBaseline(
            tenant_id=self.tenant_id,
            flow_id=flow_id,
            status="ACTIVE",
            snapshot_json={
                "selections": [usage_dict(r) for r in rows],
                "summary": {
                    k: float(v) if isinstance(v, Decimal) else v
                    for k, v in summary.items()
                    if k != "pending_quote_items"
                },
            },
            reuse_rate_station=summary.get("reuse_rate_station"),
            reuse_rate_amount=summary.get("reuse_rate_amount"),
            total_cost=summary.get("total_cost"),
            max_lead_days=summary.get("max_lead_days"),
            pending_quote_count=summary.get("pending_quote_count"),
            frozen_by=actor_id,
            frozen_at=datetime.now(),
        )
        self.db.add(baseline)
        self.db.commit()
        self.db.refresh(baseline)
        return {"baseline_id": baseline.id, **summary}

    def apply_baseline_to_project(
        self, flow_id: int, project_id: int, actor_id: int
    ) -> Dict[str, Any]:
        baseline = self._active_baseline(flow_id)
        if not baseline:
            return {"applied": False, "message": "无 ACTIVE 选型基线"}
        rows = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.flow_id == flow_id,
                ModuleUsage.project_id.is_(None),
                ModuleUsage.status != "DELETED",
            )
            .all()
        )
        copied = 0
        for row in rows:
            if self._project_usage_exists(project_id, row):
                continue
            self.db.add(self._copy_usage_to_project(row, flow_id, project_id))
            copied += 1
        baseline.project_id = project_id
        self.db.commit()
        return {"applied": True, "copied_usages": copied, "baseline_id": baseline.id}

    def _project_usage_exists(self, project_id: int, source: ModuleUsage) -> bool:
        return (
            self.db.query(ModuleUsage.id)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.project_id == project_id,
                ModuleUsage.station_code == source.station_code,
                ModuleUsage.module_version_id == source.module_version_id,
                ModuleUsage.status != "DELETED",
            )
            .first()
            is not None
        )

    def _copy_usage_to_project(
        self, row: ModuleUsage, flow_id: int, project_id: int
    ) -> ModuleUsage:
        return ModuleUsage(
            tenant_id=self.tenant_id,
            flow_id=flow_id,
            project_id=project_id,
            machine_id=row.machine_id,
            station_code=row.station_code,
            module_id=row.module_id,
            module_version_id=row.module_version_id,
            version_label=row.version_label,
            quantity=row.quantity,
            parameters_json=row.parameters_json,
            decision=row.decision,
            nonreuse_reason=row.nonreuse_reason,
            risk_ack_json=row.risk_ack_json,
            snapshot_json=row.snapshot_json,
            status="ACTIVE",
        )

    def has_active_baseline(self, flow_id: int) -> bool:
        return self._active_baseline(flow_id) is not None

    def _active_baseline(self, flow_id: int) -> Optional[ModuleSelectionBaseline]:
        return (
            self.db.query(ModuleSelectionBaseline)
            .filter(
                ModuleSelectionBaseline.tenant_id == self.tenant_id,
                ModuleSelectionBaseline.flow_id == flow_id,
                ModuleSelectionBaseline.status == "ACTIVE",
            )
            .order_by(ModuleSelectionBaseline.id.desc())
            .first()
        )

    def _get_usage(self, usage_id: int) -> ModuleUsage:
        row = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.id == usage_id,
                ModuleUsage.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="选型记录不存在")
        return row

    def _compute_reuse_metrics(self, rows, *, enrich_costs: bool = False):
        return compute_reuse_metrics(
            self.db, self.tenant_id, rows, enrich_costs=enrich_costs
        )
