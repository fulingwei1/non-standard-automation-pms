# -*- coding: utf-8 -*-
"""Opportunity Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.sales import OpportunityCreate, OpportunityUpdate


class TestOpportunitySchema:
    """商机 Schema 验证"""

    def test_opportunity_create_valid(self):
        schema = OpportunityCreate(customer_id=1, opp_name="测试机会")
        assert schema.customer_id == 1
        assert schema.opp_name == "测试机会"

    def test_opportunity_required_fields(self):
        with pytest.raises(ValidationError):
            OpportunityCreate()

    def test_opportunity_update(self):
        schema = OpportunityUpdate(opp_name="更新机会", stage="PROPOSAL")
        assert schema.opp_name == "更新机会"
        assert schema.stage == "PROPOSAL"

    def test_opportunity_optional_fields(self):
        schema = OpportunityUpdate()
        assert schema.opp_name is None
