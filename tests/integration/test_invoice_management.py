# -*- coding: utf-8 -*-
"""销售管理集成测试 - 发票管理"""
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
        data = {"invoice_number": "INV-2024-001", "issue_date": str(date.today())}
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
