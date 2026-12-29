# -*- coding: utf-8 -*-
"""毛利率预警 API 路由与权限冒烟。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client_with_app(monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    monkeypatch.setenv("STRICT_API_ROUTER", "false")
    from app.main import app

    return TestClient(app)


def test_margin_alerts_routes_registered(client_with_app: TestClient):
    paths = {getattr(r, "path", "") for r in client_with_app.app.routes}
    expected = {
        "/api/v1/sales/margin-alerts/configs",
        "/api/v1/sales/margin-alerts/records",
        "/api/v1/sales/margin-alerts/pending",
        "/api/v1/sales/margin-alerts/statistics",
    }
    missing = [p for p in expected if p not in paths]
    # FastAPI may store path templates; also accept partial match
    if missing:
        joined = " ".join(sorted(paths))
        for p in list(missing):
            if p in joined or p.replace("/api/v1", "") in joined:
                missing.remove(p)
    assert not missing, f"缺少路由: {missing}"


def test_margin_alerts_requires_auth(client_with_app: TestClient):
    resp = client_with_app.get("/api/v1/sales/margin-alerts/configs")
    assert resp.status_code in (401, 403)
