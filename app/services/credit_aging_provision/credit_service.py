# -*- coding: utf-8 -*-
"""客户信用授信档案维护与硬拦截校验。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.credit_aging_provision import CapCreditProfile
from app.models.project.customer import Customer
from app.services.credit_aging_provision.amounts import ZERO, money
from app.services.credit_aging_provision.ar_balance import customer_ar_snapshot
from app.services.credit_aging_provision.audit import write_audit
from app.services.credit_aging_provision.constants import (
    BLOCK_REASONS,
    CREDIT_GRADES,
    TRAFFIC_LIGHT,
)


def _require_tenant(tenant_id: Optional[int]) -> int:
    if tenant_id is None:
        raise ValueError("缺少租户上下文")
    return int(tenant_id)


def get_or_create_profile(
    db: Session, tenant_id: int, customer_id: int, actor_id: Optional[int] = None
) -> CapCreditProfile:
    tid = _require_tenant(tenant_id)
    profile = (
        db.query(CapCreditProfile)
        .filter(
            CapCreditProfile.tenant_id == tid,
            CapCreditProfile.customer_id == customer_id,
        )
        .first()
    )
    if profile:
        return profile
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.tenant_id == tid)
        .first()
    )
    if not customer:
        raise ValueError("客户不存在或不属于当前租户")
    grade = (customer.credit_level or "B").upper()
    if grade not in CREDIT_GRADES:
        grade = "B"
    profile = CapCreditProfile(
        tenant_id=tid,
        customer_id=customer_id,
        credit_grade=grade,
        credit_limit=money(customer.credit_limit or 0),
        account_period_days=int(customer.account_period or 30),
        is_blacklisted=(grade == "BLACKLIST"),
        updated_by=actor_id,
    )
    db.add(profile)
    db.flush()
    return profile


def upsert_profile(
    db: Session,
    tenant_id: int,
    customer_id: int,
    actor_id: int,
    *,
    credit_grade: str,
    credit_limit: Decimal,
    account_period_days: int,
    remark: str = "",
) -> CapCreditProfile:
    grade = credit_grade.upper()
    if grade not in CREDIT_GRADES:
        raise ValueError(f"无效信用等级: {credit_grade}")
    profile = get_or_create_profile(db, tenant_id, customer_id, actor_id)
    profile.credit_grade = grade
    profile.credit_limit = money(credit_limit)
    profile.account_period_days = int(account_period_days)
    profile.is_blacklisted = grade == "BLACKLIST"
    profile.remark = remark or ""
    profile.updated_by = actor_id
    write_audit(
        db,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="UPSERT_PROFILE",
        entity_type="CapCreditProfile",
        entity_id=profile.id,
        customer_id=customer_id,
        detail=f"grade={grade};limit={profile.credit_limit}",
    )
    db.flush()
    return profile


def _traffic_light(
    grade: str,
    occupied: Decimal,
    overdue: Decimal,
    limit: Decimal,
    available: Decimal,
) -> str:
    if grade == "BLACKLIST" or overdue > ZERO or available < ZERO:
        return "RED"
    if limit > ZERO and occupied >= money(limit * Decimal("0.8")):
        return "YELLOW"
    return "GREEN"


def enrich_profile(
    db: Session, profile: CapCreditProfile, as_of=None
) -> Dict[str, Any]:
    snap = customer_ar_snapshot(db, profile.tenant_id, profile.customer_id, as_of)
    occupied = snap["occupied_ar"]
    overdue = snap["overdue_amount"]
    limit = money(profile.credit_limit)
    available = money(limit - occupied)
    light = _traffic_light(
        profile.credit_grade, occupied, overdue, limit, available
    )
    customer = db.query(Customer).filter(Customer.id == profile.customer_id).first()
    return {
        "id": profile.id,
        "tenant_id": profile.tenant_id,
        "customer_id": profile.customer_id,
        "customer_code": getattr(customer, "customer_code", None),
        "customer_name": getattr(customer, "customer_name", None),
        "credit_grade": profile.credit_grade,
        "credit_limit": limit,
        "account_period_days": profile.account_period_days,
        "is_blacklisted": bool(profile.is_blacklisted),
        "occupied_ar": occupied,
        "overdue_amount": overdue,
        "available_limit": available,
        "traffic_light": light,
        "traffic_light_label": TRAFFIC_LIGHT[light],
        "remark": profile.remark,
    }


def list_profiles(db: Session, tenant_id: int) -> List[Dict[str, Any]]:
    tid = _require_tenant(tenant_id)
    rows = (
        db.query(CapCreditProfile)
        .filter(CapCreditProfile.tenant_id == tid)
        .order_by(CapCreditProfile.id)
        .all()
    )
    return [enrich_profile(db, r) for r in rows]


def check_credit(
    db: Session,
    tenant_id: int,
    customer_id: int,
    proposed_amount: Decimal,
    *,
    allow_override_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    信用硬拦截校验。

    返回 allowed / blocked / requires_override。
    若提供已审批特批 token（override request id 作为字符串且 APPROVED），可放行。
    """
    from app.models.credit_aging_provision import CapOverrideRequest

    tid = _require_tenant(tenant_id)
    profile = get_or_create_profile(db, tid, customer_id)
    view = enrich_profile(db, profile)
    proposed = money(proposed_amount)
    reasons: List[str] = []

    if profile.is_blacklisted or profile.credit_grade == "BLACKLIST":
        reasons.append("BLACKLIST")
    if view["overdue_amount"] > ZERO:
        reasons.append("OVERDUE")
    projected = money(view["occupied_ar"] + proposed)
    if projected > money(profile.credit_limit):
        reasons.append("OVER_LIMIT")

    if allow_override_token:
        try:
            oid = int(allow_override_token)
        except (TypeError, ValueError):
            oid = None
        if oid:
            ov = (
                db.query(CapOverrideRequest)
                .filter(
                    CapOverrideRequest.id == oid,
                    CapOverrideRequest.tenant_id == tid,
                    CapOverrideRequest.customer_id == customer_id,
                    CapOverrideRequest.status == "APPROVED",
                )
                .first()
            )
            if ov and money(ov.proposed_amount) >= proposed:
                return {
                    "allowed": True,
                    "blocked": False,
                    "requires_override": False,
                    "override_used": oid,
                    "reasons": [],
                    "reason_messages": [],
                    "profile": view,
                    "proposed_amount": proposed,
                }

    if not reasons:
        return {
            "allowed": True,
            "blocked": False,
            "requires_override": False,
            "override_used": None,
            "reasons": [],
            "reason_messages": [],
            "profile": view,
            "proposed_amount": proposed,
        }

    return {
        "allowed": False,
        "blocked": True,
        "requires_override": True,
        "override_used": None,
        "reasons": reasons,
        "reason_messages": [BLOCK_REASONS[r] for r in reasons],
        "profile": view,
        "proposed_amount": proposed,
    }
