# -*- coding: utf-8 -*-
"""
项目数据流通服务测试

测试 ProjectDataFlowService 的核心功能
"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock

import pytest
from sqlalchemy.orm import Session
from decimal import Decimal


class TestProjectDataFlowService:
    """项目数据流通服务测试类"""

    @pytest.fixture
    def mock_db_session(self):
        """创建模拟的数据库会话"""
        db = Mock(spec=Session)
        db.query = Mock(return_value=Mock())
        db.add = Mock()
        db.commit = Mock()
        db.flush = Mock()
        return db

    @pytest.fixture
    def service(self, mock_db_session):
        """创建项目数据流通服务实例"""
        from app.services.project_data_flow_service import ProjectDataFlowService

        return ProjectDataFlowService(mock_db_session)

    def test_create_work_orders_from_wbs_project_not_found(
        self, service, mock_db_session
    ):
        """测试项目不存在时返回错误"""
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = None
        mock_db_session.query.return_value = mock_query

        # 执行测试
        result = service.create_work_orders_from_wbs(project_id=999)

        # 验证结果
        assert "error" in result
        assert result["error"] == "项目不存在"

    def test_create_work_orders_from_wbs_uses_current_task_and_work_order_models(
        self, service, mock_db_session
    ):
        """从当前项目任务模型生成生产工单，并写入真实 WorkOrder 字段"""
        from app.models.progress import Task
        from app.models.project import Project
        from app.models.production import WorkOrder

        project = SimpleNamespace(id=42, project_code="PRJ-42")
        task = SimpleNamespace(
            id=11,
            task_code="T-001",
            task_name="总装调试",
            stage="S5",
            plan_start=date(2026, 6, 8),
            plan_end=date(2026, 6, 12),
        )
        added = []

        def query(model):
            query_mock = MagicMock()
            if model is Project:
                query_mock.filter.return_value.first.return_value = project
            elif model is Task:
                query_mock.filter.return_value.all.return_value = [task]
            elif model is WorkOrder:
                query_mock.filter.return_value.first.return_value = None
            else:
                raise AssertionError(f"unexpected model queried: {model}")
            return query_mock

        mock_db_session.query.side_effect = query
        mock_db_session.add.side_effect = added.append

        result = service.create_work_orders_from_wbs(project_id=42)

        assert result == {
            "project_id": 42,
            "created_count": 1,
            "skipped_count": 0,
            "created_orders": ["WO-PRJ-42-T-001"],
        }
        assert len(added) == 1
        work_order = added[0]
        assert isinstance(work_order, WorkOrder)
        assert work_order.project_id == 42
        assert work_order.work_order_no == "WO-PRJ-42-T-001"
        assert work_order.task_name == "总装调试"
        assert work_order.task_type == "ASSEMBLY"
        assert work_order.plan_start_date == date(2026, 6, 8)
        assert work_order.plan_end_date == date(2026, 6, 12)
        assert "source_task_id" not in work_order.__dict__

    @pytest.fixture
    def flow(self):
        """用独立内存表核验查询条件、单据关联和重复执行。"""
        from sqlalchemy import create_engine
        from app.models.base import Base
        from app.models.acceptance import AcceptanceOrder
        from app.models.after_sales import AfterSalesMaintenance, AfterSalesWarranty
        from app.models.inventory_tracking import MaterialStock
        from app.models.material import BomHeader, BomItem
        from app.models.project import Machine, Project
        from app.models.purchase import (
            PurchaseOrder,
            PurchaseOrderItem,
            PurchaseRequest,
            PurchaseRequestItem,
        )
        from app.services.project_data_flow_service import ProjectDataFlowService

        engine = create_engine("sqlite://")
        tables = [
            model.__table__
            for model in (
                Project,
                Machine,
                AcceptanceOrder,
                AfterSalesMaintenance,
                AfterSalesWarranty,
                MaterialStock,
                BomHeader,
                BomItem,
                PurchaseOrder,
                PurchaseOrderItem,
                PurchaseRequest,
                PurchaseRequestItem,
            )
        ]
        Base.metadata.create_all(engine, tables=tables)
        with Session(engine) as db:
            db.add(
                Project(
                    id=42,
                    project_code="PJ42",
                    project_name="移交测试",
                    customer_id=100,
                    stage="S9",
                    status="ST30",
                    warranty_start_date=date(2026, 8, 1),
                    actual_end_date=date(2026, 7, 20),
                )
            )
            db.add(
                AcceptanceOrder(
                    project_id=42,
                    order_no="F-42",
                    acceptance_type="FINAL",
                    status="COMPLETED",
                    overall_result="PASSED",
                )
            )
            db.commit()
            yield ProjectDataFlowService(db)
        engine.dispose()

    def test_transfer_to_after_sales_success(self, flow):
        result = flow.transfer_to_after_sales(42)
        assert result["project_id"] == 42
        assert result["warranty_created"] is True
        assert result["maintenance_created"] == 4
        assert result["maintenance_records"] == [f"{n} 个月保养" for n in (1, 3, 6, 12)]

    def test_transfer_to_after_sales_project_not_found(self, flow):
        assert flow.transfer_to_after_sales(999) == {"error": "项目不存在"}

    def test_transfer_to_after_sales_schedules_regular_maintenance_from_warranty_start(
        self, flow
    ):
        from app.models.after_sales import AfterSalesMaintenance

        result = flow.transfer_to_after_sales(42)
        assert result["skipped_existing"] == 0
        rows = (
            flow.db.query(AfterSalesMaintenance)
            .order_by(AfterSalesMaintenance.scheduled_date)
            .all()
        )
        assert [item.scheduled_date for item in rows] == [
            date(2026, 9, 1),
            date(2026, 11, 1),
            date(2027, 2, 1),
            date(2027, 8, 1),
        ]
        assert all(item.project_id == 42 and item.customer_id == 100 for item in rows)
        assert all(item.maintenance_type == "REGULAR" for item in rows)

    def test_transfer_to_after_sales_does_not_duplicate_regular_maintenance(self, flow):
        from app.models.after_sales import AfterSalesMaintenance

        first = flow.transfer_to_after_sales(42)
        result = flow.transfer_to_after_sales(42)
        assert result["warranty_id"] == first["warranty_id"]
        assert result["maintenance_created"] == 0
        assert result["maintenance_records"] == []
        assert result["skipped_existing"] == 4
        assert flow.db.query(AfterSalesMaintenance).count() == 4

    def test_create_purchase_requests_from_bom_no_bom(self, flow):
        assert (
            "无已发布的有效 BOM" in flow.create_purchase_requests_from_bom(42)["error"]
        )

    @pytest.fixture
    def stocked_bom(self, flow):
        from app.models.inventory_tracking import MaterialStock
        from app.models.material import BomHeader, BomItem

        flow.db.add(
            BomHeader(
                id=501,
                project_id=42,
                bom_no="BOM-501",
                bom_name="测试",
                status="RELEASED",
                is_latest=True,
            )
        )
        flow.db.add(
            BomItem(
                id=9001,
                bom_id=501,
                item_no=1,
                material_id=1001,
                material_code="M-001",
                material_name="伺服电机",
                specification="750W",
                unit="台",
                quantity=5,
                unit_price=1200,
                required_date=date(2026, 6, 20),
            )
        )
        flow.db.add(
            MaterialStock(
                tenant_id=1,
                material_id=1001,
                material_code="M-001",
                material_name="伺服电机",
                location="测试库",
                quantity=2,
                available_quantity=2,
            )
        )
        flow.db.commit()
        return flow

    def test_create_purchase_requests_from_bom_writes_required_item_fields(
        self, stocked_bom
    ):
        from app.models.purchase import PurchaseRequest, PurchaseRequestItem

        flow = stocked_bom
        result = flow.create_purchase_requests_from_bom(42)
        request = flow.db.query(PurchaseRequest).one()
        request_item = flow.db.query(PurchaseRequestItem).one()
        assert result["project_id"] == request.project_id == 42
        assert result["request_id"] == request.id == request_item.request_id
        assert result["total_materials"] == result["items_with_net_demand"] == 1
        assert request.source_type == "BOM"
        assert request.source_id == 501
        assert request_item.bom_item_id == 9001
        assert request_item.material_id == 1001
        assert request_item.material_code == "M-001"
        assert request_item.material_name == "伺服电机"
        assert request_item.specification == "750W"
        assert request_item.unit == "台"
        assert request_item.quantity == Decimal("3")
        assert request_item.unit_price == Decimal("1200")
        assert request_item.amount == request.total_amount == Decimal("3600")
        assert request_item.required_date == date(2026, 6, 20)

    def test_create_purchase_requests_from_bom_returns_existing_request(
        self, stocked_bom
    ):
        from app.models.purchase import PurchaseRequest

        flow = stocked_bom
        first = flow.create_purchase_requests_from_bom(42)
        result = flow.create_purchase_requests_from_bom(42)
        assert result == {
            "project_id": 42,
            "request_no": first["request_no"],
            "request_id": first["request_id"],
            "total_materials": 0,
            "items_with_net_demand": 0,
            "skipped_existing": True,
        }
        assert flow.db.query(PurchaseRequest).count() == 1

    def test_create_delivery_schedule_project_not_found(self, service, mock_db_session):
        """测试项目不存在时返回错误"""
        mock_query = MagicMock()
        mock_query.filter.return_value.first.return_value = None
        mock_db_session.query.return_value = mock_query

        # 执行测试
        result = service.create_delivery_schedule_from_project(
            project_id=999, initiator_id=100
        )

        # 验证结果
        assert "error" in result
        assert result["error"] == "项目不存在"

    def test_create_delivery_schedule_from_project_uses_current_milestone_model(
        self, service, mock_db_session
    ):
        """从当前项目里程碑模型生成交付排产计划和任务"""
        from app.models.project import Project, ProjectMilestone
        from app.models.project_delivery import (
            ProjectDeliverySchedule,
            ProjectDeliveryTask,
        )

        project = SimpleNamespace(id=42, project_name="包装线项目")
        milestone = SimpleNamespace(
            id=601,
            milestone_name="FAT 验收",
            planned_date=date(2026, 7, 1),
        )
        added = []

        def query(model):
            query_mock = MagicMock()
            if model is Project:
                query_mock.filter.return_value.first.return_value = project
            elif model is ProjectDeliverySchedule:
                query_mock.filter.return_value.first.return_value = None
            elif model is ProjectMilestone:
                query_mock.filter.return_value.order_by.return_value.all.return_value = [
                    milestone
                ]
            else:
                raise AssertionError(f"unexpected model queried: {model}")
            return query_mock

        def flush():
            for item in added:
                if isinstance(item, ProjectDeliverySchedule):
                    item.id = 800

        mock_db_session.query.side_effect = query
        mock_db_session.add.side_effect = added.append
        mock_db_session.flush.side_effect = flush

        result = service.create_delivery_schedule_from_project(
            project_id=42, initiator_id=100
        )

        assert result["project_id"] == 42
        assert result["schedule_id"] == 800
        assert result["tasks_created"] == 1

        schedule = next(
            item for item in added if isinstance(item, ProjectDeliverySchedule)
        )
        assert schedule.schedule_name == "包装线项目 - 交付排产计划"
        assert schedule.project_id == 42
        assert schedule.initiator_id == 100
        assert schedule.is_active is True

        task = next(item for item in added if isinstance(item, ProjectDeliveryTask))
        assert task.schedule_id == 800
        assert task.task_no == "T001"
        assert task.task_type == "PRODUCTION"
        assert task.task_name == "FAT 验收"
        assert task.planned_start == date(2026, 7, 1)
        assert task.planned_end == date(2026, 7, 1)

    def test_create_delivery_schedule_returns_existing_active_schedule(
        self, service, mock_db_session
    ):
        """已有当前交付排产计划时不重复创建"""
        from app.models.project import Project
        from app.models.project_delivery import ProjectDeliverySchedule

        project = SimpleNamespace(id=42, project_name="包装线项目")
        existing_schedule = SimpleNamespace(
            id=800,
            schedule_no="PDS-2026-042",
            project_id=42,
            is_active=True,
        )

        def query(model):
            query_mock = MagicMock()
            if model is Project:
                query_mock.filter.return_value.first.return_value = project
            elif model is ProjectDeliverySchedule:
                query_mock.filter.return_value.first.return_value = existing_schedule
            else:
                raise AssertionError(f"unexpected model queried: {model}")
            return query_mock

        mock_db_session.query.side_effect = query

        result = service.create_delivery_schedule_from_project(
            project_id=42, initiator_id=100
        )

        assert result == {
            "project_id": 42,
            "schedule_id": 800,
            "schedule_no": "PDS-2026-042",
            "tasks_created": 0,
            "skipped_existing": True,
        }
        mock_db_session.add.assert_not_called()
        mock_db_session.commit.assert_not_called()
