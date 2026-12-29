# -*- coding: utf-8 -*-
"""发货前收款校验与特批放行单测。"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.cashflow_risk.ship_payment_check import (
    assert_ship_allowed,
    check_delivery_payment,
)


def _delivery(**kwargs):
    base = dict(
        id=7,
        tenant_id=1,
        project_id=100,
        contract_id=200,
        special_approval=False,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def _plan(payment_type, planned, actual, status="PENDING", pid=1):
    return SimpleNamespace(
        id=pid,
        payment_no=1,
        payment_name=payment_type,
        payment_type=payment_type,
        planned_amount=Decimal(str(planned)),
        actual_amount=Decimal(str(actual)),
        status=status,
    )


def test_no_plans_compatible_not_blocked():
    delivery = _delivery()
    db = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = []
    db.query.return_value = q
    cfg = SimpleNamespace(enable_special_ship=True)

    with patch(
        "app.services.cashflow_risk.ship_payment_check.get_or_create_config",
        return_value=cfg,
    ):
        result = check_delivery_payment(db, delivery, tenant_id=1)

    assert result["blocked"] is False
    assert result["warning"] is True


def test_arrears_blocks_without_special():
    delivery = _delivery()
    plans = [
        _plan("ADVANCE", 300000, 0, pid=1),
        _plan("DELIVERY", 300000, 100000, pid=2),
    ]
    db = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = plans
    # special approval query returns None
    q.first.return_value = None
    db.query.return_value = q
    cfg = SimpleNamespace(enable_special_ship=True)

    with patch(
        "app.services.cashflow_risk.ship_payment_check.get_or_create_config",
        return_value=cfg,
    ):
        result = check_delivery_payment(db, delivery, tenant_id=1)

    assert result["blocked"] is True
    assert result["arrears_amount"] == 500000.0
    assert len(result["missing_plans"]) == 2


def test_special_approval_unblocks():
    delivery = _delivery(special_approval=True)
    plans = [_plan("ADVANCE", 100000, 0)]
    db = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = plans
    q.first.return_value = None
    db.query.return_value = q
    cfg = SimpleNamespace(enable_special_ship=True)

    with patch(
        "app.services.cashflow_risk.ship_payment_check.get_or_create_config",
        return_value=cfg,
    ):
        result = check_delivery_payment(db, delivery, tenant_id=1)

    assert result["blocked"] is False
    assert result["special_approval_ok"] is True


def test_assert_ship_allowed_raises():
    delivery = _delivery()
    with patch(
        "app.services.cashflow_risk.ship_payment_check.check_delivery_payment",
        return_value={"blocked": True, "message": "欠款未到位"},
    ):
        with pytest.raises(ValueError, match="欠款"):
            assert_ship_allowed(MagicMock(), delivery, tenant_id=1)


def test_fully_paid_ok():
    delivery = _delivery()
    plans = [
        _plan("ADVANCE", 300000, 300000, status="COMPLETED"),
        _plan("DELIVERY", 300000, 300000, status="COMPLETED"),
    ]
    db = MagicMock()
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = plans
    db.query.return_value = q
    cfg = SimpleNamespace(enable_special_ship=True)

    with patch(
        "app.services.cashflow_risk.ship_payment_check.get_or_create_config",
        return_value=cfg,
    ):
        result = check_delivery_payment(db, delivery, tenant_id=1)

    assert result["blocked"] is False
    assert result["arrears_amount"] == 0.0
