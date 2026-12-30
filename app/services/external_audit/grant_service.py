# -*- coding: utf-8 -*-
"""外部审计授权签发 / 延长 / 吊销 / 查询。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.external_audit import ExternalAuditAccessLog, ExternalAuditGrant
from app.services.external_audit.constants import (
    AUDIT_SCOPES,
    DEFAULT_WATERMARK,
    GRANT_NO_PREFIX,
    INTERMEDIARY_TYPES,
    MASK_LEVELS,
)
from app.services.external_audit.token import generate_raw_token, hash_token, token_prefix
from app.utils.number_generator import generate_sequential_no


class ExternalAuditGrantService:
    def __init__(self, db: Session):
        self.db = db

    def _parse_scopes(self, raw: Any) -> List[str]:
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="scopes_json 非法",
                ) from exc
        if not isinstance(raw, list) or not raw:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="核查范围不能为空",
            )
        scopes = [str(s).strip() for s in raw if str(s).strip()]
        invalid = [s for s in scopes if s not in AUDIT_SCOPES]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"不支持的核查范围: {invalid}",
            )
        return scopes

    def _refresh_status(self, grant: ExternalAuditGrant, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        if grant.status == "REVOKED":
            return
        if grant.expires_at <= now:
            grant.status = "EXPIRED"

    def issue(
        self,
        *,
        tenant_id: int,
        org_name: str,
        intermediary_type: str,
        visitor_name: str,
        visitor_email: str,
        scopes: List[str],
        effective_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
        mask_level: str = "STANDARD",
        watermark_template: Optional[str] = None,
        issued_by: Optional[int] = None,
        remark: Optional[str] = None,
        days_valid: int = 30,
    ) -> Tuple[ExternalAuditGrant, str]:
        if intermediary_type not in INTERMEDIARY_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"不支持的中介类型: {intermediary_type}",
            )
        if mask_level not in MASK_LEVELS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"不支持的脱敏级别: {mask_level}",
            )
        parsed_scopes = self._parse_scopes(scopes)
        now = datetime.now()
        effective = effective_at or now
        expires = expires_at or (effective + timedelta(days=max(1, days_valid)))
        if expires <= effective:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="到期时间必须晚于生效时间",
            )

        grant_no = generate_sequential_no(
            self.db,
            ExternalAuditGrant,
            "grant_no",
            GRANT_NO_PREFIX,
            date_format="%y%m%d",
            seq_length=3,
            separator="",
            use_date=True,
            tenant_id=tenant_id,
        )
        raw_token = generate_raw_token()
        grant = ExternalAuditGrant(
            tenant_id=tenant_id,
            grant_no=grant_no,
            org_name=org_name.strip(),
            intermediary_type=intermediary_type,
            visitor_name=visitor_name.strip(),
            visitor_email=visitor_email.strip(),
            scopes_json=json.dumps(parsed_scopes, ensure_ascii=False),
            effective_at=effective,
            expires_at=expires,
            mask_level=mask_level,
            watermark_template=watermark_template or DEFAULT_WATERMARK,
            status="ACTIVE",
            token_hash=hash_token(raw_token),
            token_prefix=token_prefix(raw_token),
            issued_by=issued_by,
            remark=remark,
        )
        self.db.add(grant)
        self.db.flush()
        return grant, raw_token

    def get(self, grant_id: int, tenant_id: int) -> ExternalAuditGrant:
        grant = (
            self.db.query(ExternalAuditGrant)
            .filter(
                ExternalAuditGrant.id == grant_id,
                ExternalAuditGrant.tenant_id == tenant_id,
            )
            .first()
        )
        if not grant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="授权不存在")
        self._refresh_status(grant)
        return grant

    def list_grants(
        self,
        tenant_id: int,
        *,
        offset: int = 0,
        limit: int = 20,
        keyword: Optional[str] = None,
        status_filter: Optional[str] = None,
        intermediary_type: Optional[str] = None,
    ) -> Tuple[List[ExternalAuditGrant], int]:
        query = self.db.query(ExternalAuditGrant).filter(
            ExternalAuditGrant.tenant_id == tenant_id
        )
        query = apply_keyword_filter(
            query,
            ExternalAuditGrant,
            keyword,
            ["grant_no", "org_name", "visitor_name", "visitor_email"],
        )
        if status_filter:
            query = query.filter(ExternalAuditGrant.status == status_filter)
        if intermediary_type:
            query = query.filter(ExternalAuditGrant.intermediary_type == intermediary_type)
        total = query.count()
        items = (
            apply_pagination(query.order_by(ExternalAuditGrant.id.desc()), offset, limit)
            .all()
        )
        for g in items:
            self._refresh_status(g)
        return items, total

    def extend(
        self,
        grant_id: int,
        tenant_id: int,
        *,
        expires_at: Optional[datetime] = None,
        extra_days: Optional[int] = None,
    ) -> ExternalAuditGrant:
        grant = self.get(grant_id, tenant_id)
        if grant.status == "REVOKED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已吊销授权不可延长",
            )
        if expires_at:
            new_expires = expires_at
        else:
            days = max(1, int(extra_days or 30))
            base = max(grant.expires_at, datetime.now())
            new_expires = base + timedelta(days=days)
        if new_expires <= grant.effective_at:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="新的到期时间无效",
            )
        grant.expires_at = new_expires
        if grant.status == "EXPIRED" and new_expires > datetime.now():
            grant.status = "ACTIVE"
        self.db.flush()
        return grant

    def revoke(
        self,
        grant_id: int,
        tenant_id: int,
        *,
        revoked_by: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> ExternalAuditGrant:
        grant = self.get(grant_id, tenant_id)
        if grant.status == "REVOKED":
            return grant
        grant.status = "REVOKED"
        grant.revoked_at = datetime.now()
        grant.revoked_by = revoked_by
        grant.revoke_reason = reason
        self.db.flush()
        return grant

    def update_scopes_and_mask(
        self,
        grant_id: int,
        tenant_id: int,
        *,
        scopes: Optional[List[str]] = None,
        mask_level: Optional[str] = None,
        watermark_template: Optional[str] = None,
    ) -> ExternalAuditGrant:
        grant = self.get(grant_id, tenant_id)
        if grant.status == "REVOKED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已吊销授权不可调整",
            )
        if scopes is not None:
            grant.scopes_json = json.dumps(self._parse_scopes(scopes), ensure_ascii=False)
        if mask_level is not None:
            if mask_level not in MASK_LEVELS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"不支持的脱敏级别: {mask_level}",
                )
            grant.mask_level = mask_level
        if watermark_template is not None:
            grant.watermark_template = watermark_template
        self.db.flush()
        return grant

    def find_by_token(
        self, raw_token: str, tenant_id: Optional[int] = None
    ) -> Optional[ExternalAuditGrant]:
        """按令牌哈希查找授权。

        token_hash 全局唯一；若调用方已知租户则叠加 tenant_id 过滤。
        """
        if not raw_token:
            return None
        digest = hash_token(raw_token)
        query = self.db.query(ExternalAuditGrant).filter(
            ExternalAuditGrant.token_hash == digest
        )
        if tenant_id is not None:
            query = query.filter(ExternalAuditGrant.tenant_id == tenant_id)
        grant = query.first()
        if grant is None or grant.tenant_id is None:
            return None
        self._refresh_status(grant)
        return grant

    def scopes_of(self, grant: ExternalAuditGrant) -> List[str]:
        try:
            data = json.loads(grant.scopes_json or "[]")
        except json.JSONDecodeError:
            return []
        return [str(s) for s in data] if isinstance(data, list) else []

    def dashboard_summary(self, tenant_id: int) -> Dict[str, Any]:
        now = datetime.now()
        week_ago = now - timedelta(days=7)
        soon = now + timedelta(days=7)
        grants = (
            self.db.query(ExternalAuditGrant)
            .filter(ExternalAuditGrant.tenant_id == tenant_id)
            .all()
        )
        for g in grants:
            self._refresh_status(g)
        active = [g for g in grants if g.status == "ACTIVE" and g.effective_at <= now < g.expires_at]
        expiring = [
            g
            for g in active
            if g.expires_at <= soon
        ]
        logs = (
            self.db.query(ExternalAuditAccessLog)
            .filter(
                ExternalAuditAccessLog.tenant_id == tenant_id,
                ExternalAuditAccessLog.created_at >= week_ago,
            )
            .all()
        )
        access_count = sum(1 for x in logs if x.action in {"VIEW", "DOWNLOAD", "EXPORT"})
        export_count = sum(1 for x in logs if x.action == "EXPORT")
        blocked_count = sum(1 for x in logs if x.blocked)
        return {
            "active_grants": len(active),
            "access_last_7d": access_count,
            "exports_last_7d": export_count,
            "blocked_last_7d": blocked_count,
            "expiring_within_7d": len(expiring),
        }
