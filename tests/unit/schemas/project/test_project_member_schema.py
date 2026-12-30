# -*- coding: utf-8 -*-
"""ProjectMember Schema 测试"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.project import ProjectMemberCreate, ProjectMemberUpdate


class TestProjectMemberSchema:
    """项目成员 Schema 验证"""

    def test_projectmember_create_valid(self):
        schema = ProjectMemberCreate(user_id=1, role_code="DEV")
        assert schema.user_id == 1
        assert schema.role_code == "DEV"
        assert schema.allocation_pct == Decimal("100")

    def test_projectmember_required_fields(self):
        with pytest.raises(ValidationError):
            ProjectMemberCreate()

    def test_projectmember_update(self):
        schema = ProjectMemberUpdate(role_code="PM", allocation_pct=Decimal("50"))
        assert schema.role_code == "PM"
        assert schema.allocation_pct == Decimal("50")

    def test_projectmember_optional_fields(self):
        schema = ProjectMemberUpdate()
        assert schema.role_code is None

    def test_projectmember_allocation_constraint(self):
        with pytest.raises(ValidationError):
            ProjectMemberCreate(user_id=1, role_code="DEV", allocation_pct=Decimal("120"))
