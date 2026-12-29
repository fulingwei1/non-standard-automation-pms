# -*- coding: utf-8 -*-
"""样机/报废台账导出辅助。"""

import csv
from io import BytesIO, StringIO
from typing import Any, Dict, List

from fastapi import Response
from fastapi.responses import StreamingResponse


def csv_response(filename: str, rows: List[List[Any]]) -> Response:
    """生成带 BOM 的 CSV 响应，并做公式注入防护。"""
    buffer = StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow(
            [
                (
                    "'" + value
                    if isinstance(value, str)
                    and value.lstrip().startswith(("=", "+", "-", "@"))
                    else value
                )
                for value in row
            ]
        )
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}.csv"',
            "Cache-Control": "no-store",
        },
    )


def excel_response(
    filename: str,
    data: List[Dict[str, Any]],
    columns: List[Dict[str, str]],
    sheet_name: str,
) -> StreamingResponse:
    """使用 ExcelExportService 生成 xlsx。"""
    from app.services.excel_export_service import ExcelExportService

    service = ExcelExportService()
    stream: BytesIO = service.export_to_excel(
        data=data,
        columns=columns,
        sheet_name=sheet_name,
        filename=filename,
        title=sheet_name,
    )
    stream.seek(0)
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}.xlsx"',
            "Cache-Control": "no-store",
        },
    )
