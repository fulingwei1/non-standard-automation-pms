# -*- coding: utf-8 -*-
"""SOD 互斥校验与特批豁免。"""

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Union

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.auth import is_superuser
from app.core.permission_codes import canonicalize_permission_codes
from app.models.sod_access_review import SodConflictRule, SodExemptionRecord
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole
from app.services.sod_access_review.seed import seed_system_rules


def _as_code_set(values: Optional[Iterable[Any]]) -> Set[str]:
    if not values:
        return set()
    return {str(v) for v in values if v}


class SodGuardService:
    """职责分离守卫：分配前检查互斥并支持超管特批。"""

    def __init__(self, db: Session):
        self.db = db

    def ensure_rules_seeded(self, tenant_id: Optional[int] = None) -> int:
        """确保全局预置规则已写入；若指定租户则同时写入租户副本。"""
        created = seed_system_rules(self.db, tenant_id=None)
        if tenant_id is not None:
            created += seed_system_rules(self.db, tenant_id=tenant_id)
        return created

    def check_permission_assignment(
        self,
        role_id: int,
        new_permission_codes_or_ids: Sequence[Union[int, str]],
        tenant_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        """检查给角色授予权限后是否触发互斥。"""
        self.ensure_rules_seeded(tenant_id)
        role = self.db.query(Role).filter(Role.id == role_id).first()
        perm_codes = self._resolve_permission_codes(new_permission_codes_or_ids)
        role_codes = {role.role_code} if role and role.role_code else set()
        return self._match_rules(perm_codes, role_codes, tenant_id, user_id=None)

    def check_user_role_assignment(
        self,
        user_id: int,
        role_ids: Sequence[int],
        tenant_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        """检查给用户分配角色后是否触发互斥。"""
        self.ensure_rules_seeded(tenant_id)
        perm_codes, role_codes = self._collect_role_grants(role_ids)
        return self._match_rules(perm_codes, role_codes, tenant_id, user_id=user_id)

    def assert_no_conflict(
        self,
        conflicts: List[Dict[str, Any]],
        *,
        allow_exemption: bool = False,
        exemption_reason: Optional[str] = None,
        actor: Optional[User] = None,
        user_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """命中冲突则 403；超管填写 reason 时可写豁免并放行。"""
        blocking = [c for c in conflicts if not c.get("exempted")]
        if not blocking:
            return conflicts
        if self._can_exempt(allow_exemption, exemption_reason, actor):
            self._write_exemptions(blocking, exemption_reason or "", actor, user_id, tenant_id)
            return conflicts
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "存在职责分离冲突，禁止授权", "conflicts": blocking},
        )

    def assert_no_conflict_for_permissions(
        self,
        *,
        permission_ids: Sequence[Union[int, str]],
        tenant_id: Optional[int],
        actor: Optional[User] = None,
        role_id: Optional[int] = None,
        exemption_reason: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """角色权限分配入口：检查互斥并按需拦截/特批。"""
        if role_id is not None:
            conflicts = self.check_permission_assignment(
                role_id, permission_ids, tenant_id
            )
        else:
            self.ensure_rules_seeded(tenant_id)
            perm_codes = self._resolve_permission_codes(permission_ids)
            conflicts = self._match_rules(perm_codes, set(), tenant_id, user_id=None)
        allow = bool(exemption_reason)
        return self.assert_no_conflict(
            conflicts,
            allow_exemption=allow,
            exemption_reason=exemption_reason,
            actor=actor,
            tenant_id=tenant_id,
        )

    def assert_no_conflict_for_user_roles(
        self,
        *,
        user_id: int,
        role_ids: Sequence[int],
        tenant_id: Optional[int],
        actor: Optional[User] = None,
        exemption_reason: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """用户角色分配入口：检查互斥并按需拦截/特批。"""
        conflicts = self.check_user_role_assignment(user_id, role_ids, tenant_id)
        allow = bool(exemption_reason)
        return self.assert_no_conflict(
            conflicts,
            allow_exemption=allow,
            exemption_reason=exemption_reason,
            actor=actor,
            user_id=user_id,
            tenant_id=tenant_id,
        )

    def _can_exempt(
        self,
        allow_exemption: bool,
        exemption_reason: Optional[str],
        actor: Optional[User],
    ) -> bool:
        if not allow_exemption or not exemption_reason or not actor:
            return False
        return bool(is_superuser(actor) or getattr(actor, "is_tenant_admin", False))

    def _write_exemptions(
        self,
        conflicts: List[Dict[str, Any]],
        reason: str,
        actor: User,
        user_id: Optional[int],
        tenant_id: Optional[int],
    ) -> None:
        target_user_id = user_id or actor.id
        for item in conflicts:
            self.db.add(
                SodExemptionRecord(
                    tenant_id=tenant_id,
                    user_id=target_user_id,
                    rule_id=item["rule_id"],
                    reason=reason,
                    approved_by=actor.id,
                )
            )
        self.db.flush()

    def _active_rules(self, tenant_id: Optional[int]) -> List[SodConflictRule]:
        query = self.db.query(SodConflictRule).filter(SodConflictRule.is_active.is_(True))
        if tenant_id is None:
            query = query.filter(SodConflictRule.tenant_id.is_(None))
        else:
            query = query.filter(
                or_(SodConflictRule.tenant_id.is_(None), SodConflictRule.tenant_id == tenant_id)
            )
        return query.all()

    def _match_rules(
        self,
        perm_codes: Set[str],
        role_codes: Set[str],
        tenant_id: Optional[int],
        user_id: Optional[int],
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for rule in self._active_rules(tenant_id):
            hit = self._rule_hit(rule, perm_codes, role_codes)
            if not hit:
                continue
            hit["exempted"] = self._has_valid_exemption(user_id, rule.id, tenant_id)
            results.append(hit)
        return results

    def _rule_hit(
        self,
        rule: SodConflictRule,
        perm_codes: Set[str],
        role_codes: Set[str],
    ) -> Optional[Dict[str, Any]]:
        left_perms = canonicalize_permission_codes(_as_code_set(rule.left_perm_codes))
        right_perms = canonicalize_permission_codes(_as_code_set(rule.right_perm_codes))
        held = canonicalize_permission_codes(perm_codes)
        left_roles = _as_code_set(rule.left_role_codes)
        right_roles = _as_code_set(rule.right_role_codes)
        left_hits = sorted((held & left_perms) | (role_codes & left_roles))
        right_hits = sorted((held & right_perms) | (role_codes & right_roles))
        if not left_hits or not right_hits:
            return None
        return {
            "rule_id": rule.id,
            "rule_code": rule.rule_code,
            "rule_name": rule.rule_name,
            "severity": rule.severity,
            "left_hits": left_hits,
            "right_hits": right_hits,
        }

    def _has_valid_exemption(
        self, user_id: Optional[int], rule_id: int, tenant_id: Optional[int]
    ) -> bool:
        if not user_id:
            return False
        now = datetime.now()
        query = self.db.query(SodExemptionRecord).filter(
            SodExemptionRecord.user_id == user_id,
            SodExemptionRecord.rule_id == rule_id,
        )
        if tenant_id is not None:
            query = query.filter(
                or_(
                    SodExemptionRecord.tenant_id.is_(None),
                    SodExemptionRecord.tenant_id == tenant_id,
                )
            )
        for row in query.all():
            if row.expires_at is None or row.expires_at >= now:
                return True
        return False

    def _resolve_permission_codes(
        self, values: Sequence[Union[int, str]]
    ) -> Set[str]:
        codes: Set[str] = set()
        ids: List[int] = []
        for value in values or []:
            if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
                ids.append(int(value))
            elif value:
                codes.add(str(value))
        if ids:
            rows = self.db.query(ApiPermission).filter(ApiPermission.id.in_(ids)).all()
            codes.update(row.perm_code for row in rows if row.perm_code)
        return codes

    def _collect_role_grants(self, role_ids: Sequence[int]) -> tuple:
        if not role_ids:
            return set(), set()
        roles = self.db.query(Role).filter(Role.id.in_(list(role_ids))).all()
        role_codes = {r.role_code for r in roles if r.role_code}
        mappings = (
            self.db.query(RoleApiPermission)
            .filter(RoleApiPermission.role_id.in_(list(role_ids)))
            .all()
        )
        perm_ids = [m.permission_id for m in mappings]
        perm_codes: Set[str] = set()
        if perm_ids:
            perms = self.db.query(ApiPermission).filter(ApiPermission.id.in_(perm_ids)).all()
            perm_codes = {p.perm_code for p in perms if p.perm_code}
        return perm_codes, role_codes

    def collect_user_grants(self, user_id: int) -> tuple:
        """收集用户当前角色与权限，供复核清单使用。"""
        links = self.db.query(UserRole).filter(UserRole.user_id == user_id).all()
        role_ids = [link.role_id for link in links]
        perm_codes, role_codes = self._collect_role_grants(role_ids)
        return role_ids, sorted(perm_codes), role_codes
