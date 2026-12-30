# -*- coding: utf-8 -*-
"""PurchaseRequest Model 测试"""

from decimal import Decimal
from uuid import uuid4

from app.models.purchase import PurchaseRequest


class TestPurchaseRequestModel:
    """采购申请模型测试"""

    def _make_request(self, project_id=None):
        return PurchaseRequest(
            request_no=f"PR-{uuid4().hex[:8].upper()}",
            project_id=project_id,
            request_type="NORMAL",
            total_amount=Decimal("500.00"),
            status="DRAFT",
        )

    def test_create_purchaserequest(self, db_session, sample_project):
        obj = self._make_request(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None

    def test_query_purchaserequest(self, db_session, sample_project):
        db_session.add(self._make_request(sample_project.id))
        db_session.commit()
        assert db_session.query(PurchaseRequest).count() >= 1

    def test_update_purchaserequest(self, db_session, sample_project):
        obj = self._make_request(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        obj.status = "APPROVED"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.status == "APPROVED"

    def test_delete_purchaserequest(self, db_session, sample_project):
        obj = self._make_request(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        assert db_session.query(PurchaseRequest).filter_by(id=obj_id).first() is None

    def test_purchaserequest_attributes(self):
        assert PurchaseRequest.__tablename__ == "purchase_requests"
        assert hasattr(PurchaseRequest, "request_no")
