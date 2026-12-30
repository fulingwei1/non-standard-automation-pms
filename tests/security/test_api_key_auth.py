# -*- coding: utf-8 -*-
"""API Key 认证测试"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.api_key_auth import APIKeyAuth
from app.models.api_key import APIKey
from app.models.user import User


def _create_user(db: Session, username: str) -> User:
    user = User(
        username=username,
        email=f"{username}@example.com",
        is_active=True,
        password_hash="test_hash_123",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _store_key(db: Session, user: User, **kwargs) -> tuple[str, APIKey]:
    api_key, key_hash = APIKeyAuth.generate_api_key()
    payload = {
        "name": "Test API Key",
        "key_hash": key_hash,
        "key_prefix": "pms",
        "user_id": user.id,
        "tenant_id": user.tenant_id,
        "is_active": True,
    }
    payload.update(kwargs)
    api_key_obj = APIKey(**payload)
    db.add(api_key_obj)
    db.commit()
    db.refresh(api_key_obj)
    return api_key, api_key_obj


class TestAPIKeyAuth:
    def test_generate_api_key_format(self):
        api_key, key_hash = APIKeyAuth.generate_api_key(prefix="test")

        assert api_key.startswith("test_")
        assert len(api_key) > 10
        assert len(key_hash) == 64

    def test_generate_api_key_unique(self):
        key1, _ = APIKeyAuth.generate_api_key()
        key2, _ = APIKeyAuth.generate_api_key()
        assert key1 != key2

    def test_api_key_hash_consistency(self):
        api_key = "test_api_key_123"
        assert APIKeyAuth.hash_api_key(api_key) == APIKeyAuth.hash_api_key(api_key)

    def test_different_api_key_different_hash(self):
        assert APIKeyAuth.hash_api_key("test_api_key_1") != APIKeyAuth.hash_api_key("test_api_key_2")

    def test_verify_valid_api_key(self, db: Session):
        user = _create_user(db, "api_key_valid_user")
        api_key, _ = _store_key(
            db, user, scopes=["projects:read", "projects:write"], name="Test API Key"
        )

        result = APIKeyAuth.verify_api_key(db, api_key)

        assert result is not None
        assert result["name"] == "Test API Key"
        assert result["user_id"] == user.id
        assert "projects:read" in result["scopes"]
        assert isinstance(result["metadata"], dict)

    def test_verify_invalid_api_key(self, db: Session):
        assert APIKeyAuth.verify_api_key(db, "invalid_api_key") is None

    def test_verify_disabled_api_key(self, db: Session):
        user = _create_user(db, "api_key_disabled_user")
        api_key, _ = _store_key(db, user, name="Disabled Key", is_active=False)

        assert APIKeyAuth.verify_api_key(db, api_key) is None

    def test_verify_expired_api_key(self, db: Session):
        user = _create_user(db, "api_key_expired_user")
        api_key, _ = _store_key(
            db,
            user,
            name="Expired Key",
            expires_at=datetime.utcnow() - timedelta(days=1),
        )

        assert APIKeyAuth.verify_api_key(db, api_key) is None

    def test_verify_api_key_ip_whitelist_allowed(self, db: Session):
        user = _create_user(db, "api_key_ip_ok_user")
        api_key, _ = _store_key(
            db,
            user,
            name="IP Restricted Key",
            allowed_ips=["192.168.1.100", "10.0.0.1"],
        )

        result = APIKeyAuth.verify_api_key(db, api_key, client_ip="192.168.1.100")
        assert result is not None

    def test_verify_api_key_ip_whitelist_denied(self, db: Session):
        user = _create_user(db, "api_key_ip_deny_user")
        api_key, _ = _store_key(
            db, user, name="IP Restricted Key", allowed_ips=["192.168.1.100"]
        )

        assert APIKeyAuth.verify_api_key(db, api_key, client_ip="10.0.0.1") is None

    def test_verify_api_key_updates_usage(self, db: Session):
        user = _create_user(db, "api_key_usage_user")
        api_key, api_key_obj = _store_key(db, user, name="Usage Test Key", usage_count=0)

        APIKeyAuth.verify_api_key(db, api_key)
        db.refresh(api_key_obj)

        assert api_key_obj.usage_count == 1
        assert api_key_obj.last_used_at is not None

    def test_api_key_scopes(self, db: Session):
        user = _create_user(db, "api_key_scope_user")
        scopes = ["projects:read", "users:read"]
        api_key, _ = _store_key(db, user, name="Scoped Key", scopes=scopes)

        result = APIKeyAuth.verify_api_key(db, api_key)
        assert result["scopes"] == scopes

    def test_api_key_no_scopes(self, db: Session):
        user = _create_user(db, "api_key_noscope_user")
        api_key, _ = _store_key(db, user, name="No Scopes Key", scopes=None)

        result = APIKeyAuth.verify_api_key(db, api_key)
        assert result["scopes"] == []
