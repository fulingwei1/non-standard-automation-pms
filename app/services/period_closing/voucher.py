# -*- coding: utf-8 -*-
"""
标准总账凭证生成与金蝶/用友兼容导出。

参考 ERPNext Journal Entry / Odoo account.move：按期间汇总业务生成借贷平衡凭证，
并支持 CSV/Excel 导出供总账系统导入及 IPO 截止性审计底稿。
"""

import csv
import io
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.models.period_closing import (
    AccountingPeriod,
    GlVoucher,
    GlVoucherLine,
    PeriodAdjustmentEntry,
)
from app.models.user import User

ZERO = Decimal("0.00")

# 标准科目映射（可按企业科目表调整）
ACCOUNTS = {
    "material": ("1403", "原材料"),
    "material_out": ("5001", "生产成本-材料"),
    "labor": ("2211", "应付职工薪酬"),
    "labor_cost": ("5001", "生产成本-人工"),
    "project_cost": ("5401", "主营业务成本"),
    "wip": ("1405", "合同履约成本"),
    "ar": ("1122", "应收账款"),
    "revenue": ("6001", "主营业务收入"),
    "cash": ("1001", "库存现金"),
    "bank": ("1002", "银行存款"),
    "tax": ("2221", "应交税费"),
}


class PeriodClosingVoucherService:
    def __init__(self, db: Session):
        self.db = db

    def generate(self, tenant_id: int, period: str, actor: User) -> Dict[str, Any]:
        row = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=period)
            .first()
        )
        if not row:
            raise HTTPException(404, f"会计期间 {period} 不存在")

        # 重建该期间非调整凭证
        old = (
            self.db.query(GlVoucher)
            .filter_by(tenant_id=tenant_id, period_id=row.id, is_adjustment=False)
            .all()
        )
        for v in old:
            self.db.query(GlVoucherLine).filter_by(voucher_id=v.id).delete(
                synchronize_session=False
            )
            self.db.delete(v)
        self.db.flush()

        year, month = int(period[:4]), int(period[5:7])
        start, end = get_month_range_by_ym(year, month)
        vouchers: List[GlVoucher] = []

        material_amt = self._sum_project_cost(tenant_id, start, end, "MATERIAL")
        if material_amt > 0:
            vouchers.append(
                self._create_voucher(
                    row,
                    actor,
                    "MATERIAL_ISSUE",
                    f"{period} 材料领用结转",
                    [
                        (*ACCOUNTS["material_out"], material_amt, ZERO, None),
                        (*ACCOUNTS["material"], ZERO, material_amt, None),
                    ],
                )
            )

        labor_amt = self._sum_project_cost(tenant_id, start, end, "LABOR")
        labor_amt = labor_amt or self._sum_timesheet_cost(tenant_id, start, end)
        if labor_amt > 0:
            vouchers.append(
                self._create_voucher(
                    row,
                    actor,
                    "LABOR",
                    f"{period} 人工工时结转",
                    [
                        (*ACCOUNTS["labor_cost"], labor_amt, ZERO, None),
                        (*ACCOUNTS["labor"], ZERO, labor_amt, None),
                    ],
                )
            )

        project_amt = self._sum_project_cost(tenant_id, start, end, None)
        # 扣除已单独出凭证的材料/人工，避免重复
        project_amt = max(ZERO, project_amt - material_amt - labor_amt)
        if project_amt > 0:
            vouchers.append(
                self._create_voucher(
                    row,
                    actor,
                    "PROJECT_COST",
                    f"{period} 项目成本结转",
                    [
                        (*ACCOUNTS["project_cost"], project_amt, ZERO, None),
                        (*ACCOUNTS["wip"], ZERO, project_amt, None),
                    ],
                )
            )

        revenue_amt, receipt_amt = self._sum_revenue_receipt(tenant_id, start, end)
        if revenue_amt > 0:
            vouchers.append(
                self._create_voucher(
                    row,
                    actor,
                    "REVENUE",
                    f"{period} 收入确认",
                    [
                        (*ACCOUNTS["ar"], revenue_amt, ZERO, None),
                        (*ACCOUNTS["revenue"], ZERO, revenue_amt, None),
                    ],
                )
            )
        if receipt_amt > 0:
            vouchers.append(
                self._create_voucher(
                    row,
                    actor,
                    "RECEIPT",
                    f"{period} 收款核销",
                    [
                        (*ACCOUNTS["bank"], receipt_amt, ZERO, None),
                        (*ACCOUNTS["ar"], ZERO, receipt_amt, None),
                    ],
                )
            )

        self.db.commit()
        for v in vouchers:
            self.db.refresh(v)

        total_debit = sum((v.total_debit for v in vouchers), ZERO)
        total_credit = sum((v.total_credit for v in vouchers), ZERO)
        return {
            "period": period,
            "period_id": row.id,
            "vouchers": [self._serialize(v) for v in vouchers],
            "balanced": total_debit == total_credit,
            "total_debit": total_debit,
            "total_credit": total_credit,
        }

    def preview(self, tenant_id: int, period: str) -> Dict[str, Any]:
        row = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=period)
            .first()
        )
        if not row:
            raise HTTPException(404, f"会计期间 {period} 不存在")
        vouchers = (
            self.db.query(GlVoucher)
            .filter_by(tenant_id=tenant_id, period_id=row.id)
            .order_by(GlVoucher.id)
            .all()
        )
        total_debit = sum((v.total_debit for v in vouchers), ZERO)
        total_credit = sum((v.total_credit for v in vouchers), ZERO)
        return {
            "period": period,
            "period_id": row.id,
            "vouchers": [self._serialize(v) for v in vouchers],
            "balanced": total_debit == total_credit,
            "total_debit": total_debit,
            "total_credit": total_credit,
        }

    def export_csv(self, tenant_id: int, period: str, fmt: str = "kingdee") -> str:
        data = self.preview(tenant_id, period)
        if not data["vouchers"]:
            raise HTTPException(404, "无可导出凭证，请先生成")
        if not data["balanced"]:
            raise HTTPException(409, "凭证借贷不平衡，禁止导出")

        buf = io.StringIO()
        writer = csv.writer(buf)
        if fmt == "yonyou":
            writer.writerow(
                [
                    "凭证号",
                    "凭证日期",
                    "摘要",
                    "科目编码",
                    "科目名称",
                    "借方金额",
                    "贷方金额",
                    "项目",
                    "客户",
                    "供应商",
                ]
            )
        else:
            # 金蝶兼容
            writer.writerow(
                [
                    "凭证字号",
                    "日期",
                    "摘要",
                    "科目代码",
                    "科目名称",
                    "借方",
                    "贷方",
                    "核算项目",
                    "客户",
                    "供应商",
                ]
            )
        for v in data["vouchers"]:
            for line in v["lines"]:
                writer.writerow(
                    [
                        v["voucher_no"],
                        v["voucher_date"],
                        line["summary"] or v["summary"],
                        line["account_code"],
                        line["account_name"],
                        f"{Decimal(line['debit']):.2f}",
                        f"{Decimal(line['credit']):.2f}",
                        line.get("project_code") or "",
                        line.get("customer_name") or "",
                        line.get("supplier_name") or "",
                    ]
                )
        return buf.getvalue()

    def export_audit_workbook_csv(self, tenant_id: int, period: str) -> str:
        """IPO 截止性审计底稿（CSV）。"""
        data = self.preview(tenant_id, period)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "期间",
                "凭证号",
                "来源",
                "摘要",
                "借方合计",
                "贷方合计",
                "是否平衡",
                "是否调整",
            ]
        )
        for v in data["vouchers"]:
            writer.writerow(
                [
                    period,
                    v["voucher_no"],
                    v["source_type"],
                    v["summary"],
                    f"{Decimal(v['total_debit']):.2f}",
                    f"{Decimal(v['total_credit']):.2f}",
                    "Y" if v["is_balanced"] else "N",
                    "Y" if v["is_adjustment"] else "N",
                ]
            )
        writer.writerow([])
        writer.writerow(["合计借方", f"{Decimal(data['total_debit']):.2f}"])
        writer.writerow(["合计贷方", f"{Decimal(data['total_credit']):.2f}"])
        writer.writerow(["整体平衡", "Y" if data["balanced"] else "N"])
        return buf.getvalue()

    def create_adjustment(
        self,
        tenant_id: int,
        actor: User,
        closed_period: str,
        open_period: str,
        reason: str,
        lines: List[Dict[str, Any]],
        adjustment_type: str = "RED_REVERSAL",
    ) -> PeriodAdjustmentEntry:
        closed = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=closed_period)
            .first()
        )
        opened = (
            self.db.query(AccountingPeriod)
            .filter_by(tenant_id=tenant_id, period=open_period)
            .first()
        )
        if not closed or closed.status != "CLOSED":
            raise HTTPException(409, "原期间必须为已关账状态")
        if not opened or opened.status == "CLOSED":
            raise HTTPException(409, "调整必须记入当前开放期间")
        if not lines:
            raise HTTPException(422, "调整凭证至少需要一行分录")

        prepared = []
        for i, line in enumerate(lines, start=1):
            debit = Decimal(str(line.get("debit") or 0))
            credit = Decimal(str(line.get("credit") or 0))
            prepared.append(
                (
                    line["account_code"],
                    line["account_name"],
                    debit,
                    credit,
                    line.get("project_code"),
                    line.get("summary") or reason,
                    line.get("customer_name"),
                    line.get("supplier_name"),
                    i,
                )
            )
        voucher = self._create_voucher_from_prepared(
            opened,
            actor,
            "CROSS_PERIOD_ADJ",
            f"跨期红冲:{closed_period} {reason}",
            prepared,
            is_adjustment=True,
        )
        entry = PeriodAdjustmentEntry(
            tenant_id=tenant_id,
            closed_period_id=closed.id,
            open_period_id=opened.id,
            voucher_id=voucher.id,
            adjustment_type=adjustment_type,
            reason=reason,
            created_by=actor.id,
            detail=None,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def _create_voucher(
        self,
        period: AccountingPeriod,
        actor: User,
        source_type: str,
        summary: str,
        lines: List[Tuple[str, str, Decimal, Decimal, Optional[str]]],
    ) -> GlVoucher:
        prepared = []
        for i, (code, name, debit, credit, project) in enumerate(lines, start=1):
            prepared.append((code, name, debit, credit, project, summary, None, None, i))
        return self._create_voucher_from_prepared(
            period, actor, source_type, summary, prepared, is_adjustment=False
        )

    def _create_voucher_from_prepared(
        self,
        period: AccountingPeriod,
        actor: User,
        source_type: str,
        summary: str,
        prepared: List[Tuple],
        is_adjustment: bool,
    ) -> GlVoucher:
        total_debit = sum((p[2] for p in prepared), ZERO)
        total_credit = sum((p[3] for p in prepared), ZERO)
        if total_debit != total_credit:
            raise HTTPException(
                422,
                f"凭证借贷不平衡: 借 {total_debit} / 贷 {total_credit}",
            )
        seq = (
            self.db.query(func.count(GlVoucher.id))
            .filter_by(tenant_id=period.tenant_id, period_id=period.id)
            .scalar()
            or 0
        ) + 1
        voucher_no = f"JZ-{period.period.replace('-', '')}-{seq:04d}"
        voucher = GlVoucher(
            tenant_id=period.tenant_id,
            period_id=period.id,
            voucher_no=voucher_no,
            voucher_date=period.end_date,
            source_type=source_type,
            summary=summary,
            total_debit=total_debit,
            total_credit=total_credit,
            is_balanced=True,
            is_adjustment=is_adjustment,
        )
        self.db.add(voucher)
        self.db.flush()
        for code, name, debit, credit, project, line_summary, customer, supplier, line_no in prepared:
            self.db.add(
                GlVoucherLine(
                    tenant_id=period.tenant_id,
                    voucher_id=voucher.id,
                    line_no=line_no,
                    account_code=code,
                    account_name=name,
                    summary=line_summary or summary,
                    debit=debit,
                    credit=credit,
                    project_code=project,
                    customer_name=customer,
                    supplier_name=supplier,
                )
            )
        self.db.flush()
        return voucher

    def _serialize(self, voucher: GlVoucher) -> Dict[str, Any]:
        lines = (
            self.db.query(GlVoucherLine)
            .filter_by(voucher_id=voucher.id)
            .order_by(GlVoucherLine.line_no)
            .all()
        )
        return {
            "id": voucher.id,
            "voucher_no": voucher.voucher_no,
            "voucher_date": voucher.voucher_date,
            "source_type": voucher.source_type,
            "summary": voucher.summary,
            "total_debit": voucher.total_debit,
            "total_credit": voucher.total_credit,
            "is_balanced": voucher.is_balanced,
            "is_adjustment": voucher.is_adjustment,
            "lines": [
                {
                    "line_no": ln.line_no,
                    "account_code": ln.account_code,
                    "account_name": ln.account_name,
                    "summary": ln.summary,
                    "debit": ln.debit,
                    "credit": ln.credit,
                    "project_code": ln.project_code,
                    "customer_name": ln.customer_name,
                    "supplier_name": ln.supplier_name,
                }
                for ln in lines
            ],
        }

    def _sum_project_cost(self, tenant_id, start, end, category: Optional[str]):
        try:
            from app.models.project import ProjectCost
        except Exception:
            return ZERO
        q = self.db.query(func.coalesce(func.sum(ProjectCost.amount), 0)).filter(
            ProjectCost.cost_date >= start,
            ProjectCost.cost_date <= end,
        )
        if hasattr(ProjectCost, "tenant_id"):
            q = q.filter(ProjectCost.tenant_id == tenant_id)
        if category and hasattr(ProjectCost, "cost_category"):
            q = q.filter(ProjectCost.cost_category == category)
        elif category and hasattr(ProjectCost, "cost_type"):
            q = q.filter(ProjectCost.cost_type == category)
        val = q.scalar()
        return Decimal(str(val or 0)).quantize(Decimal("0.01"))

    def _sum_timesheet_cost(self, tenant_id, start, end):
        try:
            from app.models.timesheet import Timesheet
        except Exception:
            return ZERO
        hours_col = getattr(Timesheet, "hours", None) or getattr(
            Timesheet, "work_hours", None
        )
        if hours_col is None:
            return ZERO
        q = self.db.query(func.coalesce(func.sum(hours_col), 0)).filter(
            Timesheet.work_date >= start,
            Timesheet.work_date <= end,
        )
        if hasattr(Timesheet, "tenant_id"):
            q = q.filter(Timesheet.tenant_id == tenant_id)
        hours = Decimal(str(q.scalar() or 0))
        # 简化：按 100 元/小时估算人工成本（无费率时）
        return (hours * Decimal("100")).quantize(Decimal("0.01"))

    def _sum_revenue_receipt(self, tenant_id, start, end):
        revenue = ZERO
        receipt = ZERO
        try:
            from app.models.business_support.sales_order import SalesOrder  # type: ignore
        except Exception:
            SalesOrder = None
        if SalesOrder is not None and hasattr(SalesOrder, "amount"):
            q = self.db.query(func.coalesce(func.sum(SalesOrder.amount), 0))
            if hasattr(SalesOrder, "tenant_id"):
                q = q.filter(SalesOrder.tenant_id == tenant_id)
            revenue = Decimal(str(q.scalar() or 0)).quantize(Decimal("0.01"))
        # 收款尽力扫描
        try:
            from app.models.finance import PaymentRecord  # type: ignore
        except Exception:
            PaymentRecord = None
        if PaymentRecord is not None:
            amount_col = getattr(PaymentRecord, "amount", None)
            date_col = getattr(PaymentRecord, "payment_date", None)
            if amount_col is not None and date_col is not None:
                q = self.db.query(func.coalesce(func.sum(amount_col), 0)).filter(
                    date_col >= start, date_col <= end
                )
                if hasattr(PaymentRecord, "tenant_id"):
                    q = q.filter(PaymentRecord.tenant_id == tenant_id)
                receipt = Decimal(str(q.scalar() or 0)).quantize(Decimal("0.01"))
        return revenue, receipt
