# -*- coding: utf-8 -*-
"""研发支出辅助账归集与六大类汇总（含其他相关费用≤10%校验）。"""

from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.rd_tax_ledger import RdTaxExpenseEntry, RdTaxProject
from app.services.rd_tax_ledger.config_service import RdTaxConfigService
from app.services.rd_tax_ledger.constants import (
    BASE_CATEGORIES,
    EXPENSE_ALLOWED_STATUSES,
    EXPENSE_CATEGORIES,
    EXPENSE_BLOCKED_STATUSES,
    OTHER_CATEGORY,
)


class RdTaxExpenseService:
    def __init__(self, db: Session):
        self.db = db
        self.config = RdTaxConfigService(db)

    def _get_project(self, tenant_id: int, project_id: int) -> RdTaxProject:
        project = (
            self.db.query(RdTaxProject)
            .filter(
                RdTaxProject.tenant_id == tenant_id,
                RdTaxProject.id == project_id,
                RdTaxProject.is_active.is_(True),
            )
            .first()
        )
        if not project:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="研发立项不存在")
        return project

    def _assert_can_add_expense(self, project: RdTaxProject):
        """合规红线：未立项不得归集；结题后不得继续新增。"""
        if project.status in EXPENSE_BLOCKED_STATUSES or project.status not in EXPENSE_ALLOWED_STATUSES:
            if project.status in ("DRAFT", "PENDING_APPROVAL"):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="未立项不得归集研发费用（合规红线）",
                )
            if project.status in ("CLOSED", "TERMINATED"):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="结题后不得继续新增研发费用（合规红线）",
                )
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=f"当前项目状态 {project.status} 不可归集费用",
            )

    def create(self, tenant_id: int, data: dict) -> RdTaxExpenseEntry:
        project = self._get_project(tenant_id, data["project_id"])
        self._assert_can_add_expense(project)
        category = data["category"]
        if category not in EXPENSE_CATEGORIES:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="无效的费用大类")
        amount = Decimal(str(data["amount"]))
        deductible = data.get("deductible_amount")
        if deductible is None:
            deductible = amount
        else:
            deductible = Decimal(str(deductible))
        entry = RdTaxExpenseEntry(
            tenant_id=tenant_id,
            project_id=project.id,
            fiscal_year=data["fiscal_year"],
            expense_date=data["expense_date"],
            category=category,
            amount=amount,
            deductible_amount=deductible,
            description=data.get("description"),
            voucher_no=data.get("voucher_no"),
        )
        self.db.add(entry)
        # 若已立项但未启动，首次归集费用时自动进入执行中
        if project.status == "APPROVED":
            project.status = "IN_PROGRESS"
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_entries(
        self,
        tenant_id: int,
        fiscal_year: Optional[int],
        project_id: Optional[int],
        offset: int,
        limit: int,
    ) -> Tuple[List[RdTaxExpenseEntry], int]:
        query = self.db.query(RdTaxExpenseEntry).filter(
            RdTaxExpenseEntry.tenant_id == tenant_id,
            RdTaxExpenseEntry.is_active.is_(True),
        )
        if fiscal_year is not None:
            query = query.filter(RdTaxExpenseEntry.fiscal_year == fiscal_year)
        if project_id is not None:
            query = query.filter(RdTaxExpenseEntry.project_id == project_id)
        total = query.count()
        items = apply_pagination(
            query.order_by(
                RdTaxExpenseEntry.expense_date.desc(), RdTaxExpenseEntry.id.desc()
            ),
            offset,
            limit,
        ).all()
        return items, total

    def _project_category_totals(
        self, tenant_id: int, project_id: int, fiscal_year: int
    ) -> dict:
        rows = (
            self.db.query(
                RdTaxExpenseEntry.category,
                func.coalesce(func.sum(RdTaxExpenseEntry.amount), 0),
                func.coalesce(func.sum(RdTaxExpenseEntry.deductible_amount), 0),
            )
            .filter(
                RdTaxExpenseEntry.tenant_id == tenant_id,
                RdTaxExpenseEntry.project_id == project_id,
                RdTaxExpenseEntry.fiscal_year == fiscal_year,
                RdTaxExpenseEntry.is_active.is_(True),
            )
            .group_by(RdTaxExpenseEntry.category)
            .all()
        )
        totals = {
            cat: {"amount": Decimal("0"), "deductible": Decimal("0")}
            for cat in EXPENSE_CATEGORIES
        }
        for category, amount, deductible in rows:
            if category in totals:
                totals[category] = {
                    "amount": Decimal(str(amount)),
                    "deductible": Decimal(str(deductible)),
                }
        return totals

    def _check_other_cap(
        self, totals: dict, cap_ratio: Decimal
    ) -> Tuple[bool, Optional[str]]:
        base = sum(
            (totals[c]["amount"] for c in BASE_CATEGORIES), Decimal("0")
        )
        other = totals[OTHER_CATEGORY]["amount"]
        if base <= 0:
            if other > 0:
                return False, "前五类费用为 0 时不得归集其他相关费用"
            return True, None
        cap = (base * cap_ratio / Decimal("100")).quantize(Decimal("0.01"))
        if other > cap:
            return (
                False,
                f"其他相关费用 {other} 超过前五类合计的 {cap_ratio}% 限额 {cap}",
            )
        return True, None

    def build_auxiliary_preview(
        self, tenant_id: int, fiscal_year: int, project_id: Optional[int] = None
    ) -> dict:
        cap_ratio = self.config.other_cap_ratio(tenant_id)
        project_query = self.db.query(RdTaxProject).filter(
            RdTaxProject.tenant_id == tenant_id,
            RdTaxProject.is_active.is_(True),
        )
        if project_id is not None:
            project_query = project_query.filter(RdTaxProject.id == project_id)
        # 仅包含本年度有费用或指定项目的立项
        expense_project_ids = (
            self.db.query(RdTaxExpenseEntry.project_id)
            .filter(
                RdTaxExpenseEntry.tenant_id == tenant_id,
                RdTaxExpenseEntry.fiscal_year == fiscal_year,
                RdTaxExpenseEntry.is_active.is_(True),
            )
            .distinct()
        )
        if project_id is None:
            project_query = project_query.filter(
                RdTaxProject.id.in_(expense_project_ids)
            )
        projects = project_query.order_by(RdTaxProject.id.asc()).all()

        summaries = []
        grand_amount = Decimal("0")
        grand_deductible = Decimal("0")
        for project in projects:
            totals = self._project_category_totals(tenant_id, project.id, fiscal_year)
            categories = []
            total_amount = Decimal("0")
            total_deductible = Decimal("0")
            for cat, label in EXPENSE_CATEGORIES.items():
                amount = totals[cat]["amount"]
                deductible = totals[cat]["deductible"]
                categories.append(
                    {
                        "category": cat,
                        "category_label": label,
                        "amount": amount,
                        "deductible_amount": deductible,
                    }
                )
                total_amount += amount
                total_deductible += deductible
            ok, msg = self._check_other_cap(totals, cap_ratio)
            summaries.append(
                {
                    "project_id": project.id,
                    "initiation_no": project.initiation_no,
                    "project_name": project.project_name,
                    "categories": categories,
                    "total_amount": total_amount,
                    "total_deductible": total_deductible,
                    "other_cap_ok": ok,
                    "other_cap_message": msg,
                }
            )
            grand_amount += total_amount
            grand_deductible += total_deductible

        return {
            "fiscal_year": fiscal_year,
            "projects": summaries,
            "grand_total_amount": grand_amount,
            "grand_total_deductible": grand_deductible,
            "other_cap_ratio": cap_ratio,
        }

    def year_total(self, tenant_id: int, fiscal_year: int) -> Decimal:
        value = (
            self.db.query(func.coalesce(func.sum(RdTaxExpenseEntry.amount), 0))
            .filter(
                RdTaxExpenseEntry.tenant_id == tenant_id,
                RdTaxExpenseEntry.fiscal_year == fiscal_year,
                RdTaxExpenseEntry.is_active.is_(True),
            )
            .scalar()
        )
        return Decimal(str(value or 0))
