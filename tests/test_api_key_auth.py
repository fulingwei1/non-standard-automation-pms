# -*- coding: utf-8 -*-
"""API Key 认证工具方法测试，对齐现行 APIKeyAuth 接口。"""

import hashlib
from datetime import datetime, timedelta

from app.core.api_key_auth import APIKeyAuth
from app.models.api_key import APIKey
from app.models.user import User


class TestAPIKeyAuth:
    def test_generate_api_key(self):
        api_key, key_hash = APIKeyAuth.generate_api_key("test")

        assert api_key.startswith("test_")
        assert len(api_key) > 10
        assert key_hash == hashlib.sha256(api_key.encode()).hexdigest()

    def test_generate_api_key_default_prefix(self):
        api_key, _ = APIKeyAuth.generate_api_key()
        assert api_key.startswith("pms_")

    def test_hash_api_key(self):
        api_key = "test_key_12345"
        assert APIKeyAuth.hash_api_key(api_key) == hashlib.sha256(api_key.encode()).hexdigest()

    def test_verify_rejects_unknown_key(self, db):
        assert APIKeyAuth.verify_api_key(db, "pms_missing_key") is None

    def test_verify_accepts_active_unexpired_key(self, db):
        user = User(
            username="api_key_tool_user",
            email="api_key_tool_user@example.com",
            is_active=True,
            password_hash="test_hash_123",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        api_key, key_hash = APIKeyAuth.generate_api_key()
        db.add(
            APIKey(
                name="Tool Key",
                key_hash=key_hash,
                user_id=user.id,
                is_active=True,
                expires_at=datetime.utcnow() + timedelta(days=1),
            )
        )
        db.commit()

        result = APIKeyAuth.verify_api_key(db, api_key)
        assert result is not None
        assert result["user_id"] == user.id

    def test_verify_rejects_expired_key(self, db):
        user = User(
            username="api_key_expired_tool_user",
            email="api_key_expired_tool_user@example.com",
            is_active=True,
            password_hash="test_hash_123",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        api_key, key_hash = APIKeyAuth.generate_api_key()
        db.add(
            APIKey(
                name="Expired Tool Key",
                key_hash=key_hash,
                user_id=user.id,
                is_active=True,
                expires_at=datetime.utcnow() - timedelta(days=1),
            )
        )
        db.commit()

        assert APIKeyAuth.verify_api_key(db, api_key) is None
