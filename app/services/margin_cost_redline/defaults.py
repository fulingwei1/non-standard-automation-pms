# -*- coding: utf-8 -*-
"""默认红线阈值与成本类别映射。"""

from decimal import Decimal

DEFAULT_THRESHOLDS = {
    "budget_burn_yellow_pct": Decimal("85"),
    "progress_lag_pct": Decimal("10"),
    "forecast_margin_yellow_pct": Decimal("20"),
    "forecast_margin_red_pct": Decimal("10"),
    "loss_margin_red_pct": Decimal("0"),
}

# ledger_totals / ProjectCost 类别 → 看板拆解桶
CATEGORY_BUCKETS = {
    "MATERIAL": "material",
    "PURCHASE": "material",
    "BOM": "material",
    "LABOR": "labor",
    "OUTSOURCING": "outsourcing",
    "TRAVEL": "travel",
    "EXPENSE": "other",
    "OTHER": "other",
    "CHANGE": "change_rework",
    "ECN": "change_rework",
}

SOURCE_BUCKETS = {
    "PURCHASE_ORDER": "material",
    "BOM_COST": "material",
    "LABOR_COST": "labor",
    "TIMESHEET": "labor",
    "OUTSOURCING_ORDER": "outsourcing",
    "ECN": "change_rework",
}

RISK_GREEN = "GREEN"
RISK_YELLOW = "YELLOW"
RISK_RED = "RED"

DISPOSITION_OPEN = "OPEN"
DISPOSITION_ACKNOWLEDGED = "ACKNOWLEDGED"
DISPOSITION_MITIGATING = "MITIGATING"
DISPOSITION_CLOSED = "CLOSED"
VALID_DISPOSITIONS = {
    DISPOSITION_OPEN,
    DISPOSITION_ACKNOWLEDGED,
    DISPOSITION_MITIGATING,
    DISPOSITION_CLOSED,
}

# 在建阶段：排除已结项
ACTIVE_STAGES = {"S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"}
