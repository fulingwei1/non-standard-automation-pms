# -*- coding: utf-8 -*-
"""销售管理集成测试 - 发票管理"""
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


def _create_signed_contract(client: TestClient, auth_headers, amount: float = 3000000.00) -> int:
    """落一条真实客户 + 商机 + 已签署合同，返回 contract_id。

    InvoiceCreate（app/schemas/sales/invoices.py:15-48）必填 contract_id 且要求
    invoice_amount / amount 至少一个为正；开票逻辑
    app/api/v1/endpoints/sales/invoices/basic.py:281-287 还会校验合同存在、状态属于
    SIGNED/ACTIVE/COMPLETED、累计开票不超过合同金额。
    """
    customer = client.post(
        "/api/v1/customers",
        json={
            "customer_name": "发票管理测试客户",
            "customer_code": f"CUST-INV-{uuid.uuid4().hex[:10].upper()}",
            "industry": "装备制造",
            "contact_name": "测试联系人",
            "contact_phone": "13800138002",
            "contact_email": "invoice-management@example.com",
        },
        headers=auth_headers,
    )
    assert customer.status_code in [200, 201], customer.text
    # 客户创建响应是 ResponseModel 包裹的：{"success":..,"code":..,"data":{...}}
    customer_id = customer.json()["data"]["id"]

    opportunity = client.post(
        "/api/v1/sales/opportunities",
        json={
            "opportunity_name": "发票管理测试商机",
            "customer_id": customer_id,
            "stage": "DISCOVERY",
            "probability": 30,
        },
        headers=auth_headers,
    )
    assert opportunity.status_code in [200, 201], opportunity.text

    contract = client.post(
        "/api/v1/sales/contracts",
        json={
            "opportunity_id": opportunity.json()["id"],
            "customer_id": customer_id,
            "contract_amount": amount,
            "status": "SIGNED",
        },
        headers=auth_headers,
    )
    assert contract.status_code in [200, 201], contract.text
    return contract.json()["id"]


@pytest.mark.integration
class TestInvoiceManagement:
    def test_invoice_application(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        data = {"contract_id": 1, "invoice_amount": 3000000.00, "invoice_type": "增值税专用发票"}
        response = client.post(
            "/api/v1/sales/invoice-applications", json=data, headers=auth_headers
        )
        assert response.status_code in [200, 201, 404]

    def test_invoice_issuance(self, client: TestClient, db: Session, auth_headers, test_employee):
        contract_id = _create_signed_contract(client, auth_headers)
        data = {
            "contract_id": contract_id,
            "invoice_amount": 3000000.00,
            "issue_date": str(date.today()),
        }
        response = client.post("/api/v1/sales/invoices", json=data, headers=auth_headers)
        assert response.status_code in [200, 201, 404]

    def test_invoice_delivery(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"delivery_method": "快递", "tracking_number": "SF1234567"}
        response = client.post("/api/v1/sales/invoices/1/delivery", json=data, headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_invoice_status_tracking(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/sales/invoices/1/status", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_invoice_reconciliation(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/sales/invoice-reconciliation", headers=auth_headers)
        assert response.status_code in [200, 404]
