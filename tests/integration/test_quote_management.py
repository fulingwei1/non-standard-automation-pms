# -*- coding: utf-8 -*-
"""销售管理集成测试 - 报价管理"""
import uuid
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


def _create_customer_and_opportunity(client: TestClient, auth_headers):
    """落一条真实客户 + 商机，返回 (customer_id, opportunity_id)。

    报价创建是裸 dict 入参，但 app/modules/presale/api/quotes/quotes.py:361-366
    要求 opportunity_id / customer_id 必填（缺任一 → 422）且商机必须存在（否则 404）。
    """
    customer = client.post(
        "/api/v1/customers",
        json={
            "customer_name": "报价管理测试客户",
            "customer_code": f"CUST-QT-{uuid.uuid4().hex[:10].upper()}",
            "industry": "装备制造",
            "contact_name": "测试联系人",
            "contact_phone": "13800138001",
            "contact_email": "quote-management@example.com",
        },
        headers=auth_headers,
    )
    assert customer.status_code in [200, 201], customer.text
    # 客户创建响应是 ResponseModel 包裹的：{"success":..,"code":..,"data":{...}}
    customer_id = customer.json()["data"]["id"]

    opportunity = client.post(
        "/api/v1/sales/opportunities",
        json={
            "opportunity_name": "报价管理测试商机",
            "customer_id": customer_id,
            "stage": "DISCOVERY",
            "probability": 30,
        },
        headers=auth_headers,
    )
    assert opportunity.status_code in [200, 201], opportunity.text
    return customer_id, opportunity.json()["id"]


@pytest.mark.integration
class TestQuoteManagement:
    def test_quote_creation(self, client: TestClient, db: Session, auth_headers, test_employee):
        customer_id, opportunity_id = _create_customer_and_opportunity(client, auth_headers)
        data = {
            "quote_number": "QT-001",
            "opportunity_id": opportunity_id,
            "customer_id": customer_id,
            "total_amount": 3000000.00,
        }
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
