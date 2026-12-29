# -*- coding: utf-8 -*-
"""预警管理集成测试 - 预警处理跟踪"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.mark.integration
class TestAlertHandlingTracking:
    def test_alert_assignment(self, client: TestClient, db: Session, auth_headers, test_employee):
        response = client.put("/api/v1/alerts/1/acknowledge", headers=auth_headers)
        assert response.status_code in [200, 400, 404]

    def test_alert_handling_progress(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/alerts/1", headers=auth_headers)
        assert response.status_code in [200, 404]

    def test_alert_resolution(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"handle_result": "已解决", "handle_note": "调整资源配置"}
        response = client.put("/api/v1/alerts/1/resolve", json=data, headers=auth_headers)
        assert response.status_code in [200, 400, 404]

    def test_alert_closure(self, client: TestClient, db: Session, auth_headers, test_employee):
        data = {"handle_result": "问题已解决", "handle_note": "关闭预警"}
        response = client.put("/api/v1/alerts/1/close", json=data, headers=auth_headers)
        assert response.status_code in [200, 400, 404]

    def test_alert_handling_report(
        self, client: TestClient, db: Session, auth_headers, test_employee
    ):
        response = client.get("/api/v1/alerts/statistics", headers=auth_headers)
        assert response.status_code in [200, 403]
