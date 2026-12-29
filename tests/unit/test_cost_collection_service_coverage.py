# -*- coding: utf-8 -*-
"""
成本自动归集服务单元测试
覆盖: app/services/cost_collection_service.py
"""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_db():
    return MagicMock()


def _make_order(
    project_id=1,
    total_amount=Decimal("1000"),
    tax_amount=Decimal("100"),
    order_no="PO-001",
    order_title="采购订单",
    order_date=None,
    status="RECEIVED",
):
    order = MagicMock()
    order.id = 1
    order.project_id = project_id
    order.total_amount = total_amount
    order.tax_amount = tax_amount
    order.order_no = order_no
    order.order_title = order_title
    order.order_date = order_date or date(2024, 1, 10)
    order.status = status
    order.received_amount = None
    return order


def _make_project(project_id=1, actual_cost=0):
    project = MagicMock()
    project.id = project_id
    project.actual_cost = actual_cost
    project.tenant_id = None
    project.warranty_start_date = None
    return project


def _bind_purchase_db(mock_db, order, existing_cost=None, project=None):
    """按现行采购归集查询链装配 mock：订单、来源成本、收货日、终验切分、项目重算。"""
    project = project or _make_project(project_id=order.project_id or 1)

    def query_side_effect(*entities):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        entity = entities[0] if entities else None
        text = f"{getattr(entity, '__name__', '')} {entity}"
        if "PurchaseOrder" in text:
            q.first.return_value = order
        elif "GoodsReceipt" in text:
            q.scalar.return_value = None
        elif "AcceptanceOrder" in text:
            q.all.return_value = []
            q.first.return_value = None
        elif "ProjectCost" in text:
            q.first.return_value = existing_cost
            q.all.return_value = [existing_cost] if existing_cost else []
            q.scalar.return_value = Decimal("0")
        elif "Project" in text:
            q.first.return_value = project
        else:
            q.first.return_value = None
            q.all.return_value = []
            q.scalar.return_value = None
        return q

    mock_db.query.side_effect = query_side_effect
    return project


# ─── collect_from_purchase_order ──────────────────────────────────────────────


