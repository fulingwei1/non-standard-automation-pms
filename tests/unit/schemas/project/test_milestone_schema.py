# -*- coding: utf-8 -*-
"""Milestone Schema 测试"""

from datetime import date

import pytest
from pydantic import ValidationError

from app.schemas.project import MilestoneCreate, MilestoneUpdate


class TestProjectMilestoneSchema:
    """里程碑 Schema 验证"""

    def test_milestone_create_valid(self):
        schema = MilestoneCreate(
            milestone_code="MS01",
            milestone_name="方案评审",
            planned_date=date(2026, 1, 15),
        )
        assert schema.milestone_code == "MS01"
        assert schema.milestone_type == "CUSTOM"

    def test_milestone_required_fields(self):
        with pytest.raises(ValidationError):
            MilestoneCreate()

    def test_milestone_update(self):
        schema = MilestoneUpdate(status="COMPLETED", completion_note="已完成")
        assert schema.status == "COMPLETED"

    def test_milestone_optional_fields(self):
        schema = MilestoneUpdate()
        assert schema.status is None
