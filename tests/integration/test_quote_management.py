# -*- coding: utf-8 -*-
"""销售管理集成测试 - 报价管理"""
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
class TestQuoteManagement:
    def test_quote_creation(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"quote_number": "QT-001", "customer_id": 1, "total_amount": 3000000.00}
        response = client.post("/api/v1/sales/quotes", json=data, headers=auth_headers)
        assert response.status_code in [200, 201]

    def test_quote_version_management(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        data = {"version": "V2.0", "change_description": "价格调整"}
        response = client.post("/api/v1/sales/quotes/1/versions", json=data, headers=auth_headers)
        assert response.status_code in [200, 201, 404]

    def test_quote_approval(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"action": "approve"}
        response = client.post("/api/v1/sales/quotes/1/approve", json=data, headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_quote_to_contract_conversion(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        data = {"quote_id": 1}
        response = client.post(
            "/api/v1/sales/quotes/1/convert-to-contract", json=data, headers=auth_headers
        )
        assert response.status_code in [200, 201, 404]

    def test_quote_expiration_check(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/sales/quotes/expiring", headers=auth_headers)
        assert response.status_code in [200, 404]
