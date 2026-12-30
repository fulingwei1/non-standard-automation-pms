# -*- coding: utf-8 -*-
"""Lead Model 测试"""

from uuid import uuid4

from app.models.sales.leads import Lead


class TestLeadModel:
    """线索模型测试"""

    def _make_lead(self, code=None):
        return Lead(
            lead_code=code or f"LD-{uuid4().hex[:8].upper()}",
            customer_name="测试客户",
            status="NEW",
        )

    def test_create_lead(self, db_session):
        obj = self._make_lead()
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None

    def test_query_lead(self, db_session):
        db_session.add(self._make_lead())
        db_session.commit()
        assert db_session.query(Lead).count() >= 1

    def test_update_lead(self, db_session):
        obj = self._make_lead()
        db_session.add(obj)
        db_session.commit()
        obj.status = "CONTACTED"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.status == "CONTACTED"

    def test_delete_lead(self, db_session):
        obj = self._make_lead()
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        assert db_session.query(Lead).filter_by(id=obj_id).first() is None

    def test_lead_attributes(self):
        assert Lead.__tablename__ == "leads"
        assert hasattr(Lead, "lead_code")
