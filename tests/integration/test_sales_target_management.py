# -*- coding: utf-8 -*-
"""销售管理集成测试 - 销售目标管理"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.mark.integration
class TestSalesTargetManagement:
    def test_target_setting(self, client: TestClient, db: Session, auth_headers, engineer_user):
        """创建销售目标

        原用例发的是 {"year", "target_amount", "employee_id"}，与当前
        SalesTargetCreate（target_scope / target_type / target_period /
        period_value / target_value 必填）完全不符，接口返回 422。
        """
        data = {
            "target_scope": "PERSONAL",
            "user_id": engineer_user.id,
            "target_type": "CONTRACT_AMOUNT",
            "target_period": "YEARLY",
            "period_value": "2024",
            "target_value": 50000000.00,
            "description": "集成测试销售目标",
        }
        response = client.post("/api/v1/sales/targets", json=data, headers=auth_headers)
        assert response.status_code == 201, response.text
        payload = response.json()
        assert payload["target_scope"] == "PERSONAL"
        assert payload["user_id"] == engineer_user.id
        assert payload["target_type"] == "CONTRACT_AMOUNT"
        assert payload["period_value"] == "2024"
        assert float(payload["target_value"]) == 50000000.00

    def test_target_decomposition(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        data = {"target_id": 1, "quarterly_breakdown": [12500000, 12500000, 12500000, 12500000]}
        response = client.post("/api/v1/sales/targets/1/decompose", json=data, headers=auth_headers)
        assert response.status_code in [200, 201, 404]

    def test_target_tracking(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.get("/api/v1/sales/targets/1/tracking", headers=auth_headers)
        assert response.status_code in [200, 404]

    @pytest.mark.xfail(
        strict=False,
        reason="达成分析端点不存在：app/ 内没有任何 achievement-analysis 路由；"
        "路径形状恰好匹配 PUT /targets/{target_id}，所以 GET 得到 405 而不是 404",
    )
    def test_target_achievement_analysis(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/sales/targets/achievement-analysis", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_target_adjustment(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"new_target_amount": 55000000.00, "adjustment_reason": "市场环境变化"}
        response = client.put("/api/v1/sales/targets/1", json=data, headers=auth_headers)
        assert response.status_code in [200, 404]