class TestCollectFromPurchaseOrder:
    def test_order_not_found_returns_none(self, mock_db):
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = CostCollectionService.collect_from_purchase_order(mock_db, 999)
        assert result is None

    def test_no_project_id_returns_none(self, mock_db):
        """采购订单未关联项目时不创建成本记录"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_order = _make_order(project_id=None, total_amount=Decimal("5000"))
        _bind_purchase_db(mock_db, mock_order, existing_cost=None)

        result = CostCollectionService.collect_from_purchase_order(mock_db, 1)
        assert result is None

    def test_creates_new_cost_record(self, mock_db):
        """正常创建新成本记录"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_order = _make_order(
            project_id=10,
            order_no="PO-001",
            order_title="测试采购",
            total_amount=Decimal("10000"),
            tax_amount=Decimal("1300"),
            order_date=date(2024, 1, 10),
        )
        mock_project = _make_project(project_id=10, actual_cost=0.0)
        _bind_purchase_db(mock_db, mock_order, existing_cost=None, project=mock_project)

        with patch("app.services.cost.cost_collection_service.ProjectCost") as MockCost:
            mock_cost = MagicMock()
            MockCost.return_value = mock_cost
            result = CostCollectionService.collect_from_purchase_order(
                mock_db, 1, created_by=1, cost_date=date(2024, 1, 10)
            )

        mock_db.add.assert_called()
        MockCost.assert_called_once()
        kwargs = MockCost.call_args.kwargs
        assert kwargs["project_id"] == 10
        assert kwargs["cost_type"] == "MATERIAL"
        assert kwargs["cost_category"] == "PURCHASE"
        assert kwargs["cost_basis"] == "ACTUAL"
        assert kwargs["source_module"] == "PURCHASE"
        assert kwargs["source_type"] == "PURCHASE_ORDER"
        assert kwargs["amount"] == Decimal("10000")
        assert result is mock_cost

    def test_updates_existing_cost_record(self, mock_db):
        """已存在成本记录时应更新"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_order = _make_order(
            project_id=10,
            total_amount=Decimal("12000"),
            tax_amount=Decimal("1560"),
            order_date=date(2024, 1, 10),
        )
        existing_cost = MagicMock()
        existing_cost.amount = Decimal("10000")
        existing_cost.project_id = 10
        mock_project = _make_project(project_id=10)
        _bind_purchase_db(
            mock_db, mock_order, existing_cost=existing_cost, project=mock_project
        )

        result = CostCollectionService.collect_from_purchase_order(mock_db, 1)
        assert result is existing_cost
        assert existing_cost.amount == Decimal("12000")
        assert existing_cost.cost_type == "MATERIAL"
        assert existing_cost.cost_category == "PURCHASE"
        assert existing_cost.cost_basis == "ACTUAL"
        assert existing_cost.source_type == "PURCHASE_ORDER"


# ─── collect_from_outsourcing_order ───────────────────────────────────────────


class TestCollectFromOutsourcingOrder:
    def test_order_not_found_returns_none(self, mock_db):
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = CostCollectionService.collect_from_outsourcing_order(mock_db, 999)
        assert result is None

    def test_no_project_returns_none(self, mock_db):
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_order = MagicMock()
        mock_order.project_id = None
        mock_order.total_amount = Decimal("3000")

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_order,
            None,  # no existing cost
        ]
        result = CostCollectionService.collect_from_outsourcing_order(mock_db, 1)
        assert result is None

    def test_creates_outsourcing_cost(self, mock_db):
        """正常创建外协成本记录"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_order = MagicMock()
        mock_order.project_id = 5
        mock_order.order_no = "OS-001"
        mock_order.order_title = "外协加工"
        mock_order.total_amount = Decimal("8000")
        mock_order.tax_amount = Decimal("800")
        mock_order.order_date = date(2024, 2, 1)

        mock_project = MagicMock()
        mock_project.actual_cost = 0.0

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_order,
            None,  # no existing cost
            mock_project,
        ]
        mock_db.query.return_value.filter.return_value.all.return_value = []

        with patch("app.services.cost.cost_collection_service.ProjectCost") as MockCost:
            mock_cost = MagicMock()
            MockCost.return_value = mock_cost
            result = CostCollectionService.collect_from_outsourcing_order(mock_db, 1)

        mock_db.add.assert_called()


# ─── collect_from_ecn ─────────────────────────────────────────────────────────


class TestCollectFromEcn:
    def test_ecn_not_found_returns_none(self, mock_db):
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = CostCollectionService.collect_from_ecn(mock_db, 999)
        assert result is None

    def test_ecn_no_project_returns_none(self, mock_db):
        """ECN 有成本但无项目ID时返回 None"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_ecn = MagicMock()
        mock_ecn.project_id = None
        mock_ecn.cost_impact = Decimal("5000")

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_ecn,
            None,  # no existing cost
        ]
        result = CostCollectionService.collect_from_ecn(mock_db, 1)
        assert result is None

    def test_ecn_no_cost_returns_none(self, mock_db):
        """ECN 没有变更成本时返回 None"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_ecn = MagicMock()
        mock_ecn.project_id = 3
        mock_ecn.cost_impact = Decimal("0")  # zero cost => returns None

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_ecn,
            None,
        ]
        result = CostCollectionService.collect_from_ecn(mock_db, 1)
        assert result is None


# ─── remove_cost_from_source ──────────────────────────────────────────────────


class TestRemoveCostFromSource:
    def test_source_not_found_returns_false(self, mock_db):
        """来源成本记录不存在时返回 False"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = CostCollectionService.remove_cost_from_source(
            mock_db, "PURCHASE", "PURCHASE_ORDER", 999
        )
        assert result is False

    def test_removes_cost_record(self, mock_db):
        """找到成本记录时删除并返回 True"""
        from app.services.cost.cost_collection_service import CostCollectionService

        mock_cost = MagicMock()
        mock_cost.project_id = 5
        mock_cost.amount = Decimal("5000")

        mock_project = MagicMock()
        mock_project.actual_cost = 5000.0

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_cost,
            mock_project,
        ]

        result = CostCollectionService.remove_cost_from_source(
            mock_db, "PURCHASE", "PURCHASE_ORDER", 1
        )
        assert result is True
        mock_db.delete.assert_called_once_with(mock_cost)
