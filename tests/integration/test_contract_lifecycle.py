# -*- coding: utf-8 -*-
"""销售管理集成测试 - 合同生命周期"""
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

    合同创建会强校验商机与客户都存在：
    app/api/v1/endpoints/sales/contracts/basic.py:340-354 缺 opportunity_id → 400
    「商机不能为空」、商机不存在 → 404、缺/不存在 customer_id → 400/404。
    """
    customer = client.post(
        "/api/v1/customers",
        json={
            "customer_name": "合同生命周期测试客户",
            "customer_code": f"CUST-LC-{uuid.uuid4().hex[:10].upper()}",
            "industry": "装备制造",
            "contact_name": "测试联系人",
            "contact_phone": "13800138000",
            "contact_email": "contract-lifecycle@example.com",
        },
        headers=auth_headers,
    )
    assert customer.status_code in [200, 201], customer.text
    # 客户创建响应是 ResponseModel 包裹的：{"success":..,"code":..,"data":{...}}
    customer_id = customer.json()["data"]["id"]

    opportunity = client.post(
        "/api/v1/sales/opportunities",
        json={
            "opportunity_name": "合同生命周期测试商机",
            "customer_id": customer_id,
            "stage": "DISCOVERY",
            "probability": 30,
        },
        headers=auth_headers,
    )
    assert opportunity.status_code in [200, 201], opportunity.text
    return customer_id, opportunity.json()["id"]


@pytest.mark.integration
class TestContractLifecycle:
    def test_contract_drafting(self, client: TestClient, db: Session, auth_headers, test_employee):
        customer_id, opportunity_id = _create_customer_and_opportunity(client, auth_headers)
        data = {
            "contract_number": "CON-001",
            "opportunity_id": opportunity_id,
            "customer_id": customer_id,
            "contract_amount": 5000000.00,
        }
        response = client.post("/api/v1/sales/contracts", json=data, headers=auth_headers)
        assert response.status_code in [200, 201]

    def test_contract_review(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"action": "review", "comments": "合同条款需要修改"}
        response = client.post("/api/v1/sales/contracts/1/review", json=data, headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_contract_signing(self, client: TestClient, db: Session, auth_headers, test_employee):
        # 签署前置：合同须已审批通过
        # （app/api/v1/endpoints/sales/contracts/sign_project.py:68-77），
        # 否则 400「合同未审批通过，不能签署」。
        customer_id, opportunity_id = _create_customer_and_opportunity(client, auth_headers)
        contract = client.post(
            "/api/v1/sales/contracts",
            json={
                "opportunity_id": opportunity_id,
                "customer_id": customer_id,
                "contract_amount": 5000000.00,
                "status": "APPROVED",
            },
            headers=auth_headers,
        )
        assert contract.status_code in [200, 201], contract.text
        contract_id = contract.json()["id"]

        data = {
            "signed_date": str(date.today()),
            "signed_by": "客户代表",
            "auto_create_project": False,
        }
        response = client.post(
            f"/api/v1/sales/contracts/{contract_id}/sign", json=data, headers=auth_headers
        )
        assert response.status_code in [200, 404]

    def test_contract_execution_tracking(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/sales/contracts/1/execution-status", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_contract_completion(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        data = {"completion_date": str(date.today())}
        response = client.post(
            "/api/v1/sales/contracts/1/complete", json=data, headers=auth_headers
        )
        assert response.status_code in [200, 404]

    def test_contract_archive(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.post("/api/v1/sales/contracts/1/archive", headers=auth_headers)
        assert response.status_code in [200, 404]
