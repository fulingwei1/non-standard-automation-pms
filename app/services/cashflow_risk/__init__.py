# -*- coding: utf-8 -*-
"""收款节点资金占用测算与回款风控闭环服务。"""

from app.services.cashflow_risk.calculator import (
    calculate_capital_occupation,
    parse_payment_scheme,
    risk_level_for,
)

__all__ = [
    "calculate_capital_occupation",
    "parse_payment_scheme",
    "risk_level_for",
    "aging_collection",
    "config_service",
    "forecast",
    "ship_payment_check",
    "snapshot_service",
    "special_ship_service",
    "warranty_reminder",
]


def __getattr__(name: str):
    if name in {
        "aging_collection",
        "config_service",
        "forecast",
        "ship_payment_check",
        "snapshot_service",
        "special_ship_service",
        "warranty_reminder",
    }:
        import importlib

        return importlib.import_module(f"app.services.cashflow_risk.{name}")
    raise AttributeError(name)
