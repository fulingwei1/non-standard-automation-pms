# -*- coding: utf-8 -*-
"""Project Schema 测试"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.project import ProjectCreate, ProjectUpdate


class TestProjectSchema:
    """项目 Schema 验证"""

    def test_project_create_valid(self):
        schema = ProjectCreate(
            project_code="PRJ001",
            project_name="测试项目",
            customer_id=1,
            pm_id=1,
            contract_amount=Decimal("100000.00"),
        )
        assert schema.project_code == "PRJ001"
        assert schema.project_name == "测试项目"

    def test_project_code_required(self):
        with pytest.raises(ValidationError):
            ProjectCreate(project_name="无编码项目", customer_id=1)

    def test_project_name_required(self):
        with pytest.raises(ValidationError):
            ProjectCreate(project_code="PRJ001", customer_id=1)

    def test_project_code_max_length(self):
        with pytest.raises(ValidationError):
            ProjectCreate(project_code="A" * 51, project_name="测试", customer_id=1)

    def test_project_date_range(self):
        start = date.today()
        end = start + timedelta(days=90)
        schema = ProjectCreate(
            project_code="PRJ003",
            project_name="日期测试",
            planned_start_date=start,
            planned_end_date=end,
        )
        assert schema.planned_start_date == start
        assert schema.planned_end_date == end

    def test_project_update_partial(self):
        schema = ProjectUpdate(project_name="更新后的名称")
        assert schema.project_name == "更新后的名称"

    def test_project_optional_fields(self):
        schema = ProjectCreate(project_code="PRJ005", project_name="最小数据")
        assert schema.customer_id is None
        assert schema.contract_amount == Decimal("0")
