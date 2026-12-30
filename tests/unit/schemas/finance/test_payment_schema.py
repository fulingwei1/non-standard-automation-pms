# -*- coding: utf-8 -*-
"""项目收款计划 Schema 测试"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.project.project_cost import ProjectPaymentPlanCreate, ProjectPaymentPlanUpdate


class TestPaymentSchema:
    """收款计划 Schema 验证"""

    def test_payment_create_valid(self):
        schema = ProjectPaymentPlanCreate(
            project_id=1,
            payment_no=1,
            payment_name="预付款",
            payment_type="ADVANCE",
            planned_amount=Decimal("10000.00"),
        )
        assert schema.payment_name == "预付款"
        assert schema.planned_amount == Decimal("10000.00")

    def test_payment_required_fields(self):
        with pytest.raises(ValidationError):
            ProjectPaymentPlanCreate()

    def test_payment_update(self):
        schema = ProjectPaymentPlanUpdate(status="COMPLETED", actual_amount=Decimal("10000.00"))
        assert schema.status == "COMPLETED"

    def test_payment_optional_fields(self):
        schema = ProjectPaymentPlanUpdate()
        assert schema.status is None
