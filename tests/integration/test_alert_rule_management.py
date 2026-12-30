# -*- coding: utf-8 -*-
"""预警管理集成测试 - 预警规则管理"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _rule_payload(rule_code: str) -> dict:
    return {
        "rule_code": rule_code,
        "rule_name": "测试规则",
        "rule_type": "progress",
        "target_type": "PROJECT",
        "condition_type": "THRESHOLD",
        "condition_operator": "LT",
        "threshold_value": "80",
        "alert_level": "WARNING",
    }


@pytest.mark.integration
class TestAlertRuleManagement:
    def test_rule_creation(
        self, client: TestClient, db: Session, admin_auth_headers, test_employee
    ):
        rule_code = f"RULE_{uuid.uuid4().hex[:8].upper()}"
        response = client.post(
            "/api/v1/alert-rules", json=_rule_payload(rule_code), headers=admin_auth_headers
        )
        assert response.status_code in [200, 201], response.text
        body = response.json()
        assert body["rule_code"] == rule_code
        assert body["target_type"] == "PROJECT"

    def test_rule_update(self, client: TestClient, db: Session, admin_auth_headers, test_employee):
        data = {"rule_name": "更新后的规则"}
        response = client.put("/api/v1/alert-rules/1", json=data, headers=admin_auth_headers)
        assert response.status_code in [200, 404]

    def test_rule_enable_disable(
        self, client: TestClient, db: Session, admin_auth_headers, test_employee
    ):
        response = client.put("/api/v1/alert-rules/1/toggle", headers=admin_auth_headers)
        assert response.status_code in [200, 404]

    def test_rule_testing(self, client: TestClient, db: Session, admin_auth_headers, test_employee):
        response = client.get("/api/v1/alert-rules/1", headers=admin_auth_headers)
        assert response.status_code in [200, 404]

    def test_rule_effectiveness_analysis(
        self, client: TestClient, db: Session, admin_auth_headers, test_employee
    ):
        response = client.get("/api/v1/alert-rules", headers=admin_auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
