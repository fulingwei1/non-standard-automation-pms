# -*- coding: utf-8 -*-
"""外部审计授权：签发哈希、守卫拦截、脱敏、导出水印、租户隔离。"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.external_audit import ExternalAuditAccessLog, ExternalAuditGrant
from app.services.external_audit.access_log import ExternalAuditAccessLogService
from app.services.external_audit.grant_service import ExternalAuditGrantService
from app.services.external_audit.guard import ExternalAuditGuard
from app.services.external_audit.masking import (
    mask_bank_card,
    mask_id_card,
    mask_person_name,
    mask_phone,
    mask_record,
    mask_salary,
)
from app.services.external_audit.portal import (
    ExternalAuditPortalService,
    build_export_meta,
)
from app.services.external_audit.token import generate_raw_token, hash_token


@pytest.fixture()
def tenant_id() -> int:
    return 1


def _issue(db: Session, tenant_id: int, **kwargs):
    svc = ExternalAuditGrantService(db)
    defaults = dict(
        tenant_id=tenant_id,
        org_name="某会计师事务所",
        intermediary_type="CPA",
        visitor_name="审计员甲",
        visitor_email="cpa@example.com",
        scopes=["revenue", "voucher"],
        mask_level="STANDARD",
        days_valid=30,
    )
    defaults.update(kwargs)
    grant, raw = svc.issue(**defaults)
    db.commit()
    db.refresh(grant)
    return grant, raw


class TestTokenAndIssue:
    def test_hash_not_plaintext(self, db_session: Session, tenant_id: int):
        grant, raw = _issue(db_session, tenant_id)
        assert raw.startswith("eat_")
        assert grant.token_hash == hash_token(raw)
        assert raw not in (grant.token_hash or "")
        assert grant.token_prefix and grant.token_prefix in raw
        # 库中不应出现明文令牌
        assert db_session.query(ExternalAuditGrant).filter_by(id=grant.id).first().token_hash != raw

    def test_generate_token_unique(self):
        a = generate_raw_token()
        b = generate_raw_token()
        assert a != b
        assert hash_token(a) != hash_token(b)


class TestMasking:
    def test_standard_masks(self):
        assert mask_phone("13812345678", "STANDARD") == "138****5678"
        assert mask_id_card("110101199001011234", "STANDARD").startswith("1101")
        assert mask_bank_card("6222021234567890123", "STANDARD").endswith("0123")
        assert mask_person_name("张三", "STANDARD") == "张*"
        assert mask_salary(25000, "STANDARD") == "***,**"

    def test_strict_and_none(self):
        assert mask_phone("13812345678", "STRICT") == "***********"
        assert mask_phone("13812345678", "NONE") == "13812345678"
        row = mask_record(
            {
                "phone": "13987654321",
                "name": "李四",
                "salary": 10000,
                "id_card": "320102198808081234",
            },
            level="STRICT",
        )
        assert row["phone"] == "***********"
        assert row["name"] == "*"
        assert row["salary"] == "***"


class TestGrantLifecycle:
    def test_revoke_and_expire_block(self, db_session: Session, tenant_id: int):
        grant, raw = _issue(db_session, tenant_id)
        svc = ExternalAuditGrantService(db_session)
        svc.revoke(grant.id, tenant_id, reason="测试吊销")
        db_session.commit()
        found = svc.find_by_token(raw)
        assert found is not None
        assert found.status == "REVOKED"

        grant2, raw2 = _issue(
            db_session,
            tenant_id,
            visitor_email="b@example.com",
            expires_at=datetime.now() - timedelta(hours=1),
            effective_at=datetime.now() - timedelta(days=2),
        )
        assert grant2.status in {"ACTIVE", "EXPIRED"}
        refreshed = svc.find_by_token(raw2)
        assert refreshed.status == "EXPIRED"

    def test_extend_and_update_scopes(self, db_session: Session, tenant_id: int):
        grant, _ = _issue(db_session, tenant_id)
        svc = ExternalAuditGrantService(db_session)
        old_exp = grant.expires_at
        extended = svc.extend(grant.id, tenant_id, extra_days=10)
        assert extended.expires_at > old_exp
        updated = svc.update_scopes_and_mask(
            grant.id,
            tenant_id,
            scopes=["inventory", "workpaper"],
            mask_level="STRICT",
        )
        assert "inventory" in updated.scopes_json
        assert updated.mask_level == "STRICT"


class TestGuard:
    def _request(self, method: str, path: str, token: str | None):
        req = MagicMock()
        req.method = method
        req.url.path = path
        headers = {}
        if token:
            headers["X-External-Audit-Token"] = token
            headers["User-Agent"] = "pytest"
        req.headers.get.side_effect = lambda k, default=None: headers.get(k, default)
        req.client = SimpleNamespace(host="127.0.0.1")
        return req

    def test_write_blocked(self, db_session: Session, tenant_id: int):
        grant, raw = _issue(db_session, tenant_id)
        guard = ExternalAuditGuard(db_session)
        req = self._request(
            "POST",
            "/api/v1/system/external-audit/portal/forbidden-write-probe",
            raw,
        )
        with pytest.raises(HTTPException) as exc:
            guard.enforce(req)
        assert exc.value.status_code == 403
        logs = (
            db_session.query(ExternalAuditAccessLog)
            .filter(
                ExternalAuditAccessLog.tenant_id == tenant_id,
                ExternalAuditAccessLog.blocked.is_(True),
            )
            .all()
        )
        assert any(x.action == "WRITE_BLOCKED" for x in logs)
        assert grant.id  # silence unused

    def test_scope_blocked(self, db_session: Session, tenant_id: int):
        _, raw = _issue(db_session, tenant_id, scopes=["revenue"])
        guard = ExternalAuditGuard(db_session)
        req = self._request(
            "GET",
            "/api/v1/system/external-audit/portal/scopes/inventory",
            raw,
        )
        with pytest.raises(HTTPException) as exc:
            guard.enforce(req)
        assert exc.value.status_code == 403

    def test_expired_blocked(self, db_session: Session, tenant_id: int):
        _, raw = _issue(
            db_session,
            tenant_id,
            visitor_email="exp@example.com",
            effective_at=datetime.now() - timedelta(days=10),
            expires_at=datetime.now() - timedelta(days=1),
        )
        guard = ExternalAuditGuard(db_session)
        req = self._request(
            "GET",
            "/api/v1/system/external-audit/portal/summary",
            raw,
        )
        with pytest.raises(HTTPException) as exc:
            guard.enforce(req)
        assert exc.value.status_code == 403


class TestPortalExport:
    def test_export_meta_watermark(self, db_session: Session, tenant_id: int):
        grant, _ = _issue(db_session, tenant_id)
        meta = build_export_meta(grant)
        assert meta["grant_no"] == grant.grant_no
        assert meta["org_name"] == grant.org_name
        assert meta["visitor_name"] == grant.visitor_name
        assert "exported_at" in meta
        assert grant.grant_no in meta["watermark"]

        content, media, filename = ExternalAuditPortalService(db_session).export_scope(
            grant, "revenue", fmt="json"
        )
        text = content.decode("utf-8")
        assert grant.grant_no in text
        assert '"meta"' in text
        assert filename.endswith(".json")
        assert "json" in media

        csv_content, csv_media, _ = ExternalAuditPortalService(db_session).export_scope(
            grant, "revenue", fmt="csv"
        )
        csv_text = csv_content.decode("utf-8-sig")
        assert f"# grant_no={grant.grant_no}" in csv_text
        assert "csv" in csv_media


def _ensure_tenant(db: Session, tenant_id: int, code: str) -> int:
    from app.models.tenant import Tenant

    existing = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if existing:
        return existing.id
    row = Tenant(
        id=tenant_id,
        tenant_code=code,
        tenant_name=f"外部审计测试租户 {code}",
        status="ACTIVE",
    )
    db.add(row)
    db.flush()
    return row.id


class TestTenantIsolation:
    def test_cross_tenant_get_denied(self, db_session: Session):
        grant, _ = _issue(db_session, tenant_id=1, visitor_email="t1@example.com")
        svc = ExternalAuditGrantService(db_session)
        with pytest.raises(HTTPException) as exc:
            svc.get(grant.id, tenant_id=99999)
        assert exc.value.status_code == 404

    def test_dashboard_scoped(self, db_session: Session):
        tid1 = _ensure_tenant(db_session, 1, "EAG-T1")
        # 使用动态创建的第二租户，避免硬编码 id=2 在部分库不存在
        from app.models.tenant import Tenant

        other = Tenant(
            tenant_code="EAG-T2",
            tenant_name="外部审计测试租户 EAG-T2",
            status="ACTIVE",
        )
        db_session.add(other)
        db_session.flush()
        tid2 = other.id

        _issue(db_session, tenant_id=tid1, visitor_email="d1@example.com")
        _issue(db_session, tenant_id=tid2, visitor_email="d2@example.com")
        ExternalAuditAccessLogService(db_session).write(
            tenant_id=tid1,
            action="VIEW",
            blocked=False,
            target_path="/x",
        )
        db_session.commit()
        s1 = ExternalAuditGrantService(db_session).dashboard_summary(tid1)
        s2 = ExternalAuditGrantService(db_session).dashboard_summary(tid2)
        assert s1["active_grants"] >= 1
        assert s2["active_grants"] >= 1
        assert s1["access_last_7d"] >= 1
        assert s2["access_last_7d"] == 0


class TestPermissionCodesPresent:
    def test_endpoint_requires_permissions(self):
        from app.api.v1.endpoints import external_audit as mod

        src = open(mod.__file__, encoding="utf-8").read()
        assert "system:external_audit:read" in src
        assert "system:external_audit:write" in src
        assert "system:external_audit:revoke" in src
        assert 'prefix="/system/external-audit"' in src


class TestMiddlewareRouting:
    """真实请求经过全局认证中间件时的外部令牌分流。"""

    PORTAL = "/api/v1/system/external-audit/portal"

    def test_prefix_matches_issued_token(self):
        from app.core.middleware.auth_middleware import EXTERNAL_AUDIT_TOKEN_PREFIX
        from app.services.external_audit.constants import TOKEN_PREFIX

        assert EXTERNAL_AUDIT_TOKEN_PREFIX == TOKEN_PREFIX

    def test_external_token_through_middleware(self, client, db_session: Session, tenant_id: int):
        grant, raw = _issue(db_session, tenant_id, scopes=["revenue"])
        headers = {"X-External-Audit-Token": raw}

        ok = client.get(f"{self.PORTAL}/scopes/revenue", headers=headers)
        assert ok.status_code == 200, ok.text
        assert ok.json()["data"]["scope"] == "revenue"

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            blocked = client.request(method, "/api/v1/projects/", headers=headers)
            assert blocked.status_code == 403, blocked.text
            assert blocked.json()["error_code"] == "EXTERNAL_AUDIT_FORBIDDEN"

        assert client.get(f"{self.PORTAL}/scopes/inventory", headers=headers).status_code == 403
        assert client.get("/api/v1/projects/", headers=headers).status_code == 403
        unknown = {"X-External-Audit-Token": generate_raw_token()}
        assert client.get(f"{self.PORTAL}/me", headers=unknown).status_code == 403

        ExternalAuditGrantService(db_session).revoke(grant.id, tenant_id)
        db_session.commit()
        assert client.get(f"{self.PORTAL}/me", headers=headers).status_code == 403

    def test_non_external_value_keeps_jwt_flow(self, client):
        resp = client.get("/api/v1/projects/", headers={"X-External-Audit-Token": "garbage"})
        assert resp.status_code == 401
        assert resp.json()["error_code"] == "MISSING_TOKEN"
