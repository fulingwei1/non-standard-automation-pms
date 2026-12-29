# -*- coding: utf-8 -*-
"""预算执行分析 CSV 导出。"""

import csv
from io import StringIO
from typing import Optional

from sqlalchemy.orm import Session

from app.services.enterprise_budget.constants import ACCOUNT_POOL_LABELS
from app.services.enterprise_budget.forecast import rolling_forecast
from app.services.enterprise_budget.money import money


def export_execution_csv(
    db: Session,
    tenant_id: int,
    *,
    fiscal_year: int,
    completed_months: int,
    department_id: Optional[int] = None,
    account_pool: Optional[str] = None,
) -> str:
    """导出部门/科目执行分析 CSV 文本。"""
    data = rolling_forecast(
        db,
        tenant_id,
        fiscal_year=fiscal_year,
        completed_months=completed_months,
        department_id=department_id,
        account_pool=account_pool,
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "fiscal_year",
            "department_id",
            "department_name",
            "account_pool",
            "account_pool_label",
            "budget_amount",
            "actual_ytd",
            "execution_rate_ytd",
            "forecast_annual",
            "variance",
            "signal",
        ]
    )
    for item in data["items"]:
        pool = item["account_pool"]
        writer.writerow(
            [
                fiscal_year,
                item["department_id"] or "",
                item["department_name"],
                pool,
                ACCOUNT_POOL_LABELS.get(pool, pool),
                str(money(item["budget_amount"])),
                str(money(item["actual_ytd"])),
                str(money(item["execution_rate_ytd"])),
                str(money(item["forecast_annual"])),
                str(money(item["variance"])),
                item.get("signal") or "",
            ]
        )
    return buf.getvalue()
