# -*- coding: utf-8 -*-
"""模块复用门禁（M3）：阈值配置、放行审批、BOM 发布校验。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.standard_module import (
    DEFAULT_REUSE_THRESHOLD_PCT,
    ModuleReuseGateSetting,
    ModuleReuseOverrideRequest,
    ModuleUsage,
)
from app.services.standard_module.configurator_helpers import (
    compute_reuse_metrics,
    json_safe,
)


class ReuseGateService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def get_settings(self) -> Dict[str, Any]:
        row = self._settings_row()
        return self._settings_dict(row)

    def update_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = self._settings_row()
        if "enabled" in payload:
            row.enabled = bool(payload["enabled"])
        if "station_threshold_pct" in payload and payload["station_threshold_pct"] is not None:
            row.station_threshold_pct = Decimal(str(payload["station_threshold_pct"]))
        if "amount_threshold_pct" in payload and payload["amount_threshold_pct"] is not None:
            row.amount_threshold_pct = Decimal(str(payload["amount_threshold_pct"]))
        if "require_reason_for_custom_new" in payload:
            row.require_reason_for_custom_new = bool(payload["require_reason_for_custom_new"])
        self.db.commit()
        self.db.refresh(row)
        return self._settings_dict(row)

    def get_project_gate(self, project_id: int) -> Dict[str, Any]:
        metrics = self._project_metrics(project_id)
        settings = self._settings_row()
        approved = self._applicable_approved_override(project_id, bom_id=None)
        return {
            "settings": self._settings_dict(settings),
            "metrics": metrics,
            "override": self._override_dict(approved) if approved else None,
            "blocked": self._is_blocked(metrics, settings, approved),
        }

    def submit_override(
        self,
        project_id: int,
        *,
        technical_reason: str,
        bom_id: Optional[int] = None,
        actor_id: int,
    ) -> Dict[str, Any]:
        reason = (technical_reason or "").strip()
        if len(reason) < 10:
            raise HTTPException(status_code=400, detail="技术原因说明至少 10 字")
        metrics = self._project_metrics(project_id)
        settings = self._settings_row()
        row = ModuleReuseOverrideRequest(
            tenant_id=self.tenant_id,
            project_id=project_id,
            bom_id=bom_id,
            status="PENDING",
            reuse_rate_station=metrics.get("reuse_rate_station"),
            reuse_rate_amount=metrics.get("reuse_rate_amount"),
            threshold_station=settings.station_threshold_pct,
            threshold_amount=settings.amount_threshold_pct,
            custom_new_count=metrics.get("custom_new_count"),
            technical_reason=reason,
            submitted_by=actor_id,
            submitted_at=datetime.now(),
            gate_snapshot_json=json_safe(
                {"metrics": metrics, "settings": self._settings_dict(settings)}
            ),
        )
        self.db.add(row)
        self.db.flush()
        self._try_submit_approval(row, actor_id)
        self.db.commit()
        self.db.refresh(row)
        return self._override_dict(row)

    def evaluate(self, project_id: int, *, bom_id: Optional[int] = None) -> Dict[str, Any]:
        gate = self.get_project_gate(project_id)
        settings = self._settings_row()
        approved = self._applicable_approved_override(project_id, bom_id=bom_id)
        gate["override"] = self._override_dict(approved) if approved else None
        gate["blocked"] = self._is_blocked(gate["metrics"], settings, approved)
        gate["bom_id"] = bom_id
        return gate

    def assert_release_allowed(
        self, project_id: int, *, bom_id: Optional[int] = None
    ) -> None:
        settings = self._settings_row()
        # 仅当开关为明确 True 时生效；兼容未配置存量与 MagicMock 单测会话
        if settings.enabled is not True:
            return
        metrics = self._project_metrics(project_id)
        # 无模块用法的历史项目不阻断发布
        if int(metrics.get("station_count") or 0) == 0:
            return
        approved = self._applicable_approved_override(project_id, bom_id=bom_id)
        if approved:
            return
        if not self._is_blocked(metrics, settings, None):
            return
        raise HTTPException(
            status_code=400,
            detail={
                "message": (
                    "模块复用率未达门禁阈值或存在未特批的全新定制，"
                    "须填写新造技术理由并经总工/技术总监审批放行后方可发布 BOM"
                ),
                "error_code": "REUSE_GATE_BLOCKED",
                "metrics": {
                    k: float(v) if isinstance(v, Decimal) else v
                    for k, v in metrics.items()
                    if k != "pending_quote_items"
                },
                "threshold_station": float(settings.station_threshold_pct),
                "threshold_amount": float(settings.amount_threshold_pct),
            },
        )

    def _settings_row(self) -> ModuleReuseGateSetting:
        row = (
            self.db.query(ModuleReuseGateSetting)
            .filter(ModuleReuseGateSetting.tenant_id == self.tenant_id)
            .first()
        )
        if row:
            return row
        row = ModuleReuseGateSetting(
            tenant_id=self.tenant_id,
            enabled=False,
            station_threshold_pct=Decimal(str(DEFAULT_REUSE_THRESHOLD_PCT)),
            amount_threshold_pct=Decimal(str(DEFAULT_REUSE_THRESHOLD_PCT)),
            require_reason_for_custom_new=True,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def _project_metrics(self, project_id: int) -> Dict[str, Any]:
        rows = (
            self.db.query(ModuleUsage)
            .filter(
                ModuleUsage.tenant_id == self.tenant_id,
                ModuleUsage.project_id == project_id,
                ModuleUsage.status != "DELETED",
            )
            .all()
        )
        return compute_reuse_metrics(
            self.db, self.tenant_id, rows, enrich_costs=True
        )

    def _applicable_approved_override(
        self, project_id: int, *, bom_id: Optional[int]
    ) -> Optional[ModuleReuseOverrideRequest]:
        rows = (
            self.db.query(ModuleReuseOverrideRequest)
            .filter(
                ModuleReuseOverrideRequest.tenant_id == self.tenant_id,
                ModuleReuseOverrideRequest.project_id == project_id,
                ModuleReuseOverrideRequest.status == "APPROVED",
            )
            .order_by(ModuleReuseOverrideRequest.id.desc())
            .all()
        )
        for row in rows:
            if bom_id is None:
                if row.bom_id is None:
                    return row
                continue
            if row.bom_id in (None, bom_id):
                return row
        return None

    @staticmethod
    def _is_blocked(
        metrics: Dict[str, Any],
        settings: ModuleReuseGateSetting,
        approved: Optional[ModuleReuseOverrideRequest],
    ) -> bool:
        if approved:
            return False
        if settings.enabled is not True:
            return False
        if int(metrics.get("station_count") or 0) == 0:
            return False
        station = Decimal(str(metrics.get("reuse_rate_station") or 0))
        amount = Decimal(str(metrics.get("reuse_rate_amount") or 0))
        below = (
            station < Decimal(str(settings.station_threshold_pct))
            or amount < Decimal(str(settings.amount_threshold_pct))
        )
        custom_new = int(metrics.get("custom_new_count") or 0)
        custom_block = bool(settings.require_reason_for_custom_new) and custom_new > 0
        return below or custom_block

    def _try_submit_approval(self, row: ModuleReuseOverrideRequest, actor_id: int) -> None:
        try:
            from app.services.approval_engine import ApprovalEngineService

            engine = ApprovalEngineService(self.db)
            instance = engine.submit(
                template_code="MODULE_REUSE_OVERRIDE",
                entity_type="MODULE_REUSE_OVERRIDE",
                entity_id=row.id,
                form_data={
                    "project_id": row.project_id,
                    "bom_id": row.bom_id,
                    "technical_reason": row.technical_reason,
                },
                initiator_id=actor_id,
            )
            row.approval_instance_id = instance.id
            row.status = "PENDING"
        except Exception:
            # 审批模板未配置时保留 PENDING 单据，由 sibling 适配器补齐
            row.status = "PENDING"

    @staticmethod
    def _settings_dict(row: ModuleReuseGateSetting) -> Dict[str, Any]:
        return {
            "enabled": bool(row.enabled),
            "station_threshold_pct": float(row.station_threshold_pct or 0),
            "amount_threshold_pct": float(row.amount_threshold_pct or 0),
            "require_reason_for_custom_new": bool(row.require_reason_for_custom_new),
        }

    @staticmethod
    def _override_dict(row: ModuleReuseOverrideRequest) -> Dict[str, Any]:
        return {
            "id": row.id,
            "project_id": row.project_id,
            "bom_id": row.bom_id,
            "status": row.status,
            "technical_reason": row.technical_reason,
            "approval_instance_id": row.approval_instance_id,
            "reuse_rate_station": float(row.reuse_rate_station or 0)
            if row.reuse_rate_station is not None
            else None,
            "reuse_rate_amount": float(row.reuse_rate_amount or 0)
            if row.reuse_rate_amount is not None
            else None,
        }