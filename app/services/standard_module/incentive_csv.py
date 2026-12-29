# -*- coding: utf-8 -*-
"""贡献积分台账 CSV 渲染。"""

from __future__ import annotations

import csv
from io import StringIO
from typing import Any, Dict, Tuple

_CSV_HEADERS = [
    "id",
    "engineer_id",
    "engineer_name",
    "score_type",
    "points",
    "module_id",
    "module_version_id",
    "source_project_id",
    "source_ref_type",
    "source_ref_id",
    "period_year",
    "period_month",
    "period_quarter",
    "dedupe_key",
    "remark",
    "created_at",
]


def csv_safe(value: str) -> str:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def render_ledger_csv(period: str, data: Dict[str, Any]) -> Tuple[str, str]:
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(_CSV_HEADERS)
    for item in data["items"]:
        writer.writerow(
            [
                item["id"],
                item["engineer_id"],
                csv_safe(item.get("engineer_name") or ""),
                item["score_type"],
                item["points"],
                item.get("module_id") or "",
                item.get("module_version_id") or "",
                item.get("source_project_id") or "",
                item.get("source_ref_type") or "",
                item.get("source_ref_id") or "",
                item["period_year"],
                item["period_month"],
                item["period_quarter"],
                item["dedupe_key"],
                csv_safe(item.get("remark") or ""),
                item.get("created_at") or "",
            ]
        )
    y = data["year"]
    if period == "year":
        fname = f"module_incentive_ledger_{y}.csv"
    elif period == "quarter":
        fname = f"module_incentive_ledger_{y}Q{data['quarter']}.csv"
    else:
        fname = f"module_incentive_ledger_{y}{data['month']:02d}.csv"
    return fname, buf.getvalue()
