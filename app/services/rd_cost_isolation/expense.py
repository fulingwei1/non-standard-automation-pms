# -*- coding: utf-8 -*-
"""研发差旅/报销重分类（ZG-088 / ZG-161）"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.rd_cost_isolation import RdExpenseReclassification
from app.schemas.rd_cost_isolation import ExpenseReclassCreate
from app.services.rd_cost_isolation.constants import (
    is_rd_account,
    tenant_filter,
    to_decimal,
)


class ExpenseMixin:
    db: Session
    tenant_id: int
    user_id: Optional[int]

    def create_expense_reclass(
        self, data: ExpenseReclassCreate
    ) -> RdExpenseReclassification:
        debit, credit, journal = self._build_journal(
            data.expense_nature, data.original_account, to_decimal(data.amount)
        )
        before_rd, after_rd = self._rd_impact(
            data.expense_nature, data.original_account, to_decimal(data.amount)
        )
        self._validate_expense_mismatch(data)
        row = RdExpenseReclassification(
            tenant_id=self.tenant_id,
            expense_ref=data.expense_ref,
            employee_name=data.employee_name,
            expense_date=data.expense_date,
            amount=to_decimal(data.amount),
            expense_type=data.expense_type,
            original_account=data.original_account,
            expense_nature=data.expense_nature,
            suggested_debit_account=debit,
            suggested_credit_account=credit,
            journal_suggestion=journal,
            status="PENDING",
            before_rd_amount=before_rd,
            after_rd_amount=after_rd,
            notes=data.notes,
            created_by=self.user_id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _validate_expense_mismatch(self, data: ExpenseReclassCreate) -> None:
        nature = data.expense_nature
        original = data.original_account
        if nature == "MISMATCH_TO_RD" and not is_rd_account(original):
            raise HTTPException(
                status_code=400,
                detail="交付差旅混入研发费用场景要求原科目为研发费用",
            )
        if nature == "PURE_RD" and not is_rd_account(original):
            raise HTTPException(
                status_code=400,
                detail="纯研发差旅原科目应为研发费用",
            )

    def _build_journal(
        self, nature: str, original: str, amount: Decimal
    ) -> Tuple[str, str, str]:
        amt = f"{amount:.2f}"
        if nature == "PURE_RD":
            return "6604", original, f"借：研发费用 6604 {amt}；贷：{original} {amt}"
        if nature == "CUSTOMER_DELIVERY":
            return "1471", "6604", f"借：合同履约成本 1471 {amt}；贷：研发费用 6604 {amt}"
        if nature == "MISMATCH_TO_PROD":
            return "6604", "5001", f"借：研发费用 6604 {amt}；贷：生产成本 5001 {amt}"
        if nature == "MISMATCH_TO_RD":
            return "1471", "6604", f"借：合同履约成本 1471 {amt}；贷：研发费用 6604 {amt}"
        raise HTTPException(status_code=400, detail="无效费用性质")

    def _rd_impact(
        self, nature: str, original: str, amount: Decimal
    ) -> Tuple[Decimal, Decimal]:
        before = amount if is_rd_account(original) else Decimal("0")
        if nature in ("CUSTOMER_DELIVERY", "MISMATCH_TO_RD"):
            after = Decimal("0")
        elif nature == "MISMATCH_TO_PROD":
            after = amount
            before = Decimal("0")
        else:
            after = before
        return before, after

    def process_expense_reclass(
        self, reclass_id: int, action: str, notes: Optional[str] = None
    ) -> RdExpenseReclassification:
        row = self._get_expense(reclass_id)
        if row.status != "PENDING":
            raise HTTPException(status_code=400, detail="记录已处理")
        if action == "RECLASSIFY":
            row.status = "RECLASSIFIED"
        elif action == "DISMISS":
            row.status = "DISMISSED"
        else:
            raise HTTPException(status_code=400, detail="无效动作")
        if notes:
            row.notes = notes
        row.processed_by = self.user_id
        row.processed_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_expense_reclass(
        self, status_filter: Optional[str] = None
    ) -> List[RdExpenseReclassification]:
        query = tenant_filter(
            self.db.query(RdExpenseReclassification),
            RdExpenseReclassification,
            self.tenant_id,
        )
        if status_filter:
            query = query.filter(RdExpenseReclassification.status == status_filter)
        return query.order_by(RdExpenseReclassification.id.desc()).all()

    def _get_expense(self, reclass_id: int) -> RdExpenseReclassification:
        row = (
            tenant_filter(
                self.db.query(RdExpenseReclassification),
                RdExpenseReclassification,
                self.tenant_id,
            )
            .filter(RdExpenseReclassification.id == reclass_id)
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="重分类记录不存在")
        return row
