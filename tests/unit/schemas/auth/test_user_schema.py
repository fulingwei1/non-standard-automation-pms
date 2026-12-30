# -*- coding: utf-8 -*-
"""User Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.auth import UserCreate, UserResponse, UserUpdate


class TestUserSchema:
    """用户 Schema 验证"""

    def test_user_create_valid(self):
        schema = UserCreate(
            username="testuser",
            email="test@example.com",
            password="SecurePass123",
            real_name="测试用户",
        )
        assert schema.username == "testuser"
        assert schema.email == "test@example.com"

    def test_username_required(self):
        with pytest.raises(ValidationError):
            UserCreate(email="test@example.com", password="SecurePass123")

    def test_password_strength(self):
        with pytest.raises(ValidationError):
            UserCreate(username="user1", password="weak")

    def test_username_length(self):
        with pytest.raises(ValidationError):
            UserCreate(username="ab", password="SecurePass123")

    def test_user_update_optional(self):
        schema = UserUpdate(real_name="新名字")
        assert schema.real_name == "新名字"

    def test_user_phone_format(self):
        schema = UserCreate(
            username="user3", password="SecurePass123", phone="13800138000"
        )
        assert schema.phone == "13800138000"

    def test_password_not_in_response(self):
        schema = UserResponse(id=1, username="user5", email="test@example.com")
        assert not hasattr(schema, "password")
        assert schema.username == "user5"
