# -*- coding: utf-8 -*-
"""发运双硬门禁：FAT 技术门禁 + 发货款财务门禁。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.acceptance_loss_prevention import FatShipmentGateOverride
from app.models.assembly_shipping import ShipmentOrder
from app.models.project.financial import ProjectPaymentPlan
from app.services.acceptance_loss_prevention.fat_gate_service import FatShipmentGateService
from app.services.cashflow_risk.amounts import money
from app.services.cashflow_risk.ship_payment_check import PRE_SHIP_TYPES
from app.services.fat_sat_checklist.gate_service import FatSatGateService


def _plan_outstanding(plan: ProjectPaymentPlan) -> Decimal:
    planned = money(plan.planned_amount)
    actual = money(plan.actual_amount)
    if plan.status == "COMPLETED":
        return Decimal("0.00")
    return money(max(Decimal("0.00"), planned - actual))


class ShipmentDualGateService:
    """创建/放行发运单时的双硬门禁校验。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def check_tech_gate(self, project_id: int) -> Dict[str, Any]:
        """
        技术门禁：FAT 已通过 / 存在特批 / 点检 RELEASED。
        兼容：无 FAT 记录且未启用硬门禁时放行（与止损模块一致）。
        """
        # 1) 验收止损 FAT 核心指标门禁（含特批）
        core = FatShipmentGateService(self.db, self.tenant_id).check_gate(project_id)
        if core.get("allowed") and (
            core.get("override_active")
            or not core.get("compatibility_pass")
            or core.get("gate_enabled") is False
        ):
            return {
                "allowed": True,
                "override_active": bool(core.get("override_active")),
                "source": "fat_core_gate",
                "message": core.get("reason") or "技术门禁通过",
                "detail": core,
            }

        # 2) FAT/SAT 点检 RELEASED
        checklist = FatSatGateService(self.db, self.tenant_id).check_shipment_gate(
            project_id
        )
        if checklist.allowed:
            return {
                "allowed": True,
                "override_active": False,
                "source": "fat_sat_checklist",
                "message": checklist.message or "FAT点检已放行",
                "detail": checklist.model_dump()
                if hasattr(checklist, "model_dump")
                else checklist.__dict__,
            }

        # 3) 经典 FAT 验收单 COMPLETED+PASSED
        fat_passed = (
            self.db.query(AcceptanceOrder)
            .filter(
                AcceptanceOrder.project_id == project_id,
                AcceptanceOrder.acceptance_type == "FAT",
            )
            .filter(
                (AcceptanceOrder.tenant_id == self.tenant_id)
                | (AcceptanceOrder.tenant_id.is_(None))
            )
            .filter(
                (AcceptanceOrder.status.in_(["COMPLETED", "PASSED"]))
                | (AcceptanceOrder.overall_result.in_(["PASSED", "CONDITIONAL"]))
            )
            .first()
        )
        if fat_passed:
            return {
                "allowed": True,
                "override_active": False,
                "source": "acceptance_order",
                "message": f"FAT验收已通过（单号 {getattr(fat_passed, 'order_no', fat_passed.id)}）",
                "detail": {"acceptance_order_id": fat_passed.id},
            }

        # 4) 显式特批留痕
        override = (
            self.db.query(FatShipmentGateOverride)
            .filter(
                FatShipmentGateOverride.tenant_id == self.tenant_id,
                FatShipmentGateOverride.project_id == project_id,
                FatShipmentGateOverride.is_active.is_(True),
                FatShipmentGateOverride.approval_status == "APPROVED",
            )
            .order_by(FatShipmentGateOverride.id.desc())
            .first()
        )
        if override:
            return {
                "allowed": True,
                "override_active": True,
                "source": "fat_gate_override",
                "message": "存在经审批的带条件发货特批",
                "detail": {"override_id": override.id},
            }

        # 5) 止损门禁兼容放行（无 FAT / 未启用）
        if core.get("allowed"):
            return {
                "allowed": True,
                "override_active": False,
                "source": "compatibility",
                "message": core.get("reason") or "兼容放行",
                "detail": core,
            }

        return {
            "allowed": False,
            "override_active": False,
            "source": "blocked",
            "message": core.get("reason")
            or checklist.message
            or "FAT未通过且无特批，禁止发运",
            "detail": {"core": core, "checklist": checklist.message},
        }

    def check_finance_gate(
        self,
        project_id: int,
        shipment: Optional[ShipmentOrder] = None,
    ) -> Dict[str, Any]:
        """财务门禁：复用 #132 预付款/发货款口径。"""
        q = self.db.query(ProjectPaymentPlan).filter(
            ProjectPaymentPlan.project_id == project_id,
            ProjectPaymentPlan.payment_type.in_(list(PRE_SHIP_TYPES)),
        )
        q = q.filter(
            (ProjectPaymentPlan.tenant_id == self.tenant_id)
            | (ProjectPaymentPlan.tenant_id.is_(None))
        )
        plans = q.order_by(ProjectPaymentPlan.payment_no.asc()).all()
        if not plans:
            return {
                "allowed": True,
                "blocked": False,
                "warning": True,
                "arrears_amount": 0.0,
                "missing_plans": [],
                "override_active": False,
                "message": "未找到预付款/发货款计划，跳过硬阻断（兼容老数据）",
            }

        missing: List[Dict[str, Any]] = []
        arrears = Decimal("0.00")
        for plan in plans:
            due = _plan_outstanding(plan)
            if due > 0:
                arrears = money(arrears + due)
                missing.append(
                    {
                        "payment_plan_id": plan.id,
                        "payment_no": plan.payment_no,
                        "payment_name": plan.payment_name,
                        "payment_type": plan.payment_type,
                        "planned_amount": float(money(plan.planned_amount)),
                        "actual_amount": float(money(plan.actual_amount)),
                        "outstanding": float(due),
                        "status": plan.status,
                    }
                )

        override_active = bool(
            shipment
            and shipment.finance_override_active
            and shipment.finance_override_by
        )
        blocked = arrears > 0 and not override_active
        if arrears <= 0:
            message = "发货前应收款项已到位"
        elif override_active:
            message = f"存在欠款 {float(arrears)}，已获管理层特批放行"
        else:
            message = f"发货前款项未到位，欠款 {float(arrears)}，默认拦截"

        return {
            "allowed": not blocked,
            "blocked": blocked,
            "warning": arrears > 0,
            "arrears_amount": float(arrears),
            "missing_plans": missing,
            "override_active": override_active,
            "message": message,
        }

    def evaluate(
        self,
        project_id: int,
        shipment: Optional[ShipmentOrder] = None,
    ) -> Dict[str, Any]:
        tech = self.check_tech_gate(project_id)
        finance = self.check_finance_gate(project_id, shipment=shipment)
        allowed = bool(tech.get("allowed")) and bool(finance.get("allowed"))
        return {
            "allowed": allowed,
            "tech": tech,
            "finance": finance,
            "message": (
                "双门禁通过"
                if allowed
                else f"门禁未通过：技术={tech.get('message')}；财务={finance.get('message')}"
            ),
        }
