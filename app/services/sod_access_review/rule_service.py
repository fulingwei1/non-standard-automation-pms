# -*- coding: utf-8 -*-
"""SOD 互斥规则 CRUD。"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.sod_access_review import SodConflictRule
from app.schemas.sod_access_review import SodRuleCreate, SodRuleUpdate
from app.services.sod_access_review.guard import SodGuardService


class SodRuleService:
    """互斥规则维护。"""

    def __init__(self, db: Session):
        self.db = db
        self.guard = SodGuardService(db)

    def list_rules(
        self,
        tenant_id: Optional[int],
        pagination: PaginationParams,
        keyword: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> dict:
        self.guard.ensure_rules_seeded(tenant_id)
        query = self._tenant_query(tenant_id)
        if is_active is not None:
            query = query.filter(SodConflictRule.is_active.is_(is_active))
        query = apply_keyword_filter(
            query, SodConflictRule, keyword, ["rule_code", "rule_name", "description"]
        )
        total = query.count()
        items = apply_pagination(
            query.order_by(SodConflictRule.id.asc()), pagination.offset, pagination.limit
        ).all()
        return pagination.to_response(items, total)

    def create_rule(self, data: SodRuleCreate, tenant_id: Optional[int]) -> SodConflictRule:
        exists = (
            self._tenant_query(tenant_id)
            .filter(SodConflictRule.rule_code == data.rule_code)
            .first()
        )
        if exists:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="规则编码已存在")
        rule = SodConflictRule(
            tenant_id=tenant_id,
            rule_code=data.rule_code,
            rule_name=data.rule_name,
            left_perm_codes=data.left_perm_codes,
            right_perm_codes=data.right_perm_codes,
            left_role_codes=data.left_role_codes,
            right_role_codes=data.right_role_codes,
            description=data.description,
            is_system=False,
            is_active=data.is_active,
            severity=data.severity or "HIGH",
        )
        self.db.add(rule)
        self.db.flush()
        return rule

    def update_rule(
        self, rule_id: int, data: SodRuleUpdate, tenant_id: Optional[int]
    ) -> SodConflictRule:
        rule = self._get_rule(rule_id, tenant_id)
        payload = data.model_dump(exclude_unset=True)
        for key, value in payload.items():
            setattr(rule, key, value)
        self.db.flush()
        return rule

    def delete_rule(self, rule_id: int, tenant_id: Optional[int]) -> None:
        rule = self._get_rule(rule_id, tenant_id)
        if rule.is_system:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="系统预置规则不可删除，请停用"
            )
        self.db.delete(rule)
        self.db.flush()

    def toggle_rule(self, rule_id: int, tenant_id: Optional[int]) -> SodConflictRule:
        rule = self._get_rule(rule_id, tenant_id)
        rule.is_active = not bool(rule.is_active)
        self.db.flush()
        return rule

    def _tenant_query(self, tenant_id: Optional[int]):
        query = self.db.query(SodConflictRule)
        if tenant_id is None:
            return query
        return query.filter(
            or_(SodConflictRule.tenant_id.is_(None), SodConflictRule.tenant_id == tenant_id)
        )

    def _get_rule(self, rule_id: int, tenant_id: Optional[int]) -> SodConflictRule:
        rule = self._tenant_query(tenant_id).filter(SodConflictRule.id == rule_id).first()
        if not rule:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="规则不存在")
        if tenant_id is not None and rule.tenant_id not in (None, tenant_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="规则不存在")
        return rule
