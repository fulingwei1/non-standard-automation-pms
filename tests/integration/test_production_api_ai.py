# -*- coding: utf-8 -*-
"""
生产管理模块 API 集成测试

真实路由前缀是 /api/v1/production（app/api/v1/api.py:110 以 prefix="/production" 挂载生产模块）。
原文件 docstring 写的「实际路由前缀: ""」是错的，5 条用例因此 404。

已实现（本文件写真断言）：
- GET  /production/workshops                     车间列表（分页 items/total/page/page_size/pages）
- POST /production/workshops                     创建车间（裸对象，含 id）
- GET  /production/workshops/{id}                车间详情（裸对象）
- GET  /production/workshops/{id}/capacity       车间产能（含 worker_count / capacity_hours）
- GET  /production/workshops/{id}/workstations   工位列表（裸数组）
- POST /production/workshops/{id}/workstations   创建工位（裸对象，status=IDLE）
- GET  /production/workshops/{id}/task-board     任务看板
- GET  /production/workstations/{id}/status      工位状态
- GET  /production/production-plans              生产计划列表（/production/plans 是同一处理函数的别名）
- GET  /production/production-plans/{id}         生产计划详情
- GET  /production/work-orders                   工单列表
- POST /production/work-orders                   创建工单（裸对象，含 id / work_order_no）
- GET  /production/work-orders/{id}              工单详情
- GET  /production/work-reports                  报工列表
- GET  /production/work-reports/my               我的报工（当前用户未关联工人时 400）
- GET  /production/dashboard                     生产仪表板（统一响应，业务数据在 data）

资源不存在时统一 404，文案分别是「车间不存在」「工位不存在」「工单不存在」「生产计划不存在」。
"""

import uuid
from datetime import date, timedelta

import pytest

from tests.integration.api_test_helper import APITestHelper

PRODUCTION_BASE = "/production"


def _workshop_payload(**overrides):
    payload = {
        "workshop_code": f"WS-{uuid.uuid4().hex[:8]}",
        "workshop_name": "机械加工车间",
        "workshop_type": "MACHINING",
        "location": "一楼东区",
        "description": "主要进行机架、面板等机械件加工",
    }
    payload.update(overrides)
    return payload


def _workstation_payload(**overrides):
    payload = {
        "workstation_code": f"WST-{uuid.uuid4().hex[:8]}",
        "workstation_name": "装配工位",
        "workstation_type": "ASSEMBLY",
    }
    payload.update(overrides)
    return payload


@pytest.mark.integration
class TestProductionWorkshopsAPI:
    """车间管理 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session

    def _create_workshop(self) -> dict:
        response = self.helper.post(
            f"{PRODUCTION_BASE}/workshops", _workshop_payload(), resource_type="workshop"
        )
        return self.helper.assert_success(response)

    def test_get_workshops_list(self):
        """测试获取车间列表"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops",
            params={"page": 1, "page_size": 20},
            resource_type="workshops_list",
        )

        data = self.helper.assert_success(response)
        for key in ("items", "total", "page", "page_size", "pages"):
            assert key in data
        assert isinstance(data["items"], list)
        assert data["page"] == 1
        assert data["page_size"] == 20

    def test_create_workshop(self):
        """测试创建车间"""
        payload = _workshop_payload()
        response = self.helper.post(
            f"{PRODUCTION_BASE}/workshops", payload, resource_type="workshop"
        )

        data = self.helper.assert_success(response)
        assert data["id"]
        assert data["workshop_code"] == payload["workshop_code"]
        assert data["workshop_name"] == payload["workshop_name"]
        assert data["workshop_type"] == payload["workshop_type"]

    def test_get_workshop_detail(self):
        """测试获取车间详情"""
        workshop = self._create_workshop()

        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/{workshop['id']}",
            resource_type=f"workshop_{workshop['id']}",
        )
        data = self.helper.assert_success(response)
        assert data["id"] == workshop["id"]
        assert data["workshop_code"] == workshop["workshop_code"]

        # 不存在的车间：404「车间不存在」
        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/999999", resource_type="workshop_missing"
        )
        assert response["status_code"] == 404
        assert "车间不存在" in response["text"]

    def test_get_workshop_capacity(self):
        """测试获取车间产能"""
        workshop = self._create_workshop()

        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/{workshop['id']}/capacity",
            resource_type=f"workshop_{workshop['id']}_capacity",
        )
        data = self.helper.assert_success(response)
        assert data["workshop_id"] == workshop["id"]
        for key in ("worker_count", "capacity_hours", "plan_hours", "actual_hours"):
            assert key in data

    def test_get_workshop_task_board(self):
        """测试获取车间任务看板"""
        workshop = self._create_workshop()

        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/{workshop['id']}/task-board",
            resource_type=f"workshop_{workshop['id']}_task_board",
        )
        data = self.helper.assert_success(response)
        assert data["workshop_id"] == workshop["id"]
        for key in ("workstations", "work_orders", "workers"):
            assert key in data


