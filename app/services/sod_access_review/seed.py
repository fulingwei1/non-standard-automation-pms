# -*- coding: utf-8 -*-
"""预置 SOD 互斥规则种子。"""

from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.sod_access_review import SodConflictRule
from app.services.sod_access_review.constants import SYSTEM_SOD_RULES


def _find_existing(
    db: Session, rule_code: str, tenant_id: Optional[int]
) -> Optional[SodConflictRule]:
    query = db.query(SodConflictRule).filter(SodConflictRule.rule_code == rule_code)
    if tenant_id is None:
        query = query.filter(SodConflictRule.tenant_id.is_(None))
    else:
        query = query.filter(SodConflictRule.tenant_id == tenant_id)
    return query.first()


def seed_system_rules(db: Session, tenant_id: Optional[int] = None) -> int:
    """幂等写入预置规则，返回新建条数。tenant_id 为空时写入全局规则。

    使用 SAVEPOINT 吞掉并发重复插入，避免 UNIQUE 冲突打断授权主事务。
    """
    created = 0
    for item in SYSTEM_SOD_RULES:
        if _find_existing(db, item["rule_code"], tenant_id):
            continue
        try:
            with db.begin_nested():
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
                db.flush()
            created += 1
        except IntegrityError:
            # 并发种子已写入同一 (tenant_id, rule_code)，忽略即可
            continue
    return created
