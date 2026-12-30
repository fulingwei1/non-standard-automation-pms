# -*- coding: utf-8 -*-
"""多租户隔离与快照对比单测。"""

from decimal import Decimal
from unittest.mock import MagicMock, patch

from app.services.cashflow_risk import snapshot_service
from app.services.cashflow_risk.special_ship_service import submit_special_ship


def test_compare_schemes_net_margin_spread():
    db = MagicMock()
    cfg = MagicMock()
    cfg.annual_capital_cost_rate = Decimal("6")
    cfg.net_margin_redline = Decimal("15")

    with patch(
        "app.services.cashflow_risk.snapshot_service.get_or_create_config",
        return_value=cfg,
    ):
        data = snapshot_service.compare_schemes(
            db,
            tenant_id=1,
            base_payload={
                "contract_amount": 1000000,
                "total_cost": 700000,
            },
            schemes=[
                {"scheme_name": "A", "payment_scheme": "3-3-3-1"},
                {"scheme_name": "B", "payment_scheme": "0-5-4-1"},
            ],
        )

    assert len(data["items"]) == 2
    assert data["net_margin_spread"] >= 0
    # 有预付款方案净毛利通常不低于 0 预付
    a = next(i for i in data["items"] if i["scheme_name"] == "A")
    b = next(i for i in data["items"] if i["scheme_name"] == "B")
    assert a["net_margin_after"] >= b["net_margin_after"]
    assert b["risk_level"] == "RED"


def test_special_ship_rejects_cross_tenant():
    db = MagicMock()
    cfg = MagicMock()
    cfg.enable_special_ship = True
    delivery = MagicMock()
    delivery.id = 9
    delivery.tenant_id = 2  # different tenant
    delivery.project_id = 1
    delivery.customer_id = 1

    q = MagicMock()
    q.filter.return_value = q
    q.first.return_value = delivery
    db.query.return_value = q

    with patch(
        "app.services.cashflow_risk.special_ship_service.get_or_create_config",
        return_value=cfg,
    ):
        try:
            submit_special_ship(
                db, tenant_id=1, actor_id=1, delivery_order_id=9, justification="x"
            )
            raised = False
        except ValueError as e:
            raised = True
            assert "租户" in str(e)
    assert raised
