# -*- coding: utf-8 -*-
"""报告期解析：支持 2026-Q4 / 2026-FY / 2026-MM。"""

from datetime import date
from typing import Optional, Tuple

from fastapi import HTTPException, status

from app.common.date_range import get_month_range_by_ym


def parse_report_period(period: Optional[str]) -> Tuple[str, date, date]:
    """解析报告期字符串，返回 (normalized, start, end)。

    支持：
    - ``YYYY-Qn``（季度，n=1..4）
    - ``YYYY-FY``（全年）
    - ``YYYY-MM``（单月）
    """
    if not period or not str(period).strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="报告期不能为空，格式如 2026-Q4 / 2026-FY / 2026-12",
        )
    raw = str(period).strip().upper()
    parts = raw.split("-")
    if len(parts) != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="报告期格式应为 YYYY-Qn / YYYY-FY / YYYY-MM",
        )
    try:
        year = int(parts[0])
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="报告期年份无效",
        ) from exc
    if year < 2000 or year > 2100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="报告期年份超出范围",
        )

    suffix = parts[1]
    if suffix == "FY":
        return f"{year}-FY", date(year, 1, 1), date(year, 12, 31)

    if suffix.startswith("Q") and len(suffix) == 2 and suffix[1].isdigit():
        q = int(suffix[1])
        if q < 1 or q > 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="季度必须为 Q1-Q4",
            )
        start_month = (q - 1) * 3 + 1
        end_month = start_month + 2
        start, _ = get_month_range_by_ym(year, start_month)
        _, end = get_month_range_by_ym(year, end_month)
        return f"{year}-Q{q}", start, end

    try:
        month = int(suffix)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="报告期格式应为 YYYY-Qn / YYYY-FY / YYYY-MM",
        ) from exc
    if month < 1 or month > 12:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="月份必须在 1-12 之间",
        )
    start, end = get_month_range_by_ym(year, month)
    return f"{year}-{month:02d}", start, end
