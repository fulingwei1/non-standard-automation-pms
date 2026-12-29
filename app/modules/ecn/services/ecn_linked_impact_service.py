# -*- coding: utf-8 -*-
"""
ECN 成本 / 交期 / 呆滞料联动影响评估引擎
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.impact import EcnAffectedMaterial
from app.models.ecn.linked_impact import (
    CHANGE_ORIGIN_CUSTOMER,
    EcnCustomerVisa,
    EcnLinkedImpactAssessment,
)
from app.models.material import Material
from app.models.project.core import Project
from app.models.project.financial import ProjectMilestone
from app.modules.ecn.services import linked_impact_visa as visa_ops
from app.modules.ecn.services.linked_impact_builders import (
    build_milestone_impacts,
    build_obsolete_items,
)
from app.modules.ecn.services.linked_impact_calc import (
    CHANGE_ORIGIN_LABELS,
    DEFAULT_COST_THRESHOLD,
    DEFAULT_HOURLY_RATE,
    DEFAULT_SCHEDULE_THRESHOLD_DAYS,
    calculate_margin_impact_pct,
    calculate_material_cost_deltas,
    evaluate_escalation,
    to_decimal,
    to_float,
)


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    for model in (EcnLinkedImpactAssessment, EcnCustomerVisa):
        model.__table__.create(bind=bind, checkfirst=True)


class EcnLinkedImpactService:
    """联动影响评估服务"""

    def __init__(self, db: Session):
        self.db = db

    def _get_ecn(self, ecn_id: int) -> Ecn:
        ecn = self.db.query(Ecn).filter(Ecn.id == ecn_id).first()
        if not ecn:
            raise ValueError(f"ECN {ecn_id} 不存在")
        return ecn

    def assess(
        self,
        ecn_id: int,
        *,
        user_id: Optional[int] = None,
        change_origin: Optional[str] = None,
        responsibility_party: Optional[str] = None,
        claimable_to_customer: Optional[bool] = None,
        rework_hours: Optional[float] = None,
        rework_hourly_rate: Optional[float] = None,
        schedule_impact_days: Optional[int] = None,
        cost_threshold: Optional[float] = None,
        schedule_threshold_days: Optional[int] = None,
        persist: bool = True,
    ) -> Dict[str, Any]:
        """一键触发联动影响测算并（默认）持久化评估快照。"""
        _ensure_tables(self.db)
        ecn = self._get_ecn(ecn_id)
        project = None
        if ecn.project_id:
            project = self.db.query(Project).filter(Project.id == ecn.project_id).first()

        origin = change_origin or (
            CHANGE_ORIGIN_CUSTOMER
            if (ecn.source_type or "").upper() in ("CUSTOMER", "CUSTOMER_REQUIREMENT")
            else "DESIGN_OPTIMIZATION"
        )
        claimable = (
            bool(claimable_to_customer)
            if claimable_to_customer is not None
            else origin == CHANGE_ORIGIN_CUSTOMER
        )
        responsibility = responsibility_party or (
            "CUSTOMER" if claimable else "INTERNAL_DESIGN"
        )

        materials = (
            self.db.query(EcnAffectedMaterial)
            .filter(EcnAffectedMaterial.ecn_id == ecn_id)
            .all()
        )
        price_lookup: Dict[int, Decimal] = {}
        material_ids = [m.material_id for m in materials if m.material_id]
        if material_ids:
            for mat in self.db.query(Material).filter(Material.id.in_(material_ids)).all():
                price_lookup[mat.id] = to_decimal(mat.last_price or 0) or to_decimal(
                    mat.standard_price or 0
                )

        deltas = calculate_material_cost_deltas(materials, price_lookup)
        added, deducted = deltas["added"], deltas["deducted"]
        hours = to_decimal(rework_hours if rework_hours is not None else 0)
        rate = to_decimal(
            rework_hourly_rate if rework_hourly_rate is not None else DEFAULT_HOURLY_RATE
        )
        rework_cost = (hours * rate).quantize(Decimal("0.01"))
        obsolete_items, obsolete_cost = build_obsolete_items(
            self.db,
            materials,
            project_id=ecn.project_id,
            claimable_to_customer=claimable,
        )
        net = (added - deducted + rework_cost + obsolete_cost).quantize(Decimal("0.01"))
        contract_amount = to_decimal(getattr(project, "contract_amount", 0) if project else 0)
        budget_amount = to_decimal(getattr(project, "budget_amount", 0) if project else 0)
        margin_pct = calculate_margin_impact_pct(net, contract_amount, budget_amount)
        delay_days = (
            int(schedule_impact_days)
            if schedule_impact_days is not None
            else int(ecn.schedule_impact_days or 0)
        )
        milestone_impacts, critical = build_milestone_impacts(
            self.db, ecn.project_id, delay_days
        )
        # F05: 交期影响补齐预计新交付日与合同延期预警
        estimated_new_delivery_date = None
        if project and getattr(project, "planned_end_date", None) and delay_days:
            from datetime import timedelta

            estimated_new_delivery_date = (
                project.planned_end_date + timedelta(days=delay_days)
            ).isoformat()
        elif project and getattr(project, "planned_end_date", None):
            estimated_new_delivery_date = project.planned_end_date.isoformat()
        cost_th = to_decimal(
            cost_threshold if cost_threshold is not None else DEFAULT_COST_THRESHOLD
        )
        sched_th = int(
            schedule_threshold_days
            if schedule_threshold_days is not None
            else DEFAULT_SCHEDULE_THRESHOLD_DAYS
        )
        requires_escalation, reasons = evaluate_escalation(
            net_cost_change=net,
            schedule_impact_days=delay_days,
            cost_threshold=cost_th,
            schedule_threshold_days=sched_th,
            claimable_to_customer=claimable,
            has_signed_visa=visa_ops.has_signed_visa(self.db, ecn_id),
        )
        contract_delay_warning = bool(
            delay_days > 0 and (critical or delay_days >= sched_th)
        )
        critical_path_days = delay_days if critical else 0
        # 规范化责任归属到 F05 四类
        from app.modules.ecn.services.variation_order_service import (
            _normalize_responsibility,
        )

        responsibility = _normalize_responsibility(responsibility, claimable=claimable)
        summary = (
            f"变更来源[{CHANGE_ORIGIN_LABELS.get(origin, origin)}]；"
            f"净成本变化 ¥{to_float(net):.2f}（新增¥{to_float(added):.2f}/"
            f"扣减¥{to_float(deducted):.2f}/返工¥{to_float(rework_cost):.2f}/"
            f"呆滞¥{to_float(obsolete_cost):.2f}）；"
            f"毛利率影响 {to_float(margin_pct):.4f} 百分点；"
            f"交期影响 {delay_days} 天；呆滞料 {len(obsolete_items)} 项"
            + ("；需升级审批" if requires_escalation else "")
        )
        report = {
            "cost": {
                "added_material_cost": to_float(added),
                "deducted_material_cost": to_float(deducted),
                "rework_hours": to_float(hours),
                "rework_hourly_rate": to_float(rate),
                "rework_cost": to_float(rework_cost),
                "obsolete_cost": to_float(obsolete_cost),
                "net_cost_change": to_float(net),
                "margin_impact_pct": to_float(margin_pct),
            },
            "schedule": {
                "schedule_impact_days": delay_days,
                "critical_path_affected": critical,
                "critical_path_days": critical_path_days,
                "affected_milestones": milestone_impacts,
                "estimated_new_delivery_date": estimated_new_delivery_date,
                "contract_delay_warning": contract_delay_warning,
            },
            "obsolete": {
                "item_count": len(obsolete_items),
                "total_cost": to_float(obsolete_cost),
                "items": obsolete_items,
            },
            "escalation": {
                "requires_escalation": requires_escalation,
                "reasons": reasons,
                "cost_threshold": to_float(cost_th),
                "schedule_threshold_days": sched_th,
            },
            "meta": {
                "change_origin": origin,
                "change_origin_label": CHANGE_ORIGIN_LABELS.get(origin, origin),
                "responsibility_party": responsibility,
                "claimable_to_customer": claimable,
            },
        }

        ecn.cost_impact = net
        ecn.schedule_impact_days = delay_days
        if claimable and not ecn.source_type:
            ecn.source_type = "CUSTOMER"

        payload = {
            "ecn_id": ecn_id,
            "project_id": ecn.project_id,
            "change_origin": origin,
            "responsibility_party": responsibility,
            "claimable_to_customer": claimable,
            "added_material_cost": added,
            "deducted_material_cost": deducted,
            "rework_hours": hours,
            "rework_hourly_rate": rate,
            "rework_cost": rework_cost,
            "obsolete_cost": obsolete_cost,
            "net_cost_change": net,
            "margin_impact_pct": margin_pct,
            "project_contract_amount": contract_amount or None,
            "project_budget_amount": budget_amount or None,
            "schedule_impact_days": delay_days,
            "critical_path_affected": critical,
            "affected_milestones": milestone_impacts,
            "obsolete_items": obsolete_items,
            "obsolete_item_count": len(obsolete_items),
            "requires_escalation": requires_escalation,
            "escalation_reasons": reasons,
            "cost_threshold": cost_th,
            "schedule_threshold_days": sched_th,
            "cost_breakdown": report["cost"],
            "impact_summary": summary,
            "full_report": report,
            "status": "ESCALATED" if requires_escalation else "ASSESSED",
            "assessed_by": user_id,
            "assessed_at": datetime.now(timezone.utc).replace(tzinfo=None),
        }

        assessment_id = None
        if persist:
            row = EcnLinkedImpactAssessment(**payload)
            self.db.add(row)
            self.db.commit()
            self.db.refresh(row)
            assessment_id = row.id
        else:
            self.db.flush()

        return {
            "assessment_id": assessment_id,
            "ecn_id": ecn_id,
            "project_id": ecn.project_id,
            "status": payload["status"],
            "impact_summary": summary,
            "requires_escalation": requires_escalation,
            "escalation_reasons": reasons,
            "claimable_to_customer": claimable,
            "change_origin": origin,
            "change_origin_label": CHANGE_ORIGIN_LABELS.get(origin, origin),
            "responsibility_party": responsibility,
            "cost": report["cost"],
            "schedule": report["schedule"],
            "obsolete": report["obsolete"],
            "assessed_at": payload["assessed_at"].isoformat() + "Z",
        }

    def get_latest_assessment(self, ecn_id: int) -> Optional[Dict[str, Any]]:
        _ensure_tables(self.db)
        self._get_ecn(ecn_id)
        row = (
            self.db.query(EcnLinkedImpactAssessment)
            .filter(EcnLinkedImpactAssessment.ecn_id == ecn_id)
            .order_by(EcnLinkedImpactAssessment.id.desc())
            .first()
        )
        return self._serialize_assessment(row) if row else None

    def _serialize_assessment(self, row: EcnLinkedImpactAssessment) -> Dict[str, Any]:
        return {
            "assessment_id": row.id,
            "ecn_id": row.ecn_id,
            "project_id": row.project_id,
            "status": row.status,
            "impact_summary": row.impact_summary,
            "requires_escalation": bool(row.requires_escalation),
            "escalation_reasons": row.escalation_reasons or [],
            "claimable_to_customer": bool(row.claimable_to_customer),
            "change_origin": row.change_origin,
            "change_origin_label": CHANGE_ORIGIN_LABELS.get(
                row.change_origin or "", row.change_origin
            ),
            "responsibility_party": row.responsibility_party,
            "milestones_synced": bool(row.milestones_synced),
            "milestone_sync_detail": row.milestone_sync_detail,
            "cost": {
                "added_material_cost": to_float(row.added_material_cost),
                "deducted_material_cost": to_float(row.deducted_material_cost),
                "rework_hours": to_float(row.rework_hours),
                "rework_hourly_rate": to_float(row.rework_hourly_rate),
                "rework_cost": to_float(row.rework_cost),
                "obsolete_cost": to_float(row.obsolete_cost),
                "net_cost_change": to_float(row.net_cost_change),
                "margin_impact_pct": to_float(row.margin_impact_pct),
            },
            "schedule": {
                "schedule_impact_days": row.schedule_impact_days or 0,
                "critical_path_affected": bool(row.critical_path_affected),
                "critical_path_days": (row.full_report or {})
                .get("schedule", {})
                .get("critical_path_days", row.schedule_impact_days or 0)
                if isinstance(row.full_report, dict)
                else (row.schedule_impact_days or 0 if row.critical_path_affected else 0),
                "affected_milestones": row.affected_milestones or [],
                "estimated_new_delivery_date": (row.full_report or {})
                .get("schedule", {})
                .get("estimated_new_delivery_date")
                if isinstance(row.full_report, dict)
                else None,
                "contract_delay_warning": bool(
                    (row.full_report or {}).get("schedule", {}).get("contract_delay_warning")
                )
                if isinstance(row.full_report, dict)
                else False,
            },
            "obsolete": {
                "item_count": row.obsolete_item_count or 0,
                "total_cost": to_float(row.obsolete_cost),
                "items": row.obsolete_items or [],
            },
            "assessed_at": row.assessed_at.isoformat() + "Z" if row.assessed_at else None,
            "assessed_by": row.assessed_by,
        }

    def sync_milestones(
        self,
        ecn_id: int,
        *,
        user_id: Optional[int] = None,
        assessment_id: Optional[int] = None,
        apply: bool = True,
    ) -> Dict[str, Any]:
        """审批通过后同步更新关联里程碑计划并留痕。"""
        _ensure_tables(self.db)
        ecn = self._get_ecn(ecn_id)
        if (ecn.status or "").upper() not in (
            "APPROVED",
            "READY_TO_EXECUTE",
            "IN_PROGRESS",
            "EXECUTING",
            "IMPLEMENTED",
        ):
            raise ValueError("仅审批通过后的 ECN 可同步里程碑计划")

        query = self.db.query(EcnLinkedImpactAssessment).filter(
            EcnLinkedImpactAssessment.ecn_id == ecn_id
        )
        if assessment_id:
            query = query.filter(EcnLinkedImpactAssessment.id == assessment_id)
        row = query.order_by(EcnLinkedImpactAssessment.id.desc()).first()
        if not row:
            raise ValueError("请先执行联动影响评估")

        impacts = list(row.affected_milestones or [])
        if not impacts:
            return {
                "ecn_id": ecn_id,
                "assessment_id": row.id,
                "updated_count": 0,
                "message": "无待同步里程碑",
                "details": [],
            }

        details: List[Dict[str, Any]] = []
        updated = 0
        for item in impacts:
            ms_id = item.get("milestone_id")
            new_date_str = item.get("new_date")
            if not ms_id or not new_date_str:
                continue
            ms = (
                self.db.query(ProjectMilestone)
                .filter(
                    ProjectMilestone.id == ms_id,
                    ProjectMilestone.project_id == ecn.project_id,
                )
                .first()
            )
            if not ms:
                continue
            old_date = ms.planned_date.isoformat() if ms.planned_date else None
            if apply:
                ms.planned_date = date.fromisoformat(new_date_str)
                updated += 1
            details.append(
                {
                    "milestone_id": ms.id,
                    "milestone_name": ms.milestone_name,
                    "old_date": old_date,
                    "new_date": new_date_str,
                    "applied": apply,
                    "synced_by": user_id,
                    "synced_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                }
            )

        if apply:
            row.milestones_synced = True
            row.milestone_sync_detail = details
            row.status = "SYNCED"
            self.db.commit()

        return {
            "ecn_id": ecn_id,
            "assessment_id": row.id,
            "updated_count": updated,
            "details": details,
        }

    def export_assessment_report(self, ecn_id: int) -> Dict[str, Any]:
        """导出变更影响评估单（结构化 JSON，前端可转 CSV）。"""
        data = self.get_latest_assessment(ecn_id)
        if not data:
            data = self.assess(ecn_id, persist=True)
        ecn = self._get_ecn(ecn_id)
        return {
            "report_title": "ECN变更影响评估单",
            "ecn_no": ecn.ecn_no,
            "ecn_title": ecn.ecn_title,
            "ecn_status": ecn.status,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "assessment": data,
            "customer_visas": self.list_customer_visas(ecn_id),
        }

    def create_customer_visa(self, ecn_id: int, **kwargs: Any) -> Dict[str, Any]:
        _ensure_tables(self.db)
        return visa_ops.create_customer_visa(self.db, self._get_ecn(ecn_id), **kwargs)

    def update_customer_visa(self, visa_id: int, **kwargs: Any) -> Dict[str, Any]:
        _ensure_tables(self.db)
        return visa_ops.update_customer_visa(self.db, visa_id, **kwargs)

    def list_customer_visas(self, ecn_id: int) -> List[Dict[str, Any]]:
        _ensure_tables(self.db)
        self._get_ecn(ecn_id)
        return visa_ops.list_customer_visas(self.db, ecn_id)
