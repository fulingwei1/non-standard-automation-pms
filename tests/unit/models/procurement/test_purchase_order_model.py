# -*- coding: utf-8 -*-
"""PurchaseOrder Model 测试"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.models.purchase import PurchaseOrder


class TestPurchaseOrderModel:
    """采购订单模型测试"""

    def _make_order(self, vendor_id, project_id=None):
        return PurchaseOrder(
            order_no=f"PO-{uuid4().hex[:8].upper()}",
            supplier_id=vendor_id,
            project_id=project_id,
            order_date=date.today(),
            total_amount=Decimal("1000.00"),
            status="DRAFT",
        )

    def test_create_purchaseorder(self, db_session, sample_vendor, sample_project):
        obj = self._make_order(sample_vendor.id, sample_project.id)
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None

    def test_query_purchaseorder(self, db_session, sample_vendor):
        db_session.add(self._make_order(sample_vendor.id))
        db_session.commit()
        assert db_session.query(PurchaseOrder).count() >= 1

    def test_update_purchaseorder(self, db_session, sample_vendor):
        obj = self._make_order(sample_vendor.id)
        db_session.add(obj)
        db_session.commit()
        obj.status = "APPROVED"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.status == "APPROVED"

    def test_delete_purchaseorder(self, db_session, sample_vendor):
        obj = self._make_order(sample_vendor.id)
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        assert db_session.query(PurchaseOrder).filter_by(id=obj_id).first() is None

    def test_purchaseorder_attributes(self):
        assert PurchaseOrder.__tablename__ == "purchase_orders"
        assert hasattr(PurchaseOrder, "order_no")
