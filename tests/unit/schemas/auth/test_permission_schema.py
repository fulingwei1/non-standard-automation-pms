# -*- coding: utf-8 -*-
"""Permission Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.auth import DataScopeRuleCreate, PermissionResponse


class TestPermissionSchema:
    """权限相关 Schema 验证"""

    def test_permission_response_valid(self):
        schema = PermissionResponse(
            id=1, permission_code="project:read", permission_name="查看项目"
        )
        assert schema.permission_code == "project:read"
        assert schema.is_active is True

    def test_permission_required_fields(self):
        with pytest.raises(ValidationError):
            PermissionResponse()

    def test_data_scope_rule_create(self):
        schema = DataScopeRuleCreate(
            role_id=1, rule_type="INCLUDE", target_type="PROJECT", target_id=9
        )
        assert schema.role_id == 1
        assert schema.target_id == 9

    def test_data_scope_rule_required_fields(self):
        with pytest.raises(ValidationError):
            DataScopeRuleCreate()
