# -*- coding: utf-8 -*-
"""Vendor（原 Supplier）Model 测试"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.vendor import Vendor


class TestSupplierModel:
    """供应商模型测试，现行模型为 Vendor"""

    def test_create_supplier(self, db_session):
        supplier = Vendor(
            supplier_code="SUP001",
            supplier_name="测试供应商",
            contact_person="张三",
            contact_phone="13800138000",
        )
        db_session.add(supplier)
        db_session.commit()

        assert supplier.id is not None
        assert supplier.supplier_code == "SUP001"
        assert supplier.supplier_name == "测试供应商"
        assert supplier.vendor_type == "MATERIAL"

    def test_supplier_code_unique(self, db_session):
        db_session.add(Vendor(supplier_code="SUP001", supplier_name="供应商1"))
        db_session.commit()
        db_session.add(Vendor(supplier_code="SUP001", supplier_name="供应商2"))
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_supplier_contact_info(self, db_session):
        supplier = Vendor(
            supplier_code="SUP002",
            supplier_name="联系测试",
            contact_person="李四",
            contact_phone="13900139000",
            contact_email="lisi@supplier.com",
            address="上海市浦东新区XXX路",
        )
        db_session.add(supplier)
        db_session.commit()

        assert supplier.contact_person == "李四"
        assert supplier.contact_phone == "13900139000"
        assert supplier.contact_email == "lisi@supplier.com"

    def test_supplier_level(self, db_session):
        supplier = Vendor(
            supplier_code="SUP003", supplier_name="等级测试", supplier_level="A"
        )
        db_session.add(supplier)
        db_session.commit()
        assert supplier.supplier_level == "A"

    def test_supplier_status(self, db_session, sample_supplier):
        sample_supplier.status = "ACTIVE"
        db_session.commit()
        db_session.refresh(sample_supplier)
        assert sample_supplier.status == "ACTIVE"

    def test_supplier_update(self, db_session, sample_supplier):
        sample_supplier.supplier_name = "更新后的供应商"
        sample_supplier.contact_phone = "13900000000"
        db_session.commit()
        db_session.refresh(sample_supplier)
        assert sample_supplier.supplier_name == "更新后的供应商"

    def test_supplier_delete(self, db_session):
        supplier = Vendor(supplier_code="SUP_DEL", supplier_name="待删除")
        db_session.add(supplier)
        db_session.commit()
        sid = supplier.id
        db_session.delete(supplier)
        db_session.commit()
        assert db_session.query(Vendor).filter_by(id=sid).first() is None

    def test_supplier_type(self, db_session):
        supplier = Vendor(
            supplier_code="SUP004",
            supplier_name="类型测试",
            vendor_type="OUTSOURCING",
        )
        db_session.add(supplier)
        db_session.commit()
        assert supplier.vendor_type == "OUTSOURCING"
        assert supplier.is_outsourcing_vendor is True

    def test_supplier_remark(self, db_session):
        remark = "专业的电子元器件供应商，合作5年"
        supplier = Vendor(
            supplier_code="SUP005", supplier_name="描述测试", remark=remark
        )
        db_session.add(supplier)
        db_session.commit()
        assert supplier.remark == remark

    def test_multiple_suppliers(self, db_session):
        db_session.add_all(
            [
                Vendor(supplier_code=f"SUP{i:03d}", supplier_name=f"供应商{i}")
                for i in range(1, 6)
            ]
        )
        db_session.commit()
        assert db_session.query(Vendor).count() >= 5

    def test_supplier_payment_terms(self, db_session):
        supplier = Vendor(
            supplier_code="SUP007",
            supplier_name="付款测试",
            payment_terms="货到付款",
        )
        db_session.add(supplier)
        db_session.commit()
        assert supplier.payment_terms == "货到付款"
