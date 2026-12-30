# -*- coding: utf-8 -*-
"""定稿技术协议验收指标回写到项目验收基线（FAT/SAT 点检模板）。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.presale.models.document_suite import PresaleTechnicalAgreement
from app.modules.presale.services.document_suite.serializers import (
    serialize_technical_agreement,
)


METRIC_ITEMS = (
    ("cycle_time_sec", "节拍 CT", "SOFTWARE_CT_OEE"),
    ("yield_pct", "良率 Yield", "SOFTWARE_CT_OEE"),
    ("oee_pct", "稼动率 OEE", "SOFTWARE_CT_OEE"),
    ("cpk", "过程能力 CPK", "MECHANICAL_PRECISION"),
    ("trial_hours", "连续试产时长", "BURN_IN_STABILITY"),
    ("trial_pieces", "连续试产件数", "BURN_IN_STABILITY"),
)


def _require_tenant(user) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "当前用户未关联租户")
    return int(user.tenant_id)


def _metric_item_payloads(metrics: Dict[str, Any], checklist_type: str) -> List[Dict[str, Any]]:
    items = []
    for idx, (key, label, group) in enumerate(METRIC_ITEMS, start=1):
        value = metrics.get(key)
        criteria = f"{label} 目标值={value}" if value is not None else f"{label} 按技术协议约定"
        items.append(
            {
                "item_code": f"{checklist_type}_{key.upper()}",
                "item_name": label,
                "item_group": group,
                "sort_order": idx,
                "is_blocker": True,
                "acceptance_criteria": criteria,
                "standard_value": str(value) if value is not None else None,
            }
        )
    return items


def sync_acceptance_baseline(
    db: Session,
    user,
    agreement_id: int,
    *,
    project_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    将定稿技术协议中的 FAT/SAT 关键验收指标同步为租户点检模板基线。

    不破坏既有验收门禁：仅新增/更新模板与条目，不直接改写进行中的点检运行。
    """
    tenant_id = _require_tenant(user)
    row = (
        db.query(PresaleTechnicalAgreement)
        .filter(
            PresaleTechnicalAgreement.id == agreement_id,
            PresaleTechnicalAgreement.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(404, "技术协议不存在")
    if row.status != "FINALIZED":
        raise HTTPException(400, "仅定稿技术协议可回写验收基线")

    metrics = (row.content or {}).get("acceptance_metrics") or {}
    refs: Dict[str, Any] = {"templates": [], "project_id": project_id}

    try:
        from app.schemas.fat_sat_checklist import TemplateCreate, TemplateItemCreate
        from app.services.fat_sat_checklist.template_service import FatSatTemplateService

        service = FatSatTemplateService(db, tenant_id)
        for checklist_type in ("FAT", "SAT"):
            code = f"TA-{row.id}-{checklist_type}-V{row.version_no}"
            name = f"技术协议验收基线-{checklist_type}-V{row.version_no}"
            items = [
                TemplateItemCreate(**payload)
                for payload in _metric_item_payloads(metrics, checklist_type)
            ]
            existing = None
            try:
                # list then match by code
                rows, _ = service.list_templates(
                    checklist_type=checklist_type, keyword=code, active_only=False, limit=50
                )
                for t in rows:
                    if t.template_code == code:
                        existing = t
                        break
            except Exception:
                existing = None

            if existing:
                refs["templates"].append(
                    {
                        "id": existing.id,
                        "template_code": existing.template_code,
                        "checklist_type": checklist_type,
                        "action": "exists",
                    }
                )
                continue

            created = service.create_template(
                TemplateCreate(
                    template_code=code,
                    template_name=name,
                    checklist_type=checklist_type,
                    equipment_type="FROM_TECHNICAL_AGREEMENT",
                    version=str(row.version_no),
                    description=f"Synced from technical agreement {row.id}",
                    items=items,
                ),
                created_by=user.id,
            )
            refs["templates"].append(
                {
                    "id": created.id,
                    "template_code": created.template_code,
                    "checklist_type": checklist_type,
                    "action": "created",
                }
            )
    except Exception as exc:
        # 兼容未安装 fat_sat 表的环境：仍记录基线快照到协议本身
        refs["fallback"] = True
        refs["error"] = str(exc)
        refs["metrics"] = metrics

    row.acceptance_synced_at = datetime.utcnow()
    row.acceptance_sync_ref = refs
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "agreement": serialize_technical_agreement(row),
        "sync_ref": refs,
    }
