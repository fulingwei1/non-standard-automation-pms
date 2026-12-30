# -*- coding: utf-8 -*-
"""Role Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.role import RoleCreate, RoleUpdate


class TestRoleSchema:
    """角色 Schema 验证"""

    def test_role_create_valid(self):
        schema = RoleCreate(role_code="PM", role_name="项目经理")
        assert schema.role_code == "PM"
        assert schema.data_scope == "OWN"

    def test_role_required_fields(self):
        with pytest.raises(ValidationError):
            RoleCreate()

    def test_role_update(self):
        schema = RoleUpdate(role_name="高级项目经理", is_active=True)
        assert schema.role_name == "高级项目经理"

    def test_role_optional_fields(self):
        schema = RoleUpdate()
        assert schema.role_name is None

    def test_role_code_constraint(self):
        with pytest.raises(ValidationError):
            RoleCreate(role_code="", role_name="空编码")
