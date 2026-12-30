# -*- coding: utf-8 -*-
"""Customer Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.project import CustomerCreate, CustomerUpdate


class TestCustomerSchema:
    """客户 Schema 验证"""

    def test_customer_create_valid(self):
        schema = CustomerCreate(customer_name="测试客户", customer_code="CUST001")
        assert schema.customer_name == "测试客户"
        assert schema.customer_code == "CUST001"

    def test_customer_name_required(self):
        with pytest.raises(ValidationError):
            CustomerCreate(customer_code="CUST001")

    def test_customer_contact_info(self):
        schema = CustomerCreate(
            customer_name="联系测试",
            contact_person="张三",
            contact_phone="13900139000",
            contact_email="zhang@example.com",
        )
        assert schema.contact_person == "张三"

    def test_customer_update_partial(self):
        schema = CustomerUpdate(customer_name="更新后的名称")
        assert schema.customer_name == "更新后的名称"
