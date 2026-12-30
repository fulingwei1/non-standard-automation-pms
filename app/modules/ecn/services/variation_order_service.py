# -*- coding: utf-8 -*-
"""ECN 客户追加费用单（VO）服务。"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.linked_impact import EcnLinkedImpactAssessment
from app.models.ecn_variation_order import (
    CUSTOMER_SIDE_RESPONSIBILITIES,
    RESP_CUSTOMER_REQUEST,
    VO_CUSTOMER_REJECTED_ABSORBED,
    VO_CUSTOMER_SIGNED,
    VO_DRAFT,
    VO_TRANSITIONS,
    EcnVariationOrder,
    EcnVoAuditLog,
)
from app.models.project.core import Project
from app.models.sales.contracts import Contract, ContractAmendment
from app.modules.ecn.services.linked_impact_calc import (
    calculate_margin_impact_pct,
    to_decimal,
    to_float,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ensure_tables(db: Session) -> None:
    bind = db.get_bind()
    for model in (EcnVariationOrder, EcnVoAuditLog):
        model.__table__.create(bind=bind, checkfirst=True)


def _normalize_responsibility(value: Optional[str], claimable: bool = False) -> str:
    raw = (value or "").upper()
    mapping = {
        "CUSTOMER": RESP_CUSTOMER_REQUEST,
        "CUSTOMER_REQUIREMENT": RESP_CUSTOMER_REQUEST,
        "CUSTOMER_REQUEST": RESP_CUSTOMER_REQUEST,
        "INTERNAL_DESIGN": "DESIGN_ERROR",
        "DESIGN_ERROR": "DESIGN_ERROR",
        "DESIGN_OPTIMIZATION": "DESIGN_ERROR",
        "SUPPLIER": "SUPPLIER_CHANGE",
        "SUPPLIER_CHANGE": "SUPPLIER_CHANGE",
        "MATERIAL_SUBSTITUTION": "SUPPLIER_CHANGE",
        "SITE_CONDITION": "SITE_CONDITION",
        "FIELD_REWORK": "SITE_CONDITION",
        "INTERNAL_PROCESS": "DESIGN_ERROR",
        "SHARED": "DESIGN_ERROR",
    }
    if raw in mapping:
        return mapping[raw]
    if claimable:
        return RESP_CUSTOMER_REQUEST
    return raw or "DESIGN_ERROR"


def _is_customer_side(responsibility: Optional[str], claimable: bool = False) -> bool:
    norm = _normalize_responsibility(responsibility, claimable=claimable)
    return norm in CUSTOMER_SIDE_RESPONSIBILITIES or claimable


class VariationOrderService:
    """VO 闭环：生成 → 审批流转 → 客户签字回写合同。"""

    def __init__(self, db: Session):
        self.db = db

    def _get_ecn(self, ecn_id: int) -> Ecn:
        ecn = self.db.query(Ecn).filter(Ecn.id == ecn_id).first()
        if not ecn:
            raise ValueError(f"ECN {ecn_id} 不存在")
        return ecn

    def create_vo_from_assessment(
        self,
        ecn_id: int,
        *,
        user_id: Optional[int] = None,
        assessment_id: Optional[int] = None,
        responsibility: Optional[str] = None,
        customer_contact: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        """客户原因且成本增额 > 0 时一键生成 VO。"""
        _ensure_tables(self.db)
        ecn = self._get_ecn(ecn_id)

        q = self.db.query(EcnLinkedImpactAssessment).filter(
            EcnLinkedImpactAssessment.ecn_id == ecn_id
        )
        if assessment_id:
            q = q.filter(EcnLinkedImpactAssessment.id == assessment_id)
        assessment = q.order_by(EcnLinkedImpactAssessment.id.desc()).first()
        if not assessment:
            raise ValueError("请先执行联动影响评估后再生成 VO")

        claimable = bool(assessment.claimable_to_customer)
        resp = _normalize_responsibility(
            responsibility or assessment.responsibility_party,
            claimable=claimable,
        )
        if not _is_customer_side(resp, claimable=claimable):
            raise ValueError("仅客户原因变更可生成客户追加费用单（VO）")

        net = to_decimal(assessment.net_cost_change)
        if net <= 0:
            raise ValueError("成本增额须大于 0 才能生成 VO")

        material = (
            to_decimal(assessment.added_material_cost)
            - to_decimal(assessment.deducted_material_cost)
        ).quantize(Decimal("0.01"))
        labor = to_decimal(assessment.rework_cost)
        obsolete = to_decimal(assessment.obsolete_cost)
        suggested = (material + labor + obsolete).quantize(Decimal("0.01"))
        if suggested <= 0:
            suggested = net

        delay_days = int(assessment.schedule_impact_days or 0)
        critical = bool(assessment.critical_path_affected)
        report = assessment.full_report or {}
        schedule_extra = (report.get("schedule") or {}) if isinstance(report, dict) else {}

        estimated = schedule_extra.get("estimated_new_delivery_date")
        estimated_date = None
        if estimated:
            estimated_date = date.fromisoformat(str(estimated)[:10])
        else:
            project = (
                self.db.query(Project).filter(Project.id == ecn.project_id).first()
                if ecn.project_id
                else None
            )
            if project and project.planned_end_date and delay_days:
                estimated_date = project.planned_end_date + timedelta(days=delay_days)

        contract_delay_warning = bool(
            schedule_extra.get("contract_delay_warning")
            or (delay_days > 0 and critical)
        )

        contract = None
        if ecn.project_id:
            contract = (
                self.db.query(Contract)
                .filter(Contract.project_id == ecn.project_id)
                .order_by(Contract.id.desc())
                .first()
            )

        vo = EcnVariationOrder(
            tenant_id=getattr(ecn, "tenant_id", None),
            ecn_id=ecn.id,
            assessment_id=assessment.id,
            project_id=ecn.project_id,
            contract_id=contract.id if contract else None,
            vo_no=f"VO-{ecn.ecn_no}-{_utc_now().strftime('%Y%m%d%H%M%S')}",
            status=VO_DRAFT,
            responsibility=resp,
            material_delta_amount=material,
            labor_delta_amount=labor,
            obsolete_loss_amount=obsolete,
            suggested_vo_amount=suggested,
            schedule_delay_days=delay_days,
            critical_path_days=delay_days if critical else 0,
            estimated_new_delivery_date=estimated_date,
            contract_delay_warning=contract_delay_warning,
            customer_contact=customer_contact,
            created_by=user_id,
            remark=remark,
        )
        self.db.add(vo)
        self.db.flush()
        self._append_audit(
            vo,
            action="CREATE",
            from_status=None,
            to_status=VO_DRAFT,
            actor_id=user_id,
            detail={"suggested_vo_amount": float(suggested), "responsibility": resp},
        )
        self.db.commit()
        self.db.refresh(vo)
        return self.serialize_vo(vo)

    def transition_vo(
        self,
        vo_id: int,
        *,
        to_status: str,
        user_id: Optional[int] = None,
        remark: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        customer_contact: Optional[str] = None,
    ) -> Dict[str, Any]:
        _ensure_tables(self.db)
        vo = self.db.query(EcnVariationOrder).filter(EcnVariationOrder.id == vo_id).first()
        if not vo:
            raise ValueError(f"VO {vo_id} 不存在")

        target = (to_status or "").upper()
        allowed = VO_TRANSITIONS.get(vo.status or VO_DRAFT, set())
        if target not in allowed:
            raise ValueError(f"不允许从 {vo.status} 流转到 {target}")

        from_status = vo.status
        if target == VO_CUSTOMER_SIGNED:
            self._apply_contract_writeback(vo, user_id=user_id)
            vo.customer_signed_at = _utc_now()
            if customer_contact:
                vo.customer_contact = customer_contact
        elif target == VO_CUSTOMER_REJECTED_ABSORBED:
            vo.rejection_reason = rejection_reason or vo.rejection_reason
            if customer_contact:
                vo.customer_contact = customer_contact

        vo.status = target
        if remark:
            vo.remark = remark
        self.db.add(vo)
        self._append_audit(
            vo,
            action="TRANSITION",
            from_status=from_status,
            to_status=target,
            actor_id=user_id,
            detail={
                "remark": remark,
                "rejection_reason": rejection_reason,
                "contract_amendment_id": vo.contract_amendment_id,
            },
        )
        self.db.commit()
        self.db.refresh(vo)
        return self.serialize_vo(vo)

    def _apply_contract_writeback(
        self, vo: EcnVariationOrder, *, user_id: Optional[int] = None
    ) -> None:
        """客户签字后回写合同增补金额与项目毛利基线。"""
        amount = to_decimal(vo.suggested_vo_amount)
        if amount <= 0:
            return

        project = None
        if vo.project_id:
            project = self.db.query(Project).filter(Project.id == vo.project_id).first()

        contract = None
        if vo.contract_id:
            contract = self.db.query(Contract).filter(Contract.id == vo.contract_id).first()
        if contract is None and vo.project_id:
            contract = (
                self.db.query(Contract)
                .filter(Contract.project_id == vo.project_id)
                .order_by(Contract.id.desc())
                .first()
            )

        contract_before = to_decimal(
            contract.total_amount if contract else getattr(project, "contract_amount", 0)
        )
        budget = to_decimal(getattr(project, "budget_amount", 0) if project else 0)
        margin_before = calculate_margin_impact_pct(Decimal("0"), contract_before, budget)

        # 毛利基线：用 (合同-预算)/合同 * 100 近似；无预算则记 0
        def _margin_baseline(contract_amt: Decimal, budget_amt: Decimal) -> Decimal:
            if contract_amt <= 0:
                return Decimal("0")
            return ((contract_amt - budget_amt) / contract_amt * Decimal("100")).quantize(
                Decimal("0.0001")
            )

        baseline_before = _margin_baseline(contract_before, budget)
        contract_after = (contract_before + amount).quantize(Decimal("0.01"))
        baseline_after = _margin_baseline(contract_after, budget)

        amendment_id = None
        if contract:
            amendment = ContractAmendment(
                tenant_id=vo.tenant_id or getattr(contract, "tenant_id", None),
                contract_id=contract.id,
                amendment_no=f"AMD-{vo.vo_no}",
                amendment_type="AMOUNT",
                title=f"ECN VO 客户追加费用 {vo.vo_no}",
                description=(
                    f"ECN#{vo.ecn_id} 客户签字确认追加费用 "
                    f"¥{to_float(amount):.2f}；交期顺延 {vo.schedule_delay_days or 0} 天"
                ),
                reason=f"VO责任归属={vo.responsibility}",
                old_value=json.dumps({"total_amount": float(contract_before)}),
                new_value=json.dumps({"total_amount": float(contract_after)}),
                amount_change=amount,
                schedule_impact=f"{vo.schedule_delay_days or 0} days",
                requestor_id=user_id or vo.created_by or 1,
                request_date=date.today(),
                status="APPROVED",
                approver_id=user_id,
                approval_date=date.today(),
                approval_comment="VO客户签字自动回写",
            )
            self.db.add(amendment)
            self.db.flush()
            amendment_id = amendment.id
            contract.total_amount = contract_after
            if getattr(contract, "amount_with_tax", None) is not None:
                contract.amount_with_tax = contract_after
            vo.contract_id = contract.id
            vo.contract_amendment_id = amendment_id
            self.db.add(contract)

        if project:
            project.contract_amount = contract_after
            if vo.estimated_new_delivery_date and vo.schedule_delay_days:
                # 若项目计划结束日存在且 VO 含顺延，对齐计划结束日
                if project.planned_end_date:
                    project.planned_end_date = vo.estimated_new_delivery_date
            self.db.add(project)

        vo.contract_amount_before = contract_before
        vo.contract_amount_after = contract_after
        vo.margin_baseline_before = baseline_before
        vo.margin_baseline_after = baseline_after
        # margin_before unused except for clarity in audit
        _ = margin_before

    def list_vos(self, ecn_id: int) -> List[Dict[str, Any]]:
        _ensure_tables(self.db)
        self._get_ecn(ecn_id)
        rows = (
            self.db.query(EcnVariationOrder)
            .filter(EcnVariationOrder.ecn_id == ecn_id)
            .order_by(EcnVariationOrder.id.desc())
            .all()
        )
        return [self.serialize_vo(r) for r in rows]

    def get_vo(self, vo_id: int) -> Dict[str, Any]:
        _ensure_tables(self.db)
        vo = self.db.query(EcnVariationOrder).filter(EcnVariationOrder.id == vo_id).first()
        if not vo:
            raise ValueError(f"VO {vo_id} 不存在")
        return self.serialize_vo(vo)

    def list_audit_logs(self, vo_id: int) -> List[Dict[str, Any]]:
        _ensure_tables(self.db)
        vo = self.db.query(EcnVariationOrder).filter(EcnVariationOrder.id == vo_id).first()
        if not vo:
            raise ValueError(f"VO {vo_id} 不存在")
        logs = (
            self.db.query(EcnVoAuditLog)
            .filter(EcnVoAuditLog.vo_id == vo_id)
            .order_by(EcnVoAuditLog.id.asc())
            .all()
        )
        return [
            {
                "id": log.id,
                "vo_id": log.vo_id,
                "action": log.action,
                "from_status": log.from_status,
                "to_status": log.to_status,
                "actor_id": log.actor_id,
                "detail": log.detail,
                "created_at": log.created_at.isoformat() + "Z" if log.created_at else None,
            }
            for log in logs
        ]

    def _append_audit(
        self,
        vo: EcnVariationOrder,
        *,
        action: str,
        from_status: Optional[str],
        to_status: Optional[str],
        actor_id: Optional[int],
        detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        log = EcnVoAuditLog(
            vo_id=vo.id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            actor_id=actor_id,
            detail=json.dumps(detail or {}, ensure_ascii=False),
            created_at=_utc_now(),
        )
        self.db.add(log)

    @staticmethod
    def serialize_vo(vo: EcnVariationOrder) -> Dict[str, Any]:
        return {
            "id": vo.id,
            "ecn_id": vo.ecn_id,
            "assessment_id": vo.assessment_id,
            "project_id": vo.project_id,
            "contract_id": vo.contract_id,
            "source_type": getattr(vo, "source_type", None) or "ECN",
            "source_ref_id": getattr(vo, "source_ref_id", None),
            "overage_man_days": to_float(getattr(vo, "overage_man_days", None)),
            "vo_no": vo.vo_no,
            "status": vo.status,
            "responsibility": vo.responsibility,
            "material_delta_amount": to_float(vo.material_delta_amount),
            "labor_delta_amount": to_float(vo.labor_delta_amount),
            "obsolete_loss_amount": to_float(vo.obsolete_loss_amount),
            "suggested_vo_amount": to_float(vo.suggested_vo_amount),
            "schedule_delay_days": vo.schedule_delay_days or 0,
            "critical_path_days": vo.critical_path_days or 0,
            "estimated_new_delivery_date": (
                vo.estimated_new_delivery_date.isoformat()
                if vo.estimated_new_delivery_date
                else None
            ),
            "contract_delay_warning": bool(vo.contract_delay_warning),
            "customer_contact": vo.customer_contact,
            "customer_signed_at": (
                vo.customer_signed_at.isoformat() + "Z" if vo.customer_signed_at else None
            ),
            "rejection_reason": vo.rejection_reason,
            "contract_amendment_id": vo.contract_amendment_id,
            "contract_amount_before": (
                to_float(vo.contract_amount_before)
                if vo.contract_amount_before is not None
                else None
            ),
            "contract_amount_after": (
                to_float(vo.contract_amount_after)
                if vo.contract_amount_after is not None
                else None
            ),
            "margin_baseline_before": (
                to_float(vo.margin_baseline_before)
                if vo.margin_baseline_before is not None
                else None
            ),
            "margin_baseline_after": (
                to_float(vo.margin_baseline_after)
                if vo.margin_baseline_after is not None
                else None
            ),
            "created_by": vo.created_by,
            "remark": vo.remark,
            "created_at": vo.created_at.isoformat() + "Z" if vo.created_at else None,
        }
