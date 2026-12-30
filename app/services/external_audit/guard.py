# -*- coding: utf-8 -*-
"""外部审计只读守卫：写方法/越权/过期/吊销一律 403 并记拦截日志。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.models.external_audit import ExternalAuditGrant
from app.services.external_audit.access_log import ExternalAuditAccessLogService
from app.services.external_audit.constants import (
    PORTAL_BASE,
    PORTAL_COMMON_PREFIXES,
    SCOPE_PATH_PREFIXES,
    TOKEN_HEADER,
    WRITE_METHODS,
)
from app.services.external_audit.grant_service import ExternalAuditGrantService


class ExternalAuditGuard:
    def __init__(self, db: Session):
        self.db = db
        self.grants = ExternalAuditGrantService(db)
        self.logs = ExternalAuditAccessLogService(db)

    @staticmethod
    def extract_token(request: Request) -> Optional[str]:
        header = request.headers.get(TOKEN_HEADER) or request.headers.get(
            TOKEN_HEADER.lower()
        )
        if header:
            return header.strip()
        auth = request.headers.get("Authorization") or ""
        if auth.lower().startswith("external-audit "):
            return auth.split(" ", 1)[1].strip()
        return None

    def _client_meta(self, request: Request) -> Tuple[Optional[str], Optional[str]]:
        forwarded = request.headers.get("X-Forwarded-For")
        ip = (forwarded.split(",")[0].strip() if forwarded else None) or (
            request.client.host if request.client else None
        )
        ua = request.headers.get("User-Agent")
        return ip, ua

    def _block(
        self,
        *,
        request: Request,
        action: str,
        reason: str,
        grant: Optional[ExternalAuditGrant] = None,
        tenant_id: Optional[int] = None,
        target_module: Optional[str] = None,
    ) -> None:
        ip, ua = self._client_meta(request)
        tid = tenant_id or (grant.tenant_id if grant else 0) or 0
        if tid:
            self.logs.write(
                tenant_id=tid,
                action=action,
                grant=grant,
                target_module=target_module,
                target_path=str(request.url.path),
                http_method=request.method,
                client_ip=ip,
                user_agent=ua,
                blocked=True,
                block_reason=reason,
            )
            try:
                self.db.commit()
            except Exception:
                self.db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=reason,
        )

    def resolve_active_grant(self, request: Request) -> Optional[ExternalAuditGrant]:
        raw = self.extract_token(request)
        if not raw:
            return None
        grant = self.grants.find_by_token(raw)
        now = datetime.now()
        if not grant:
            # 无法确定 tenant，不写库；由调用方决定是否 403
            return None
        if grant.status == "REVOKED":
            self._block(
                request=request,
                action="AUTH_BLOCKED",
                reason="授权已吊销",
                grant=grant,
            )
        if grant.expires_at <= now or grant.status == "EXPIRED":
            grant.status = "EXPIRED"
            self.db.flush()
            self._block(
                request=request,
                action="AUTH_BLOCKED",
                reason="授权已过期",
                grant=grant,
            )
        if grant.effective_at > now:
            self._block(
                request=request,
                action="AUTH_BLOCKED",
                reason="授权尚未生效",
                grant=grant,
            )
        if grant.status != "ACTIVE":
            self._block(
                request=request,
                action="AUTH_BLOCKED",
                reason=f"授权状态不可用: {grant.status}",
                grant=grant,
            )
        return grant

    def path_allowed(self, grant: ExternalAuditGrant, path: str) -> bool:
        if any(path.startswith(p) for p in PORTAL_COMMON_PREFIXES):
            return True
        scopes = self.grants.scopes_of(grant)
        for scope in scopes:
            for rel in SCOPE_PATH_PREFIXES.get(scope, []):
                full = f"{PORTAL_BASE}{rel}"
                if path.startswith(full):
                    return True
        # 管理端路径不允许外部令牌访问（即使只读）
        if path.startswith(f"{PORTAL_BASE}/portal"):
            return False
        return False

    def enforce(self, request: Request) -> Optional[ExternalAuditGrant]:
        """
        若请求携带外部审计令牌：
        - 写方法 → 403 + 日志
        - 无效/过期/吊销 → 403 + 日志
        - 越出授权范围 → 403 + 日志
        返回有效 grant；无令牌时返回 None。
        """
        raw = self.extract_token(request)
        if not raw:
            return None

        grant = self.grants.find_by_token(raw)
        if not grant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无效的外部审计令牌",
            )

        method = (request.method or "GET").upper()
        path = request.url.path

        if method in WRITE_METHODS:
            self._block(
                request=request,
                action="WRITE_BLOCKED",
                reason="外部审计凭证仅允许只读访问",
                grant=grant,
            )

        # 复用 resolve 校验状态（会在失败时 _block）
        grant = self.resolve_active_grant(request)
        assert grant is not None

        # 非 portal 路径一律拦截（外部凭证不得访问业务写/读 API）
        if not path.startswith(f"{PORTAL_BASE}/portal"):
            self._block(
                request=request,
                action="SCOPE_BLOCKED",
                reason="外部审计凭证不可访问该路径",
                grant=grant,
                target_module="out_of_portal",
            )

        if not self.path_allowed(grant, path):
            self._block(
                request=request,
                action="SCOPE_BLOCKED",
                reason="超出授权核查范围",
                grant=grant,
                target_module="scope",
            )
        return grant

    def require_scope(self, grant: ExternalAuditGrant, scope: str, request: Request) -> None:
        scopes = self.grants.scopes_of(grant)
        if scope not in scopes:
            self._block(
                request=request,
                action="SCOPE_BLOCKED",
                reason=f"未授权核查范围: {scope}",
                grant=grant,
                target_module=scope,
            )
