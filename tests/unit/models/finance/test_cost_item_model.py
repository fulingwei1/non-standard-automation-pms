# -*- coding: utf-8 -*-
"""CostBreakdown Model 测试（原 CostItem 已迁移为成本分解明细）"""

from decimal import Decimal

from app.models.bom.cost_breakdown import CostBreakdown


class TestCostItemModel:
    """成本分解明细模型测试"""

    def _make_item(self, project_id, name="机架"):
        return CostBreakdown(
            project_id=project_id,
            cost_category="MECHANICAL",
            item_name=name,
            quantity=Decimal("1"),
            unit_price=Decimal("100.00"),
            estimated_amount=Decimal("100.00"),
        )

    def test_create_costitem(self, db_session, sample_project):
        obj = self._make_item(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        db_session.refresh(obj)
        assert obj.id is not None
        assert obj.item_name == "机架"

    def test_query_costitem(self, db_session, sample_project):
        db_session.add(self._make_item(sample_project.id, "导轨"))
        db_session.commit()
        count = db_session.query(CostBreakdown).filter_by(project_id=sample_project.id).count()
        assert count >= 1

    def test_update_costitem(self, db_session, sample_project):
        obj = self._make_item(sample_project.id)
        db_session.add(obj)
        db_session.commit()
        obj.item_name = "机架-改"
        db_session.commit()
        db_session.refresh(obj)
        assert obj.item_name == "机架-改"

    def test_delete_costitem(self, db_session, sample_project):
        obj = self._make_item(sample_project.id, "待删")
        db_session.add(obj)
        db_session.commit()
        obj_id = obj.id
        db_session.delete(obj)
        db_session.commit()
        deleted = db_session.query(CostBreakdown).filter_by(id=obj_id).first()
        assert deleted is None

    def test_costitem_attributes(self):
        assert CostBreakdown.__tablename__ == "cost_breakdowns"
        assert hasattr(CostBreakdown, "cost_category")
        assert hasattr(CostBreakdown, "item_name")
