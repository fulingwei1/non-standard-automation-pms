import uuid

# -*- coding: utf-8 -*-
"""项目管理集成测试 - 项目成本跟踪"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture(scope="function")
def auth_headers(admin_auth_headers):
    """覆盖共用夹具的 auth_headers，改用超管 token。

    共用夹具登录的是 engineer_test，其 ENGINEER 角色只被授予
    engineer:read / engineer:create / cost:read（tests/conftest.py 的
    ENGINEER_PERMISSION_SPECS），没有 project:create —— 而 POST /api/v1/projects
    现在要求该权限码（app/api/v1/endpoints/projects/project_crud.py 的
    create_project）。超管在 check_permission（app/core/auth.py:860-872）里走
    is_superuser 快速放行；本文件测的是业务流程而不是权限边界，所以改用超管。
    """
    return admin_auth_headers

@pytest.mark.integration
class TestProjectCostTracking:
    def test_cost_budget_creation(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        project_data = {
            "project_name": "测试项目",
            "project_code": f"PRJ-001-{uuid.uuid4().hex[:8]}",
            "customer_id": 1,
            "start_date": str(date.today()),
            "contract_amount": 5000000.00,
            "project_manager_id": test_employee.id,
        }
        response = client.post("/api/v1/projects", json=project_data, headers=auth_headers)
        assert response.status_code == 200

    def test_cost_tracking(self, client: TestClient, db: Session, auth_headers, test_employee):
        from tests.integration.test_cost_accounting_flow import _create_project
        project_id=_create_project(client,auth_headers,test_employee,"项目成本记录",500000)
        cost_data={"project_id":project_id,"cost_type":"EXPENSE","cost_category":"费用","amount":"100000.00","cost_date":str(date.today())}
        url=f"/api/v1/projects/{project_id}/costs/"
        response=client.post(url,json=cost_data,headers=auth_headers)
        assert response.status_code==201
        assert float(client.get(url+"summary",headers=auth_headers).json()["data"]["total_cost"])==100000.0

    def test_cost_variance_analysis(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/finance/cost-variance?project_id=1", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_cost_report(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.get("/api/v1/finance/cost-reports?project_id=1", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_cost_forecast(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.get("/api/v1/finance/cost-forecast?project_id=1", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_cost_optimization(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.get(
            "/api/v1/finance/cost-optimization?project_id=1", headers=auth_headers
        )
        assert response.status_code in [200, 404]
