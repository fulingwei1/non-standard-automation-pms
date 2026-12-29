# -*- coding: utf-8 -*-
"""Supplier Schema 测试"""

import pytest
from pydantic import ValidationError

from app.schemas.material import SupplierCreate, SupplierUpdate


class TestSupplierSchema:
    """供应商 Schema 验证"""

    def test_supplier_create_valid(self):
        schema = SupplierCreate(supplier_code="SUP001", supplier_name="测试供应商")
        assert schema.supplier_code == "SUP001"
        assert schema.supplier_name == "测试供应商"

    def test_supplier_required_fields(self):
        with pytest.raises(ValidationError):
            SupplierCreate()

    def test_supplier_update(self):
        schema = SupplierUpdate(supplier_name="新名称", status="ACTIVE")
        assert schema.supplier_name == "新名称"
        assert schema.status == "ACTIVE"

    def test_supplier_optional_fields(self):
        schema = SupplierUpdate()
        assert schema.supplier_name is None

    def test_supplier_extra_fields_ignored(self):
        schema = SupplierCreate(
            supplier_code="SUP002", supplier_name="供应商B", extra_field="ignored"
        )
        assert schema.supplier_code == "SUP002"
        assert not hasattr(schema, "extra_field")
