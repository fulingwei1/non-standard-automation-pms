# -*- coding: utf-8 -*-
"""Material Schema 测试"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.material import MaterialCreate, MaterialUpdate


class TestMaterialSchema:
    """物料 Schema 验证"""

    def test_material_create_valid(self):
        schema = MaterialCreate(material_name="伺服电机")
        assert schema.material_name == "伺服电机"
        assert schema.unit == "件"

    def test_material_required_fields(self):
        with pytest.raises(ValidationError):
            MaterialCreate()

    def test_material_update(self):
        schema = MaterialUpdate(material_name="更新名称", safety_stock=Decimal("5"))
        assert schema.material_name == "更新名称"
        assert schema.safety_stock == Decimal("5")

    def test_material_optional_fields(self):
        schema = MaterialUpdate()
        assert schema.material_name is None

    def test_material_extra_fields_ignored(self):
        schema = MaterialCreate(material_name="气缸", extra_field="ignored")
        assert schema.material_name == "气缸"
        assert not hasattr(schema, "extra_field")

    def test_material_lead_time_constraint(self):
        with pytest.raises(ValidationError):
            MaterialCreate(material_name="导轨", lead_time_days=-1)
