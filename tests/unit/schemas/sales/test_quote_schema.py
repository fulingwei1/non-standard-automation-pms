# -*- coding: utf-8 -*-
"""Quote Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.sales import QuoteCreate, QuoteUpdate


class TestQuoteSchema:
    """报价 Schema 验证"""

    def test_quote_create_valid(self):
        schema = QuoteCreate(customer_name="客户A", quote_name="测试报价")
        assert schema.customer_name == "客户A"
        assert schema.quote_name == "测试报价"
        assert schema.currency == "CNY"

    def test_quote_required_fields(self):
        with pytest.raises(ValidationError):
            QuoteCreate()

    def test_quote_update(self):
        schema = QuoteUpdate(quote_name="更新报价", currency="USD")
        assert schema.quote_name == "更新报价"
        assert schema.currency == "USD"

    def test_quote_optional_fields(self):
        schema = QuoteUpdate()
        assert schema.quote_name is None
