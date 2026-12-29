# -*- coding: utf-8 -*-
"""发货前预付款/发货款到位校验。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.business_support.delivery import DeliveryOrder
from app.models.cashflow_risk import CfrSpecialShipApproval
from app.models.project.financial import ProjectPaymentPlan
from app.services.cashflow_risk.amounts import money
from app.services.cashflow_risk.config_service import get_or_create_config

# 发货前必须到位的款项类型
PRE_SHIP_TYPES = ("ADVANCE", "DELIVERY")


def _plan_outstanding(plan: ProjectPaymentPlan) -> Decimal:
    planned = money(plan.planned_amount)
    actual = money(plan.actual_amount)
    if plan.status == "COMPLETED":
        return Decimal("0.00")
    return money(max(Decimal("0.00"), planned - actual))


def check_delivery_payment(
    db: Session,
    delivery_order: DeliveryOrder,
    *,
    tenant_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    检查发货前应收款项是否到位。

    返回 blocked / warning / arrears_amount / missing_plans / special_approval_ok。
    兼容老数据：无收款计划时不阻断（仅 warning）。
    """
    tid = tenant_id
    if tid is None:
        tid = getattr(delivery_order, "tenant_id", None)
    project_id = delivery_order.project_id
    contract_id = delivery_order.contract_id

    cfg = None
    if tid is not None:
        cfg = get_or_create_config(db, int(tid))

    q = db.query(ProjectPaymentPlan).filter(
        ProjectPaymentPlan.payment_type.in_(list(PRE_SHIP_TYPES))
    )
    if project_id:
        q = q.filter(ProjectPaymentPlan.project_id == project_id)
    elif contract_id:
        q = q.filter(ProjectPaymentPlan.contract_id == contract_id)
    else:
        return {
            "blocked": False,
            "warning": True,
            "message": "发货单未关联项目/合同，跳过收款校验（兼容老数据）",
            "arrears_amount": 0.0,
            "missing_plans": [],
            "special_approval_ok": False,
            "enable_special_ship": bool(cfg.enable_special_ship) if cfg else True,
        }

    if tid is not None:
        # 兼容 tenant_id 可空的老计划行
        q = q.filter(
            (ProjectPaymentPlan.tenant_id == tid) | (ProjectPaymentPlan.tenant_id.is_(None))
        )

    plans = q.order_by(ProjectPaymentPlan.payment_no.asc()).all()
    if not plans:
        return {
            "blocked": False,
            "warning": True,
            "message": "未找到预付款/发货款计划，跳过硬阻断（兼容老数据）",
            "arrears_amount": 0.0,
            "missing_plans": [],
            "special_approval_ok": False,
            "enable_special_ship": bool(cfg.enable_special_ship) if cfg else True,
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

    special_ok = False
    if tid is not None and arrears > 0:
        special_ok = (
            db.query(CfrSpecialShipApproval)
            .filter(
                CfrSpecialShipApproval.tenant_id == tid,
                CfrSpecialShipApproval.delivery_order_id == delivery_order.id,
                CfrSpecialShipApproval.status == "APPROVED",
            )
            .first()
            is not None
        )
        # 兼容既有发货单上的 special_approval 标记
        if not special_ok and bool(getattr(delivery_order, "special_approval", False)):
            special_ok = True

    enable_special = bool(cfg.enable_special_ship) if cfg else True
    blocked = arrears > 0 and not special_ok
    if arrears <= 0:
        message = "发货前应收款项已到位"
    elif special_ok:
        message = f"存在欠款 {float(arrears)}，已获特批放行"
    else:
        message = (
            f"发货前款项未到位，欠款 {float(arrears)}。"
            + ("可申请带欠款特批" if enable_special else "特批开关已关闭，禁止发货")
        )

    return {
        "blocked": blocked,
        "warning": arrears > 0,
        "message": message,
        "arrears_amount": float(arrears),
        "missing_plans": missing,
        "special_approval_ok": special_ok,
        "enable_special_ship": enable_special,
        "project_id": project_id,
        "contract_id": contract_id,
        "delivery_order_id": delivery_order.id,
    }


def assert_ship_allowed(
    db: Session,
    delivery_order: DeliveryOrder,
    *,
    tenant_id: Optional[int] = None,
) -> Dict[str, Any]:
    """发货门禁：未到位且无特批则抛 ValueError。"""
    result = check_delivery_payment(db, delivery_order, tenant_id=tenant_id)
    if result["blocked"]:
        raise ValueError(result["message"])
    return result
