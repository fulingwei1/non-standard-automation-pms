# -*- coding: utf-8 -*-
"""预置 SOD 互斥规则种子。"""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.sod_access_review import SodConflictRule
from app.services.sod_access_review.constants import SYSTEM_SOD_RULES


def seed_system_rules(db: Session, tenant_id: Optional[int] = None) -> int:
    """幂等写入预置规则，返回新建条数。tenant_id 为空时写入全局规则。"""
    created = 0
    for item in SYSTEM_SOD_RULES:
        existing = (
            db.query(SodConflictRule)
            .filter(
                SodConflictRule.rule_code == item["rule_code"],
                SodConflictRule.tenant_id == tenant_id
                if tenant_id is not None
                else SodConflictRule.tenant_id.is_(None),
            )
            .first()
        )
        if existing:
            continue
        db.add(
            SodConflictRule(
                tenant_id=tenant_id,
                rule_code=item["rule_code"],
                rule_name=item["rule_name"],
                left_perm_codes=list(item["left_perm_codes"]),
                right_perm_codes=list(item["right_perm_codes"]),
                left_role_codes=item.get("left_role_codes"),
                right_role_codes=item.get("right_role_codes"),
                description=item.get("description"),
                is_system=True,
                is_active=True,
                severity=item.get("severity", "HIGH"),
            )
        )
        created += 1
    if created:
        db.flush()
    return created
