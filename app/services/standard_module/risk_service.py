# -*- coding: utf-8 -*-
"""规则化风险提示：已审核高风险工况 + 累计返工/报废成本 + 修复版本建议。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.standard_module import (
    AiModuleVersion,
    ModuleCostAllocation,
    ModuleIssueLink,
)

HIGH_SEVERITIES = {"high", "critical", "HIGH", "CRITICAL", "H", "S1", "S2"}


class ModuleRiskService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def get_version_risks(self, version_id: int) -> Dict[str, Any]:
        version = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not version:
            raise HTTPException(status_code=404, detail="模块版本不存在")

        links = (
            self.db.query(ModuleIssueLink)
            .filter(
                ModuleIssueLink.tenant_id == self.tenant_id,
                ModuleIssueLink.module_version_id == version_id,
                ModuleIssueLink.status == "VERIFIED",
            )
            .order_by(ModuleIssueLink.id.desc())
            .all()
        )

        high_risks: List[Dict[str, Any]] = []
        total_rework = Decimal("0")
        fix_suggestions: List[Dict[str, Any]] = []

        for link in links:
            is_high = (link.severity or "") in HIGH_SEVERITIES
            allocs = (
                self.db.query(ModuleCostAllocation)
                .filter(
                    ModuleCostAllocation.tenant_id == self.tenant_id,
                    ModuleCostAllocation.issue_link_id == link.id,
                )
                .all()
            )
            cost_sum = sum(
                (Decimal(str(a.amount or 0)) for a in allocs), Decimal("0")
            )
            total_rework += cost_sum

            item = {
                "link_id": link.id,
                "source_type": link.source_type,
                "source_id": link.source_id,
                "severity": link.severity,
                "cause_code": link.cause_code,
                "symptom": link.symptom,
                "prevention": link.prevention,
                "conditions": link.conditions_json,
                "rework_cost": float(cost_sum),
                "fixed_in_version_id": link.fixed_in_version_id,
                "pitfall_id": link.pitfall_id,
            }
            if is_high:
                high_risks.append(item)
            if link.fixed_in_version_id:
                fix_suggestions.append(
                    {
                        "from_link_id": link.id,
                        "recommended_version_id": link.fixed_in_version_id,
                        "reason": link.prevention or "已在后续版本修复",
                    }
                )

        # 若当前版本已淘汰，提示替代模块
        replacement = None
        from app.models.standard_module import AiStandardModule

        mod = (
            self.db.query(AiStandardModule)
            .filter(
                AiStandardModule.id == version.module_id,
                AiStandardModule.tenant_id == self.tenant_id,
            )
            .first()
        )
        if mod and version.status == "DEPRECATED" and mod.replacement_module_id:
            replacement = {
                "replacement_module_id": mod.replacement_module_id,
                "message": "当前版本已淘汰，禁止新选；请改用替代模块",
            }

        return {
            "version_id": version_id,
            "module_id": version.module_id,
            "version_status": version.status,
            "high_risk_conditions": high_risks,
            "cumulative_rework_scrap_cost": float(total_rework),
            "fix_version_suggestions": fix_suggestions,
            "replacement": replacement,
        }
