# -*- coding: utf-8 -*-
"""加计扣除辅助账 CSV / Excel 导出。"""

import csv
from io import BytesIO, StringIO
from typing import List, Optional
from urllib.parse import quote

from fastapi.responses import Response, StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.services.rd_tax_ledger.constants import EXPENSE_CATEGORIES
from app.services.rd_tax_ledger.expense_service import RdTaxExpenseService


def _safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class RdTaxExportService:
    def __init__(self, db: Session):
        self.db = db
        self.expense = RdTaxExpenseService(db)

    def _flat_rows(
        self, fiscal_year: int, tenant_id: int, project_id: Optional[int]
    ) -> List[list]:
        preview = self.expense.build_auxiliary_preview(
            tenant_id, fiscal_year, project_id
        )
        header = [
            "年度",
            "立项编号",
            "项目名称",
            "费用大类编码",
            "费用大类",
            "费用金额",
            "可加计扣除金额",
            "其他费用限额校验",
            "限额说明",
        ]
        rows = [header]
        for project in preview["projects"]:
            for cat in project["categories"]:
                rows.append(
                    [
                        fiscal_year,
                        project["initiation_no"],
                        project["project_name"],
                        cat["category"],
                        cat["category_label"],
                        float(cat["amount"]),
                        float(cat["deductible_amount"]),
                        "通过" if project["other_cap_ok"] else "超限",
                        project["other_cap_message"] or "",
                    ]
                )
            rows.append(
                [
                    fiscal_year,
                    project["initiation_no"],
                    project["project_name"],
                    "SUBTOTAL",
                    "项目小计",
                    float(project["total_amount"]),
                    float(project["total_deductible"]),
                    "通过" if project["other_cap_ok"] else "超限",
                    project["other_cap_message"] or "",
                ]
            )
        rows.append(
            [
                fiscal_year,
                "",
                "合计",
                "TOTAL",
                "全部项目合计",
                float(preview["grand_total_amount"]),
                float(preview["grand_total_deductible"]),
                "",
                f"其他相关费用限额比例 {preview['other_cap_ratio']}%",
            ]
        )
        return rows

    def _high_tech_rows(
        self, fiscal_year: int, tenant_id: int, project_id: Optional[int]
    ) -> List[list]:
        preview = self.expense.build_auxiliary_preview(
            tenant_id, fiscal_year, project_id
        )
        totals = {code: 0.0 for code in EXPENSE_CATEGORIES}
        for project in preview["projects"]:
            for cat in project["categories"]:
                totals[cat["category"]] += float(cat["amount"])
        rows = [["年度", "费用大类", "金额", "备注"]]
        for code, label in EXPENSE_CATEGORIES.items():
            note = ""
            if code == "OTHER":
                note = f"不超过前五类合计的 {preview['other_cap_ratio']}%"
            rows.append([fiscal_year, label, totals[code], note])
        rows.append(
            [
                fiscal_year,
                "研发费用合计",
                float(preview["grand_total_amount"]),
                "高新研发占比报表汇总",
            ]
        )
        return rows

    def export_csv(
        self,
        tenant_id: int,
        fiscal_year: int,
        project_id: Optional[int] = None,
        report_type: str = "auxiliary",
    ) -> Response:
        if report_type == "high_tech":
            rows = self._high_tech_rows(fiscal_year, tenant_id, project_id)
            filename = f"高新研发占比报表_{fiscal_year}.csv"
        else:
            rows = self._flat_rows(fiscal_year, tenant_id, project_id)
            filename = f"研发支出辅助账_{fiscal_year}.csv"
        buffer = StringIO()
        writer = csv.writer(buffer)
        for row in rows:
            writer.writerow([_safe_cell(cell) for cell in row])
        content = "\ufeff" + buffer.getvalue()
        encoded = quote(filename)
        return Response(
            content=content.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"
            },
        )

    def export_excel(
        self,
        tenant_id: int,
        fiscal_year: int,
        project_id: Optional[int] = None,
        report_type: str = "auxiliary",
    ) -> StreamingResponse:
        if report_type == "high_tech":
            rows = self._high_tech_rows(fiscal_year, tenant_id, project_id)
            sheet_name = "高新研发占比"
            filename = f"高新研发占比报表_{fiscal_year}.xlsx"
        else:
            rows = self._flat_rows(fiscal_year, tenant_id, project_id)
            sheet_name = "研发支出辅助账"
            filename = f"研发支出辅助账_{fiscal_year}.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = sheet_name
        for row in rows:
            ws.append([_safe_cell(cell) for cell in row])
        stream = BytesIO()
        wb.save(stream)
        stream.seek(0)
        encoded = quote(filename)
        return StreamingResponse(
            stream,
            media_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"
            },
        )
