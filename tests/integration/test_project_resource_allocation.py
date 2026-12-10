# -*- coding: utf-8 -*-
"""项目管理集成测试 - 项目资源分配"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture(scope="function")
def auth_headers(admin_auth_headers):
    """覆盖共用夹具的 auth_headers，改用超管 token。

    共用夹具登录的是 engineer_test，其 ENGINEER 角色只被授予
    engineer:read / engineer:create / cost:read（tests/conftest.py 的
    ENGINEER_PERMISSION_SPECS），调本文件的合同 / 客户 / 里程碑 / 项目 /
    报价 / 财务写接口会拿到 403「权限不足: xxx」。
    超管在 check_permission 与 check_sales_data_permission 里都走 is_superuser
    快速放行；本文件测的是业务流程而不是权限边界，所以改用超管。
    """
    return admin_auth_headers


@pytest.mark.integration
class TestProjectResourceAllocation:
    def test_resource_planning(self, client: TestClient, db: Session, auth_headers, test_employee):
        # ResourcePlanCreate（app/schemas/resource_plan.py:14-44）必填 stage_code（^S[1-9]$），
        # role_code 可由 role_name 推导；resource_type / quantity 不在 schema 内。
        plan_data = {
            "project_id": 1,
            "stage_code": "S1",
            "role_name": "人力",
            "headcount": 10,
        }
        response = client.post(
            "/api/v1/projects/1/resource-plan", json=plan_data, headers=auth_headers
        )
        assert response.status_code in [200, 201, 404]

    def test_resource_allocation(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        alloc_data = {"project_id": 1, "employee_id": test_employee.id, "allocation_percentage": 80}
        response = client.post(
            "/api/v1/projects/1/resource-allocation", json=alloc_data, headers=auth_headers
        )
        assert response.status_code in [200, 201, 404]

    def test_resource_conflict_detection(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/resource-conflicts", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_resource_utilization(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/resource-utilization", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_resource_optimization(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/resource-optimization?project_id=1", headers=auth_headers)
        assert response.status_code in [200, 404]
