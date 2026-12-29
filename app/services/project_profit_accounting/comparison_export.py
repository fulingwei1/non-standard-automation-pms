# -*- coding: utf-8 -*-
"""双口径分摊对比 CSV 导出。"""

import csv
from io import StringIO
from typing import Any, Dict


def export_comparison_csv(comparison: Dict[str, Any]) -> str:
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "项目编码",
            "项目名称",
            "不含税收入",
            "标准版-销售",
            "标准版-管理",
            "标准版-财务",
            "标准版-净利润",
            "标准版-净利率%",
            "极简版-销售",
            "极简版-管理",
            "极简版-财务",
            "极简版-净利润",
            "极简版-净利率%",
            "delta_sales",
            "delta_admin",
            "delta_finance",
            "delta_net_profit",
            "delta_net_margin",
            "收入占比",
            "工时占比",
            "资金占用占比",
            "差异动因",
        ]
    )
    for item in comparison.get("items", []):
        sci = item["STANDARD_SCIENTIFIC"]
        simp = item["SIMPLE_REVENUE"]
        delta = item["delta"]
        drivers = item["drivers"]
        writer.writerow(
            [
                item.get("project_code"),
                item.get("project_name"),
                item.get("revenue_ex_tax"),
                sci["sales"],
                sci["admin"],
                sci["finance"],
                sci["net_profit"],
                sci["net_margin_rate"],
                simp["sales"],
                simp["admin"],
                simp["finance"],
                simp["net_profit"],
                simp["net_margin_rate"],
                delta["delta_sales"],
                delta["delta_admin"],
                delta["delta_finance"],
                delta["delta_net_profit"],
                delta["delta_net_margin"],
                drivers.get("revenue_share"),
                drivers.get("hours_share"),
                drivers.get("capital_share"),
                " | ".join(drivers.get("explanation") or []),
            ]
        )
    return buf.getvalue()
