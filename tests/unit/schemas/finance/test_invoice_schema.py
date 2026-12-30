# -*- coding: utf-8 -*-
"""Invoice Schema 测试"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.sales.invoices import InvoiceCreate, InvoiceUpdate


class TestInvoiceSchema:
    """发票 Schema 验证"""

    def test_invoice_create_valid(self):
        schema = InvoiceCreate(contract_id=1, invoice_amount=Decimal("1000.00"))
        assert schema.contract_id == 1
        assert schema.invoice_amount == Decimal("1000.00")

    def test_invoice_amount_alias(self):
        schema = InvoiceCreate(contract_id=1, amount=Decimal("200.00"))
        assert schema.invoice_amount == Decimal("200.00")

    def test_invoice_required_fields(self):
        with pytest.raises(ValidationError):
            InvoiceCreate()

    def test_invoice_requires_positive_amount(self):
        with pytest.raises(ValidationError):
            InvoiceCreate(contract_id=1)

    def test_invoice_update(self):
        schema = InvoiceUpdate(status="ISSUED", invoice_amount=Decimal("300.00"))
        assert schema.status == "ISSUED"

    def test_invoice_optional_fields(self):
        schema = InvoiceUpdate()
        assert schema.status is None
