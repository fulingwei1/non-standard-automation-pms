# -*- coding: utf-8 -*-
"""标准会计凭证生成与借贷平衡硬校验。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.common.date_range import get_month_range_by_ym
from app.services.finance_voucher_export.account_mapping import (
    FinanceAccountMappingService,
)
from app.services.period_closing.voucher_accounting import ZERO, VoucherAccountingHelper
from app.services.project_profit_accounting.constants import (
    DEFAULT_ALLOCATION_SCHEME,
    SCHEME_SIMPLE_REVENUE,
    SCHEME_STANDARD_SCIENTIFIC,
)


class VoucherBalanceError(Exception):
    """借贷不平衡。"""

    def __init__(self, message: str, imbalances: List[Dict[str, Any]]):
        super().__init__(message)
        self.imbalances = imbalances


class FinanceVoucherGenerator:
    """按期间/项目生成标准化会计凭证预览。"""

    def __init__(self, db: Session):
        self.db = db
        self.mapping_svc = FinanceAccountMappingService(db)
        self.accounting = VoucherAccountingHelper(db)

    def generate_preview(
        self,
        tenant_id: int,
        period: str,
        *,
        project_id: Optional[int] = None,
        allocation_scheme: Optional[str] = None,
    ) -> Dict[str, Any]:
        year, month = int(period[:4]), int(period[5:7])
        start, end = get_month_range_by_ym(year, month)
        accounts = self.mapping_svc.get_map(tenant_id)
        scheme = allocation_scheme or self._resolve_scheme(tenant_id, year)

        material_amt, labor_amt, cogs_amt, after_sales_amt = (
            self.accounting.sum_split_costs(tenant_id, start, end)
        )
        if labor_amt <= 0:
            labor_amt = self.accounting.sum_timesheet_cost(tenant_id, start, end)

        # 可选项目过滤：当前汇总接口按租户汇总；项目维通过辅助核算写入
        vouchers: List[Dict[str, Any]] = []
        seq = 1

        if material_amt > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "MATERIAL_ISSUE",
                    f"{period} 材料领用结转",
                    [
                        self._line(accounts, "material_out", material_amt, ZERO, project_id),
                        self._line(accounts, "material", ZERO, material_amt, project_id),
                    ],
                )
            )
            seq += 1

        if labor_amt > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "LABOR",
                    f"{period} 人工工时结转",
                    [
                        self._line(accounts, "labor_cost", labor_amt, ZERO, project_id),
                        self._line(accounts, "labor", ZERO, labor_amt, project_id),
                    ],
                )
            )
            seq += 1

        moh = self._sum_manufacturing_overhead(tenant_id, start, end)
        if moh > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "MOH",
                    f"{period} 制造费用结转",
                    [
                        self._line(
                            accounts, "manufacturing_overhead", moh, ZERO, project_id
                        ),
                        self._line(
                            accounts,
                            "manufacturing_overhead_credit",
                            ZERO,
                            moh,
                            project_id,
                        ),
                    ],
                )
            )
            seq += 1

        # 终验前 → 主营业务成本；严禁混入售后
        if cogs_amt > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "PROJECT_COST",
                    f"{period} 项目成本结转(终验前实际成本)",
                    [
                        self._line(accounts, "project_cost", cogs_amt, ZERO, project_id),
                        self._line(accounts, "wip", ZERO, cogs_amt, project_id),
                    ],
                )
            )
            seq += 1

        # 终验后 → 期间费用，绝不冲减毛利
        if after_sales_amt > 0:
            after_code, after_name, is_post = accounts.get(
                "after_sales", ("6601.08", "销售费用-售后服务/质保费", True)
            )
            if after_code.startswith("5401") or not is_post:
                raise VoucherBalanceError(
                    "终验后费用科目配置非法：禁止计入主营业务成本",
                    [
                        {
                            "voucher_no": f"JZ-{period.replace('-', '')}-{seq:04d}",
                            "issue": "post_acceptance_to_cogs",
                            "account_code": after_code,
                            "amount": str(after_sales_amt),
                        }
                    ],
                )
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "AFTER_SALES",
                    f"{period} 售后/终验后期间费用结转",
                    [
                        {
                            "account_code": after_code,
                            "account_name": after_name,
                            "debit": after_sales_amt,
                            "credit": ZERO,
                            "project_code": self._project_code(project_id),
                            "department": None,
                            "customer_name": None,
                            "supplier_name": None,
                            "summary": f"{period} 终验后费用(期间费用)",
                            "is_post_acceptance": True,
                        },
                        self._line(accounts, "wip", ZERO, after_sales_amt, project_id),
                    ],
                )
            )
            seq += 1

        rd_amt = self._sum_rd_expense(tenant_id, start, end)
        if rd_amt > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "RD_EXPENSE",
                    f"{period} 研发费用结转",
                    [
                        self._line(accounts, "rd_expense", rd_amt, ZERO, project_id),
                        self._line(
                            accounts, "rd_expense_credit", ZERO, rd_amt, project_id
                        ),
                    ],
                )
            )
            seq += 1

        # 三费分摊结果
        alloc_vouchers, seq = self._build_allocation_vouchers(
            tenant_id, period, scheme, accounts, seq, project_id
        )
        vouchers.extend(alloc_vouchers)

        net_rev, tax_amt, receipt_amt = self.accounting.sum_revenue_receipt(
            tenant_id, start, end
        )
        gross_rev = net_rev + tax_amt
        if gross_rev > 0:
            lines = [self._line(accounts, "ar", gross_rev, ZERO, project_id)]
            if net_rev > 0:
                lines.append(self._line(accounts, "revenue", ZERO, net_rev, project_id))
            if tax_amt > 0:
                lines.append(self._line(accounts, "tax", ZERO, tax_amt, project_id))
            vouchers.append(
                self._build_voucher(
                    period, seq, "REVENUE", f"{period} 收入确认", lines
                )
            )
            seq += 1
        if receipt_amt > 0:
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "RECEIPT",
                    f"{period} 收款核销",
                    [
                        self._line(accounts, "bank", receipt_amt, ZERO, project_id),
                        self._line(accounts, "ar", ZERO, receipt_amt, project_id),
                    ],
                )
            )

        imbalances = self._collect_imbalances(vouchers)
        total_debit = sum((v["total_debit"] for v in vouchers), ZERO)
        total_credit = sum((v["total_credit"] for v in vouchers), ZERO)
        balanced = not imbalances and total_debit == total_credit

        return {
            "period": period,
            "project_id": project_id,
            "allocation_scheme": scheme,
            "vouchers": vouchers,
            "voucher_count": len(vouchers),
            "line_count": sum(len(v["lines"]) for v in vouchers),
            "total_debit": total_debit,
            "total_credit": total_credit,
            "balanced": balanced,
            "imbalances": imbalances,
            "post_acceptance_guard": {
                "rule": "终验后领料与费用只进期间费用，绝不冲减主营业务成本或毛利",
                "after_sales_amount": after_sales_amt,
                "cogs_amount": cogs_amt,
            },
        }

    def assert_balanced(self, preview: Dict[str, Any]) -> None:
        if preview.get("balanced"):
            return
        raise VoucherBalanceError(
            "凭证借贷不平衡，禁止导出",
            preview.get("imbalances") or [],
        )

    def _build_voucher(
        self,
        period: str,
        seq: int,
        source_type: str,
        summary: str,
        lines: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        total_debit = sum((Decimal(str(ln["debit"])) for ln in lines), ZERO)
        total_credit = sum((Decimal(str(ln["credit"])) for ln in lines), ZERO)
        voucher_no = f"JZ-{period.replace('-', '')}-{seq:04d}"
        for i, ln in enumerate(lines, start=1):
            ln["line_no"] = i
            ln["debit"] = Decimal(str(ln["debit"]))
            ln["credit"] = Decimal(str(ln["credit"]))
            if not ln.get("summary"):
                ln["summary"] = summary
        return {
            "voucher_no": voucher_no,
            "voucher_date": f"{period}-01" if len(period) == 7 else period,
            "source_type": source_type,
            "summary": summary,
            "total_debit": total_debit,
            "total_credit": total_credit,
            "is_balanced": total_debit == total_credit,
            "lines": lines,
        }

    def _line(
        self,
        accounts: Dict[str, Tuple[str, str, bool]],
        key: str,
        debit: Decimal,
        credit: Decimal,
        project_id: Optional[int],
        *,
        department: Optional[str] = None,
        customer_name: Optional[str] = None,
        supplier_name: Optional[str] = None,
        summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        code, name, is_post = accounts.get(key, (key, key, False))
        return {
            "account_code": code,
            "account_name": name,
            "debit": debit,
            "credit": credit,
            "project_code": self._project_code(project_id),
            "department": department,
            "customer_name": customer_name,
            "supplier_name": supplier_name,
            "summary": summary,
            "is_post_acceptance": is_post,
        }

    def _project_code(self, project_id: Optional[int]) -> Optional[str]:
        if not project_id:
            return None
        try:
            from app.models.project import Project

            p = self.db.query(Project).filter(Project.id == project_id).first()
            return getattr(p, "code", None) if p else str(project_id)
        except Exception:
            return str(project_id)

    def _resolve_scheme(self, tenant_id: int, fiscal_year: int) -> str:
        try:
            from app.services.project_profit_accounting.scheme_config import (
                get_default_scheme,
            )

            return get_default_scheme(self.db, tenant_id, fiscal_year)
        except Exception:
            return DEFAULT_ALLOCATION_SCHEME

    def _sum_manufacturing_overhead(self, tenant_id, start, end) -> Decimal:
        try:
            from app.models.project import ProjectCost

            q = self.db.query(ProjectCost).filter(
                ProjectCost.cost_date >= start,
                ProjectCost.cost_date <= end,
            )
            if hasattr(ProjectCost, "tenant_id"):
                q = q.filter(ProjectCost.tenant_id == tenant_id)
            total = ZERO
            for row in q.all():
                cost_type = (getattr(row, "cost_type", None) or "").upper()
                if cost_type in {"MOH", "MANUFACTURING", "OVERHEAD", "制造费用"}:
                    if self.accounting.is_actual_basis(row):
                        total += Decimal(str(getattr(row, "amount", 0) or 0))
            return total
        except Exception:
            return ZERO

    def _sum_rd_expense(self, tenant_id, start, end) -> Decimal:
        try:
            from app.models.project import ProjectCost

            q = self.db.query(ProjectCost).filter(
                ProjectCost.cost_date >= start,
                ProjectCost.cost_date <= end,
            )
            if hasattr(ProjectCost, "tenant_id"):
                q = q.filter(ProjectCost.tenant_id == tenant_id)
            total = ZERO
            for row in q.all():
                cost_type = (getattr(row, "cost_type", None) or "").upper()
                source = (getattr(row, "source_module", None) or "").lower()
                if cost_type.startswith("RD") or source in {"rd", "rd_project"}:
                    if self.accounting.is_actual_basis(row):
                        total += Decimal(str(getattr(row, "amount", 0) or 0))
            return total
        except Exception:
            return ZERO

    def _build_allocation_vouchers(
        self,
        tenant_id: int,
        period: str,
        scheme: str,
        accounts: Dict[str, Tuple[str, str, bool]],
        seq: int,
        project_id: Optional[int],
    ) -> Tuple[List[Dict[str, Any]], int]:
        vouchers: List[Dict[str, Any]] = []
        sales = admin = finance = ZERO
        try:
            from app.models.project_profit_accounting import (
                CommonPeriodExpensePool,
                ProjectPeriodExpenseAllocation,
            )

            pools = (
                self.db.query(CommonPeriodExpensePool)
                .filter(
                    CommonPeriodExpensePool.tenant_id == tenant_id,
                    CommonPeriodExpensePool.period == period,
                )
                .all()
            )
            for pool in pools:
                et = (getattr(pool, "expense_class", None) or "").upper()
                amt = Decimal(str(getattr(pool, "amount", 0) or 0))
                if et in {"SELLING", "SALES", "销售费用"}:
                    sales += amt
                elif et in {"ADMIN", "管理费用"}:
                    admin += amt
                elif et in {"FINANCE", "财务费用"}:
                    finance += amt

            # 若有项目分摊明细且指定了项目，改用项目分摊额
            if project_id:
                allocs = (
                    self.db.query(ProjectPeriodExpenseAllocation)
                    .filter(
                        ProjectPeriodExpenseAllocation.tenant_id == tenant_id,
                        ProjectPeriodExpenseAllocation.allocation_period == period,
                        ProjectPeriodExpenseAllocation.project_id == project_id,
                    )
                    .all()
                )
                if allocs:
                    sales = admin = finance = ZERO
                    for a in allocs:
                        et = (getattr(a, "expense_class", None) or "").upper()
                        amt = Decimal(str(getattr(a, "amount", 0) or 0))
                        if et in {"SELLING", "SALES"}:
                            sales += amt
                        elif et == "ADMIN":
                            admin += amt
                        elif et == "FINANCE":
                            finance += amt
        except Exception:
            pass

        label = (
            "标准科学版"
            if scheme == SCHEME_STANDARD_SCIENTIFIC
            else ("极简一致版" if scheme == SCHEME_SIMPLE_REVENUE else scheme)
        )
        for key, amt, name in (
            ("selling_expense", sales, "销售费用"),
            ("admin_expense", admin, "管理费用"),
            ("finance_expense", finance, "财务费用"),
        ):
            if amt <= 0:
                continue
            vouchers.append(
                self._build_voucher(
                    period,
                    seq,
                    "ALLOCATION",
                    f"{period} 三费分摊-{name}({label})",
                    [
                        self._line(accounts, key, amt, ZERO, project_id),
                        self._line(
                            accounts, "allocation_clearing", ZERO, amt, project_id
                        ),
                    ],
                )
            )
            seq += 1
        return vouchers, seq

    @staticmethod
    def _collect_imbalances(vouchers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        imbalances = []
        for v in vouchers:
            debit = Decimal(str(v["total_debit"]))
            credit = Decimal(str(v["total_credit"]))
            if debit != credit:
                imbalances.append(
                    {
                        "voucher_no": v["voucher_no"],
                        "source_type": v["source_type"],
                        "summary": v["summary"],
                        "total_debit": str(debit),
                        "total_credit": str(credit),
                        "difference": str(debit - credit),
                    }
                )
        return imbalances
