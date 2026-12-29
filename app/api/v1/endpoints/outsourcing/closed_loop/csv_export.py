# -*- coding: utf-8 -*-
"""对账 CSV 导出：utf-8-sig 与公式注入防护。"""

import csv
from io import StringIO
from typing import Any, Iterable, List

from fastapi import Response


def csv_file(name: str, rows: Iterable[List[Any]]) -> Response:
    """生成带公式注入防护的 CSV 下载响应。"""
    buffer = StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow([_guard_cell(cell) for cell in row])
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{name}.csv"',
            "Cache-Control": "no-store",
        },
    )


def _guard_cell(value: Any) -> Any:
    """以 = + - @ 开头的文本加前缀，避免表格公式注入。"""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