@pytest.mark.integration
class TestProductionWorkstationsAPI:
    """工位管理 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session

    def _create_workshop_with_workstation(self):
        workshop = self.helper.assert_success(
            self.helper.post(f"{PRODUCTION_BASE}/workshops", _workshop_payload())
        )
        workstation = self.helper.assert_success(
            self.helper.post(
                f"{PRODUCTION_BASE}/workshops/{workshop['id']}/workstations",
                _workstation_payload(),
            )
        )
        return workshop, workstation

    def test_get_workstations_list(self):
        """测试获取工位列表"""
        workshop, workstation = self._create_workshop_with_workstation()

        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/{workshop['id']}/workstations",
            resource_type=f"workshop_{workshop['id']}_workstations",
        )
        data = self.helper.assert_success(response)
        assert isinstance(data, list)  # 裸数组，不是分页结构
        assert workstation["id"] in {item["id"] for item in data}

        # 不存在的车间：404「车间不存在」
        response = self.helper.get(
            f"{PRODUCTION_BASE}/workshops/999999/workstations",
            resource_type="workstations_missing_workshop",
        )
        assert response["status_code"] == 404
        assert "车间不存在" in response["text"]

    def test_get_workstation_status(self):
        """测试获取工位状态"""
        _workshop, workstation = self._create_workshop_with_workstation()

        response = self.helper.get(
            f"{PRODUCTION_BASE}/workstations/{workstation['id']}/status",
            resource_type=f"workstation_{workstation['id']}_status",
        )
        data = self.helper.assert_success(response)
        assert data["workstation_id"] == workstation["id"]
        assert data["status"] == "IDLE"

        # 不存在的工位：404「工位不存在」
        response = self.helper.get(
            f"{PRODUCTION_BASE}/workstations/999999/status",
            resource_type="workstation_missing",
        )
        assert response["status_code"] == 404
        assert "工位不存在" in response["text"]


@pytest.mark.integration
class TestProductionPlansAPI:
    """生产计划 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, test_project, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session
        self.test_project_id = test_project.id if test_project else None

    def test_get_production_plans_list(self):
        """测试获取生产计划列表"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/production-plans",
            params={"page": 1, "page_size": 20},
            resource_type="production_plans_list",
        )

        data = self.helper.assert_success(response)
        for key in ("items", "total", "page", "page_size", "pages"):
            assert key in data
        assert isinstance(data["items"], list)
        assert data["page"] == 1
        assert data["page_size"] == 20

    def test_get_production_plan_detail(self):
        """测试获取生产计划详情（不存在的计划返回 404）"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/production-plans/999999",
            resource_type="production_plan_missing",
        )
        assert response["status_code"] == 404
        assert "生产计划不存在" in response["text"]


@pytest.mark.integration
class TestProductionWorkOrdersAPI:
    """工单管理 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, test_project, test_machine, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session
        self.test_project_id = test_project.id if test_project else None
        self.test_machine_id = test_machine.id if test_machine else None

    def test_get_work_orders_list(self):
        """测试获取工单列表"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/work-orders",
            params={"page": 1, "page_size": 20},
            resource_type="work_orders_list",
        )

        data = self.helper.assert_success(response)
        for key in ("items", "total", "page", "page_size", "pages"):
            assert key in data
        assert isinstance(data["items"], list)
        assert data["page"] == 1
        assert data["page_size"] == 20

    def test_create_work_order(self):
        """测试创建工单"""
        work_order_data = {
            "task_name": "机架焊接",
            "task_type": "MACHINING",
            "project_id": self.test_project_id,
            "machine_id": self.test_machine_id,
            "plan_qty": 1,
            "specification": "按照图纸WS-DWG-001执行",
            "plan_start_date": date.today().isoformat(),
            "plan_end_date": (date.today() + timedelta(days=7)).isoformat(),
            "priority": "HIGH",
        }

        response = self.helper.post(
            f"{PRODUCTION_BASE}/work-orders", work_order_data, resource_type="work_order"
        )
        data = self.helper.assert_success(response)
        assert data["id"]
        assert data["work_order_no"]
        assert data["task_name"] == work_order_data["task_name"]
        assert data["project_id"] == self.test_project_id
        assert data["machine_id"] == self.test_machine_id

        # 创建后详情可查
        response = self.helper.get(
            f"{PRODUCTION_BASE}/work-orders/{data['id']}",
            resource_type=f"work_order_{data['id']}",
        )
        detail = self.helper.assert_success(response)
        assert detail["id"] == data["id"]

    def test_get_work_order_detail(self):
        """测试获取工单详情（不存在的工单返回 404）"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/work-orders/999999", resource_type="work_order_missing"
        )
        assert response["status_code"] == 404
        assert "工单不存在" in response["text"]


@pytest.mark.integration
class TestProductionWorkReportsAPI:
    """工作报表 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session

    def test_get_work_reports_list(self):
        """测试获取工作报表列表"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/work-reports",
            params={"page": 1, "page_size": 20},
            resource_type="work_reports_list",
        )

        data = self.helper.assert_success(response)
        for key in ("items", "total", "page", "page_size", "pages"):
            assert key in data
        assert isinstance(data["items"], list)
        assert data["page"] == 1
        assert data["page_size"] == 20

    def test_get_my_work_reports(self):
        """测试获取我的报工记录

        生产按 Worker.user_id == 当前用户 查工人（work_reports.py:362-364），admin 没有关联工人，
        所以返回 400「当前用户未关联工人信息」。注意路由声明的是 {report_id:int}，
        /work-reports/my 不会被当成 report_id 解析（不是 422）。
        """
        response = self.helper.get(
            f"{PRODUCTION_BASE}/work-reports/my",
            params={"page": 1, "page_size": 20},
            resource_type="my_work_reports",
        )
        assert response["status_code"] == 400
        assert "未关联工人信息" in response["text"]


@pytest.mark.integration
class TestProductionDashboardAPI:
    """生产仪表板 API 测试"""

    @pytest.fixture(autouse=True)
    def setup(self, client, admin_token, db_session):
        """测试前置设置"""
        self.helper = APITestHelper(client, admin_token)
        self.db = db_session

    def test_get_production_dashboard(self):
        """测试获取生产仪表板数据"""
        response = self.helper.get(
            f"{PRODUCTION_BASE}/dashboard", resource_type="production_dashboard"
        )

        body = self.helper.assert_success(response)
        # 统一响应格式：业务数据在 data 里
        assert body["success"] is True
        assert isinstance(body["data"]["stats"], list)
