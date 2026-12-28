# -*- coding: utf-8 -*-
"""Financial reports API route contract tests."""

from fastapi.testclient import TestClient

from app.core.config import settings


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _assert_shape(rows: list, required: set[str]) -> None:
    assert isinstance(rows, list)
    if rows:
        assert required <= set(rows[0])


def test_financial_report_routes_return_frontend_shapes(
    client: TestClient, admin_token: str
):
    headers = _auth_headers(admin_token)

    monthly = client.get(
        f"{settings.API_V1_PREFIX}/finance/monthly-trend",
        params={"period": "month", "year": 2026},
        headers=headers,
    )
    assert monthly.status_code == 200, monthly.text
    _assert_shape(
        monthly.json(), {"month", "revenue", "cost", "profit", "cashFlow"}
    )

    costs = client.get(
        f"{settings.API_V1_PREFIX}/finance/cost-analysis",
        params={"period": "month"},
        headers=headers,
    )
    assert costs.status_code == 200, costs.text
    _assert_shape(costs.json(), {"category", "amount", "budget", "variance"})

    projects = client.get(
        f"{settings.API_V1_PREFIX}/finance/project-profitability",
        params={"limit": 10},
        headers=headers,
    )
    assert projects.status_code == 200, projects.text
    _assert_shape(
        projects.json(),
        {"project", "revenue", "cost", "profit", "margin", "status"},
    )

    cash_flow = client.get(
        f"{settings.API_V1_PREFIX}/finance/cash-flow",
        params={"period": "month"},
        headers=headers,
    )
    assert cash_flow.status_code == 200, cash_flow.text
    _assert_shape(cash_flow.json(), {"month", "inflow", "outflow", "net"})


def test_financial_report_routes_require_permission(
    client: TestClient, regular_user_token: str
):
    """无 finance:report:read 时全部财务报告接口应拒绝。"""
    headers = _auth_headers(regular_user_token)
    for path in (
        "/finance/monthly-trend",
        "/finance/cost-analysis",
        "/finance/project-profitability",
        "/finance/cash-flow",
    ):
        response = client.get(f"{settings.API_V1_PREFIX}{path}", headers=headers)
        assert response.status_code in (401, 403), (path, response.status_code, response.text)
