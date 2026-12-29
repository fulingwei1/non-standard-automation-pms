# -*- coding: utf-8 -*-
"""验收/结项主入口内控：签署证据、防倒签、带条件验收尾款锁定。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.acceptance import AcceptanceOrder
from app.models.acceptance_compliance import ConditionalAcceptanceRelease
from app.services.acceptance_compliance_helpers import (
    detect_cutoff_risk,
    validate_timeline,
)
from app.services.acceptance_signed_evidence import (
    has_valid_customer_signed_evidence,
    try_complete_final_with_evidence,
)


def assert_final_acceptance_evidence(
    order: AcceptanceOrder,
    *,
    overall_result: Optional[str] = None,
    hard_block: bool = True,
) -> Dict[str, Any]:
    """终验通过前必须具备客户签署证据。

    hard_block=True：无证据直接 400 拦截（堵住老入口绕开）。
    hard_block=False：仅返回校验结果，由调用方 mark pending。
    """
    result = (overall_result or getattr(order, "overall_result", None) or "").upper()
    if getattr(order, "acceptance_type", None) != "FINAL":
        return {"required": False, "allowed": True, "message": "非终验，跳过签署证据门禁"}
    if result and result != "PASSED":
        return {
            "required": False,
            "allowed": True,
            "message": f"终验结果为 {result}，无需签署证据门禁",
        }
    if has_valid_customer_signed_evidence(order):
        return {"required": True, "allowed": True, "message": "客户签署证据齐备"}
    if not hard_block:
        return {
            "required": True,
            "allowed": False,
            "message": "客户签署件未齐备",
        }
    raise HTTPException(
        status_code=400,
        detail={
            "message": (
                "终验通过前必须上传客户签署证据（附件、证据类型、盖章类型、客户签署日期）；"
                "请先调用签署件上传接口或 complete-with-signed-evidence，禁止无存证终验"
            ),
            "error_code": "FINAL_SIGNED_EVIDENCE_REQUIRED",
        },
    )


def apply_final_evidence_after_complete(order: AcceptanceOrder) -> bool:
    """完成验收后应用正式完成/待补签署件状态。返回是否正式完成。"""
    return try_complete_final_with_evidence(order, require_final=True)


def assert_acceptance_timeline_dates(
    *,
    shipped_at: Optional[date] = None,
    logistics_signed_at: Optional[date] = None,
    customer_accepted_at: Optional[date] = None,
    sat_completed_at: Optional[date] = None,
    uploaded_at: Optional[datetime] = None,
    warn_cutoff: bool = True,
) -> Dict[str, Any]:
    """防倒签时间链硬校验 + 跨期上传预警。"""
    if not any(
        [shipped_at, logistics_signed_at, customer_accepted_at, sat_completed_at]
    ):
        return {"allowed": True, "message": "未提供时间链字段，跳过防倒签校验"}

    ok, errors = validate_timeline(
        shipped_at,
        logistics_signed_at,
        customer_accepted_at,
        sat_completed_at,
    )
    if not ok:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "；".join(errors) or "验收时间链存在倒签风险",
                "error_code": "TIMELINE_BACKDATE_BLOCKED",
                "errors": errors,
            },
        )

    cutoff_risk = None
    delay_days = None
    if warn_cutoff and customer_accepted_at and uploaded_at:
        cutoff_risk, delay_days = detect_cutoff_risk(
            customer_accepted_at, uploaded_at
        )
    return {
        "allowed": True,
        "cutoff_risk": cutoff_risk,
        "delay_days": delay_days,
        "message": "时间链校验通过"
        + (f"（跨期预警：延迟 {delay_days} 天）" if cutoff_risk else ""),
    }


def assert_payment_retention_unlocked(
    db: Session,
    *,
    tenant_id: Optional[int],
    project_id: Optional[int] = None,
    acceptance_order_id: Optional[int] = None,
) -> Dict[str, Any]:
    """带条件验收尾款锁定：WITHHELD / 仍有阻塞遗留项时禁止回款释放。"""
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过尾款锁定"}
    if not project_id and not acceptance_order_id:
        return {"allowed": True, "message": "无项目/验收单上下文，跳过尾款锁定"}

    q = (
        db.query(ConditionalAcceptanceRelease)
        .options(joinedload(ConditionalAcceptanceRelease.items))
        .filter(ConditionalAcceptanceRelease.tenant_id == tenant_id)
    )
    if acceptance_order_id:
        q = q.filter(
            ConditionalAcceptanceRelease.acceptance_order_id == acceptance_order_id
        )
    if project_id:
        q = q.filter(ConditionalAcceptanceRelease.project_id == project_id)

    releases: List[ConditionalAcceptanceRelease] = q.all()
    if not releases:
        return {"allowed": True, "message": "无带条件验收尾款管控记录"}

    from app.services.acceptance_compliance_conditional import count_open_blocking

    blocked = []
    for release in releases:
        if release.release_status in ("RELEASED", "READY_FOR_RELEASE"):
            continue
        open_blocking = count_open_blocking(release.items or [])
        if release.release_status == "WITHHELD" or open_blocking > 0:
            blocked.append(
                {
                    "release_id": release.id,
                    "release_status": release.release_status,
                    "open_blocking_items": open_blocking,
                    "withheld_amount": str(release.withheld_amount or 0),
                }
            )
    if blocked:
        detail = {
            "message": (
                "带条件验收尾款仍处于锁定状态或存在未关闭阻塞整改项，"
                "禁止登记/释放对应回款；请完成遗留项闭环后再解锁"
            ),
            "error_code": "OPEN_BLOCKING_ITEMS",
            "releases": blocked,
        }
        # 飞书：IPO 拦截 + 终验/尾款催办（未启用时静默）
        try:
            from app.services.feishu_integration.hooks import notify_acceptance_payment
            from app.services.ipo_entry_gates.feishu_notify import emit_ipo_block_feishu

            emit_ipo_block_feishu(
                db,
                tenant_id,
                control_code="OPEN_BLOCKING_ITEMS",
                module="acceptance_payment",
                message=detail["message"],
            )
            notify_acceptance_payment(
                db,
                tenant_id,
                content=detail["message"],
                amount=blocked[0].get("withheld_amount") if blocked else None,
                source_id=project_id,
            )
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=detail)
    return {"allowed": True, "message": "尾款锁定已解除"}


def assert_s9_official_final_evidence(
    db: Session,
    *,
    project_id: int,
) -> Dict[str, Any]:
    """S9/结项：终验须正式完成（签署证据齐备），禁止仅凭 COMPLETED 无存证过门。"""
    finals = (
        db.query(AcceptanceOrder)
        .filter(
            AcceptanceOrder.project_id == project_id,
            AcceptanceOrder.acceptance_type == "FINAL",
            AcceptanceOrder.overall_result == "PASSED",
            AcceptanceOrder.status.in_(("COMPLETED", "PENDING_SIGN")),
        )
        .all()
    )
    if not finals:
        # 交由经典阶段门提示缺失终验；此处不重复报错
        return {"allowed": True, "message": "无终验通过单，交由经典阶段门处理"}

    for order in finals:
        if getattr(order, "is_officially_completed", False) and has_valid_customer_signed_evidence(
            order
        ):
            return {
                "allowed": True,
                "order_id": order.id,
                "message": "终验已正式完成（签署证据齐备）",
            }

    # 存在终验通过但无一正式完成 → 拦截
    raise HTTPException(
        status_code=400,
        detail={
            "message": (
                "项目结项/进入 S9 前，终验须具备客户签署证据并正式完成；"
                "当前终验仍处于待补签署件状态，禁止绕开存证结项"
            ),
            "error_code": "FINAL_NOT_OFFICIALLY_COMPLETED",
            "order_ids": [o.id for o in finals],
        },
    )
