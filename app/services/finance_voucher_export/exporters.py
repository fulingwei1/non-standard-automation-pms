# -*- coding: utf-8 -*-
"""金蝶 / 用友 / 通用标准会计凭证 Excel 导出。"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.finance_voucher_export import FinanceVoucherExportBatch
from app.services.finance_voucher_export.constants import (
    FIELD_DESCRIPTIONS,
    FORMAT_GENERIC,
    FORMAT_KINGDEE,
    FORMAT_YONYOU,
    SUPPORTED_FORMATS,
)
from app.services.finance_voucher_export.generator import (
    FinanceVoucherGenerator,
    VoucherBalanceError,
)

try:
    from openpyxl import Workbook
except ImportError:  # pragma: no cover
    Workbook = None


HEADERS = {
    FORMAT_KINGDEE: [
        "凭证字号",
        "日期",
        "摘要",
        "科目代码",
        "科目名称",
        "借方",
        "贷方",
        "核算项目",
        "部门",
        "客户",
        "供应商",
    ],
    FORMAT_YONYOU: [
        "凭证号",
        "凭证日期",
        "摘要",
        "科目编码",
        "科目名称",
        "借方金额",
        "贷方金额",
        "项目",
        "部门",
        "客户",
        "供应商",
    ],
    FORMAT_GENERIC: [
        "凭证号",
        "凭证日期",
        "摘要",
        "科目编码",
        "科目名称",
        "借方金额",
        "贷方金额",
        "项目编码",
        "部门",
        "客户",
        "供应商",
        "来源类型",
        "是否终验后费用",
    ],
}


class FinanceVoucherExporter:
    """多格式导出 + 批次审计。"""

    def __init__(self, db: Session):
        self.db = db
        self.generator = FinanceVoucherGenerator(db)

    def export(
        self,
        tenant_id: int,
        period: str,
        export_format: str = FORMAT_GENERIC,
        *,
        project_id: Optional[int] = None,
        allocation_scheme: Optional[str] = None,
        as_csv: bool = False,
        operator_id: Optional[int] = None,
    ) -> Tuple[bytes, str, str, FinanceVoucherExportBatch]:
        fmt = (export_format or FORMAT_GENERIC).lower()
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"不支持的导出格式: {export_format}")

        preview = self.generator.generate_preview(
            tenant_id,
            period,
            project_id=project_id,
            allocation_scheme=allocation_scheme,
        )
        if not preview["vouchers"]:
            batch = self._record_batch(
                tenant_id,
                period,
                fmt,
                preview,
                status="FAILED",
                error_detail="无可导出凭证",
                operator_id=operator_id,
                file_name=None,
            )
            raise LookupError("无可导出凭证")

        try:
            self.generator.assert_balanced(preview)
        except VoucherBalanceError as exc:
            self._record_batch(
                tenant_id,
                period,
                fmt,
                preview,
                status="BLOCKED",
                error_detail=str(exc.imbalances),
                operator_id=operator_id,
                file_name=None,
            )
            raise

        rows = self._flatten_rows(preview["vouchers"], fmt)
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        batch_no = f"FVE{stamp}{uuid4().hex[:6].upper()}"
        if as_csv:
            content = self._to_csv(rows, fmt).encode("utf-8-sig")
            file_name = f"{fmt}_vouchers_{period}_{batch_no}.csv"
            media = "text/csv"
        else:
            content = self._to_xlsx(rows, fmt, preview)
            file_name = f"{fmt}_vouchers_{period}_{batch_no}.xlsx"
            media = (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

        batch = self._record_batch(
            tenant_id,
            period,
            fmt,
            preview,
            status="SUCCESS",
            error_detail=None,
            operator_id=operator_id,
            file_name=file_name,
            batch_no=batch_no,
            project_id=project_id,
            allocation_scheme=preview.get("allocation_scheme"),
        )
        return content, file_name, media, batch

    def _flatten_rows(
        self, vouchers: List[Dict[str, Any]], fmt: str
    ) -> List[List[Any]]:
        rows = []
        for v in vouchers:
            for line in v["lines"]:
                base = [
                    v["voucher_no"],
                    v.get("voucher_date") or "",
                    line.get("summary") or v.get("summary") or "",
                    line.get("account_code") or "",
                    line.get("account_name") or "",
                    f"{Decimal(str(line.get('debit') or 0)):.2f}",
                    f"{Decimal(str(line.get('credit') or 0)):.2f}",
                    line.get("project_code") or "",
                    line.get("department") or "",
                    line.get("customer_name") or "",
                    line.get("supplier_name") or "",
                ]
                if fmt == FORMAT_GENERIC:
                    base.extend(
                        [
                            v.get("source_type") or "",
                            "Y" if line.get("is_post_acceptance") else "N",
                        ]
                    )
                rows.append(base)
        return rows

    def _to_csv(self, rows: List[List[Any]], fmt: str) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(HEADERS[fmt])
        writer.writerows(rows)
        return buf.getvalue()

    def _to_xlsx(
        self, rows: List[List[Any]], fmt: str, preview: Dict[str, Any]
    ) -> bytes:
        if Workbook is None:
            raise RuntimeError("openpyxl 未安装，无法导出 Excel")
        wb = Workbook()
        ws = wb.active
        ws.title = {
            FORMAT_KINGDEE: "金蝶导入",
            FORMAT_YONYOU: "用友导入",
            FORMAT_GENERIC: "标准凭证",
        }.get(fmt, "凭证")
        ws.append(HEADERS[fmt])
        for row in rows:
            ws.append(row)

        # 字段说明表
        ws2 = wb.create_sheet("字段说明")
        ws2.append(["字段", "说明", "金蝶列名", "用友列名", "通用列名"])
        for item in FIELD_DESCRIPTIONS:
            ws2.append(
                [
                    item["field"],
                    item["label"],
                    item["kingdee"],
                    item["yonyou"],
                    item["generic"],
                ]
            )
        ws2.append([])
        ws2.append(["导出格式", fmt])
        ws2.append(["期间", preview.get("period")])
        ws2.append(["分摊口径", preview.get("allocation_scheme")])
        ws2.append(["借贷平衡", "Y" if preview.get("balanced") else "N"])
        ws2.append(
            [
                "终验后费用规则",
                preview.get("post_acceptance_guard", {}).get("rule", ""),
            ]
        )

        # 借贷校验摘要
        ws3 = wb.create_sheet("借贷校验")
        ws3.append(["凭证号", "来源", "借方合计", "贷方合计", "是否平衡", "差异"])
        for v in preview.get("vouchers") or []:
            debit = Decimal(str(v["total_debit"]))
            credit = Decimal(str(v["total_credit"]))
            ws3.append(
                [
                    v["voucher_no"],
                    v["source_type"],
                    f"{debit:.2f}",
                    f"{credit:.2f}",
                    "Y" if debit == credit else "N",
                    f"{(debit - credit):.2f}",
                ]
            )
        ws3.append([])
        ws3.append(["合计借方", f"{Decimal(str(preview['total_debit'])):.2f}"])
        ws3.append(["合计贷方", f"{Decimal(str(preview['total_credit'])):.2f}"])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _record_batch(
        self,
        tenant_id: int,
        period: str,
        fmt: str,
        preview: Dict[str, Any],
        *,
        status: str,
        error_detail: Optional[str],
        operator_id: Optional[int],
        file_name: Optional[str],
        batch_no: Optional[str] = None,
        project_id: Optional[int] = None,
        allocation_scheme: Optional[str] = None,
    ) -> FinanceVoucherExportBatch:
        batch = FinanceVoucherExportBatch(
            tenant_id=tenant_id,
            batch_no=batch_no or f"FVE{uuid4().hex[:10].upper()}",
            period=period,
            project_id=project_id,
            allocation_scheme=allocation_scheme or preview.get("allocation_scheme"),
            export_format=fmt,
            file_name=file_name,
            voucher_count=int(preview.get("voucher_count") or 0),
            line_count=int(preview.get("line_count") or 0),
            total_debit=Decimal(str(preview.get("total_debit") or 0)),
            total_credit=Decimal(str(preview.get("total_credit") or 0)),
            is_balanced=bool(preview.get("balanced")),
            status=status,
            error_detail=error_detail,
            created_by=operator_id,
            exported_at=datetime.now() if status == "SUCCESS" else None,
        )
        self.db.add(batch)
        self.db.commit()
        self.db.refresh(batch)
        return batch
