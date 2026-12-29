# -*- coding: utf-8 -*-
"""验收客户签署证据校验与正式完成闭环。"""

from __future__ import annotations

import logging
from datetime import date, datetime, time
from typing import Optional, Union

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceEvidenceAuditLog, AcceptanceOrder

logger = logging.getLogger(__name__)

EVIDENCE_TYPES = frozenset(
    {
        "FINAL_REPORT",
        "RECEIPT",
        "EMAIL_CONFIRMATION",
        "SYSTEM_SCREENSHOT",
        "OTHER",
    }
)

SEAL_TYPES = frozenset(
    {
        "CUSTOMER_OFFICIAL",
        "ACCEPTANCE_SPECIAL",
        "AUTHORIZED_SIGNATURE",
        "OTHER",
    }
)

DateLike = Union[date, datetime, str]


def parse_customer_signed_at(value: DateLike) -> datetime:
    """解析客户签署日期，禁止空值与未来日期。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise HTTPException(status_code=400, detail="客户签署日期不能为空")

    if isinstance(value, datetime):
        signed_at = value
        signed_date = value.date()
    elif isinstance(value, date):
        signed_date = value
        signed_at = datetime.combine(value, time.min)
    elif isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        try:
            if "T" in text or " " in text:
                signed_at = datetime.fromisoformat(text)
                signed_date = signed_at.date()
            else:
                signed_date = date.fromisoformat(text)
                signed_at = datetime.combine(signed_date, time.min)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail="客户签署日期格式无效，请使用 YYYY-MM-DD"
            ) from exc
    else:
        raise HTTPException(status_code=400, detail="客户签署日期格式无效")

    if signed_date > date.today():
        raise HTTPException(status_code=400, detail="客户签署日期不能为未来日期")
    return signed_at


def validate_evidence_fields(
    *,
    evidence_type: Optional[str],
    seal_type: Optional[str],
    customer_signed_at: Optional[DateLike],
) -> tuple[str, str, datetime]:
    """强制校验签署证据必填字段合法性。"""
    normalized_evidence = (evidence_type or "").strip().upper()
    normalized_seal = (seal_type or "").strip().upper()
    if not normalized_evidence or normalized_evidence not in EVIDENCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=(
                "证据类型无效，允许值："
                + "/".join(sorted(EVIDENCE_TYPES))
            ),
        )
    if not normalized_seal or normalized_seal not in SEAL_TYPES:
        raise HTTPException(
            status_code=400,
            detail="盖章类型无效，允许值：" + "/".join(sorted(SEAL_TYPES)),
        )
    signed_at = parse_customer_signed_at(customer_signed_at)
    return normalized_evidence, normalized_seal, signed_at


def has_valid_customer_signed_evidence(order: AcceptanceOrder) -> bool:
    """是否具备有效客户签署件（附件 + 类型 + 盖章 + 签署日期）。"""
    if not order:
        return False
    if not (order.customer_signed_file_path or "").strip():
        return False
    if not (order.evidence_type or "").strip():
        return False
    if not (order.seal_type or "").strip():
        return False
    if order.customer_signed_at is None:
        return False
    return True


def mark_pending_signed_document(order: AcceptanceOrder) -> None:
    """终验审批通过但证据未齐备：进入待补签署件状态。

    业务状态仍落在 COMPLETED（便于终验守卫拦截），
    以 pending_signed_document 标记待补客户签署件；
    同步暴露 PENDING_SIGN 供前端高亮提示。
    """
    order.pending_signed_document = True
    order.is_officially_completed = False
    order.officially_completed_at = None
    if order.overall_result == "PASSED":
        # 保留 COMPLETED 口径供终验硬拦截；前端可用 pending 标记高亮
        order.status = "COMPLETED"


def mark_officially_completed(order: AcceptanceOrder) -> None:
    """证据齐备后置为正式完成，生效日期以客户签署日期为准。"""
    if not has_valid_customer_signed_evidence(order):
        raise HTTPException(
            status_code=400,
            detail="客户签署件未齐备：需同时具备附件、证据类型、盖章类型与客户签署日期",
        )
    order.pending_signed_document = False
    order.is_officially_completed = True
    order.officially_completed_at = order.customer_signed_at
    if order.status in ("PENDING_SIGN", "APPROVED", "COMPLETED"):
        order.status = "COMPLETED"


def apply_signed_evidence(
    order: AcceptanceOrder,
    *,
    evidence_type: str,
    seal_type: str,
    customer_signed_at: DateLike,
    file_path: Optional[str] = None,
) -> tuple[str, str, datetime]:
    """写入签署证据字段（含校验）。"""
    evidence, seal, signed_at = validate_evidence_fields(
        evidence_type=evidence_type,
        seal_type=seal_type,
        customer_signed_at=customer_signed_at,
    )
    order.evidence_type = evidence
    order.seal_type = seal
    order.customer_signed_at = signed_at
    if file_path:
        order.customer_signed_file_path = file_path
    return evidence, seal, signed_at


def record_evidence_audit(
    db: Session,
    order: AcceptanceOrder,
    *,
    operator_id: Optional[int],
    action: str,
    detail: Optional[str] = None,
) -> AcceptanceEvidenceAuditLog:
    """记录签署证据变更审计日志。"""
    log = AcceptanceEvidenceAuditLog(
        tenant_id=getattr(order, "tenant_id", None),
        order_id=order.id,
        operator_id=operator_id,
        action=action,
        evidence_type=order.evidence_type,
        seal_type=order.seal_type,
        customer_signed_at=order.customer_signed_at,
        file_path=order.customer_signed_file_path,
        detail=detail,
    )
    db.add(log)
    logger.info(
        "acceptance_evidence_audit order_id=%s action=%s operator_id=%s "
        "evidence_type=%s seal_type=%s customer_signed_at=%s file_path=%s",
        order.id,
        action,
        operator_id,
        order.evidence_type,
        order.seal_type,
        order.customer_signed_at,
        order.customer_signed_file_path,
    )
    return log


def try_complete_final_with_evidence(
    order: AcceptanceOrder,
    *,
    require_final: bool = True,
) -> bool:
    """若为终验且证据齐备，则转为正式完成。返回是否完成。"""
    if require_final and order.acceptance_type != "FINAL":
        # 非终验：上传签署件仍可标记正式完成（兼容既有 FAT/SAT 行为）
        if has_valid_customer_signed_evidence(order):
            order.pending_signed_document = False
            order.is_officially_completed = True
            order.officially_completed_at = order.customer_signed_at or datetime.now()
            return True
        return False

    if order.acceptance_type == "FINAL" and order.overall_result == "PASSED":
        if has_valid_customer_signed_evidence(order):
            mark_officially_completed(order)
            return True
        mark_pending_signed_document(order)
        return False
    return False
