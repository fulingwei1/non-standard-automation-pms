# -*- coding: utf-8 -*-
"""Contract Schema 测试"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.sales import ContractCreate, ContractUpdate


class TestContractSchema:
    """合同 Schema 验证"""

    def test_contract_create_valid(self):
        schema = ContractCreate(
            customer_id=1, opportunity_id=2, contract_amount=Decimal("1000.00")
        )
        assert schema.customer_id == 1
        assert schema.opportunity_id == 2
        assert schema.contract_amount == Decimal("1000.00")

    def test_contract_amount_alias(self):
        schema = ContractCreate(total_amount=Decimal("2000.00"))
        assert schema.contract_amount == Decimal("2000.00")

    def test_contract_update(self):
        schema = ContractUpdate(contract_name="更新合同")
        assert schema.contract_name == "更新合同"

    def test_contract_optional_fields(self):
        schema = ContractUpdate()
        assert schema.contract_name is None

    def test_contract_invalid_amount_type(self):
        with pytest.raises(ValidationError):
            ContractCreate(contract_amount="not-a-number")
