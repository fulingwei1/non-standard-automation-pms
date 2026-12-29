# -*- coding: utf-8 -*-
"""存货业财对账 / 外币银行差异 / 合并抵消 / 财务报告签审 / 导出。"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from decimal import Decimal
from io import StringIO
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.common.pagination import PaginationParams
from app.common.query_filters import apply_pagination
from app.models.itgc_group_consolidation import (
    FinancialReportChecklist,
    FxBankReconciliation,
    GroupConsolidationElimination,
    InventoryGlReconciliation,
    ItgcBackupDrill,
    ItgcChangeRequest,
    ItgcControlAssessment,
    ItgcPrivilegedOp,
)
from app.models.user import User
from app.schemas.itgc_group_consolidation import (
    EliminationLine,
    FxBankReconciliationCreate,
    GroupConsolidationEliminationCreate,
    InventoryGlReconciliationCreate,
)
from app.services.itgc_group_consolidation.constants import EQ_CHECKLIST_ITEMS
from app.services.itgc_group_consolidation.helpers import ZERO, money, rate, tenant_get


class FinanceOpsMixin:
    db: Session

    def create_inventory_recon(
        self, tenant_id: int, data: InventoryGlReconciliationCreate, actor: User
    ) -> InventoryGlReconciliation:
        gl_total = money(data.gl_1403) + money(data.gl_1405) + money(data.gl_1406)
        pms = money(data.pms_balance)
        difference = pms - gl_total
        row = InventoryGlReconciliation(
            tenant_id=tenant_id,
            period=data.period,
            entity_code=data.entity_code,
            entity_name=data.entity_name,
            pms_balance=pms,
            gl_1403=money(data.gl_1403),
            gl_1405=money(data.gl_1405),
            gl_1406=money(data.gl_1406),
            gl_total=gl_total,
            difference_amount=difference,
            diff_provisional=money(data.diff_provisional),
            diff_in_transit=money(data.diff_in_transit),
            diff_goods_issued=money(data.diff_goods_issued),
            diff_stocktake_loss=money(data.diff_stocktake_loss),
            diff_other=money(data.diff_other),
            status="OPEN",
            prepared_by=actor.id,
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_inventory_recons(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        period: Optional[str] = None,
    ) -> Tuple[List[InventoryGlReconciliation], int]:
        q = self.db.query(InventoryGlReconciliation).filter_by(tenant_id=tenant_id)
        if period:
            q = q.filter(InventoryGlReconciliation.period == period)
        q = q.order_by(InventoryGlReconciliation.id.desc())
        total = q.count()
        return apply_pagination(q, pagination.offset, pagination.limit).all(), total

    def create_fx_bank_recon(
        self, tenant_id: int, data: FxBankReconciliationCreate, actor: User
    ) -> FxBankReconciliation:
        book_fx = money(data.book_fx_balance)
        closing = rate(data.closing_rate)
        expected = money(book_fx * closing)
        book_cny = money(data.book_cny)
        fx_adj = expected - book_cny
        bank_bal = money(data.bank_confirm_balance)
        bank_diff = book_fx - bank_bal
        row = FxBankReconciliation(
            tenant_id=tenant_id,
            period=data.period,
            entity_code=data.entity_code,
            entity_name=data.entity_name,
            currency=data.currency,
            bank_account=data.bank_account,
            book_fx_balance=book_fx,
            closing_rate=closing,
            expected_cny=expected,
            book_cny=book_cny,
            fx_gain_loss_adj=fx_adj,
            bank_confirm_balance=bank_bal,
            bank_diff=bank_diff,
            adjust_status="OPEN",
            prepared_by=actor.id,
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_fx_bank_recons(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        period: Optional[str] = None,
    ) -> Tuple[List[FxBankReconciliation], int]:
        q = self.db.query(FxBankReconciliation).filter_by(tenant_id=tenant_id)
        if period:
            q = q.filter(FxBankReconciliation.period == period)
        q = q.order_by(FxBankReconciliation.id.desc())
        total = q.count()
        return apply_pagination(q, pagination.offset, pagination.limit).all(), total

    def _sum_lines(self, lines: List[EliminationLine]) -> Tuple[Decimal, Decimal, bool]:
        debit = sum((money(ln.debit) for ln in lines), ZERO)
        credit = sum((money(ln.credit) for ln in lines), ZERO)
        return debit, credit, debit == credit

    def create_elimination(
        self,
        tenant_id: int,
        data: GroupConsolidationEliminationCreate,
        actor: User,
    ) -> GroupConsolidationElimination:
        debit, credit, balanced = self._sum_lines(data.lines)
        row = GroupConsolidationElimination(
            tenant_id=tenant_id,
            period=data.period,
            elim_no=data.elim_no,
            elim_type=data.elim_type,
            description=data.description,
            debit_amount=debit,
            credit_amount=credit,
            is_balanced=balanced,
            status="DRAFT",
            lines_json=json.dumps(
                [ln.model_dump(mode="json") for ln in data.lines], ensure_ascii=False
            ),
            prepared_by=actor.id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def post_elimination(
        self, tenant_id: int, elim_id: int, actor: User
    ) -> GroupConsolidationElimination:
        row = tenant_get(self.db, GroupConsolidationElimination, tenant_id, elim_id)
        if row.status in ("POSTED", "LOCKED"):
            raise HTTPException(409, f"当前状态不可过账: {row.status}")
        if not row.is_balanced or row.debit_amount != row.credit_amount:
            raise HTTPException(422, "合并抵消借贷不平衡，禁止过账/锁稿")
        row.status = "POSTED"
        row.posted_by = actor.id
        row.posted_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(row)
        return row

    def lock_elimination(
        self, tenant_id: int, elim_id: int, actor: User
    ) -> GroupConsolidationElimination:
        row = tenant_get(self.db, GroupConsolidationElimination, tenant_id, elim_id)
        if row.status != "POSTED":
            raise HTTPException(422, "仅已过账底稿可锁稿")
        if not row.is_balanced:
            raise HTTPException(422, "合并抵消借贷不平衡，禁止过账/锁稿")
        row.status = "LOCKED"
        row.locked_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_eliminations(
        self,
        tenant_id: int,
        pagination: PaginationParams,
        period: Optional[str] = None,
    ) -> Tuple[List[GroupConsolidationElimination], int]:
        q = self.db.query(GroupConsolidationElimination).filter_by(tenant_id=tenant_id)
        if period:
            q = q.filter(GroupConsolidationElimination.period == period)
        q = q.order_by(GroupConsolidationElimination.id.desc())
        total = q.count()
        return apply_pagination(q, pagination.offset, pagination.limit).all(), total

    def ensure_checklist(
        self, tenant_id: int, period: str
    ) -> List[FinancialReportChecklist]:
        rows = (
            self.db.query(FinancialReportChecklist)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        by_code = {r.item_code: r for r in rows}
        created = False
        for code, name in EQ_CHECKLIST_ITEMS:
            if code not in by_code:
                self.db.add(
                    FinancialReportChecklist(
                        tenant_id=tenant_id,
                        period=period,
                        item_code=code,
                        item_name=name,
                        status="OPEN",
                    )
                )
                created = True
        if created:
            self.db.commit()
        return (
            self.db.query(FinancialReportChecklist)
            .filter_by(tenant_id=tenant_id, period=period)
            .order_by(FinancialReportChecklist.item_code)
            .all()
        )

    def sign_checklist(
        self,
        tenant_id: int,
        item_id: int,
        role: str,
        signer_id: int,
        evidence_path: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> FinancialReportChecklist:
        row = tenant_get(self.db, FinancialReportChecklist, tenant_id, item_id)
        now = datetime.utcnow()
        if role == "preparer":
            if row.status not in ("OPEN", "PREPARED"):
                raise HTTPException(422, f"当前状态不可制表签审: {row.status}")
            row.preparer_id = signer_id
            row.preparer_signed_at = now
            row.status = "PREPARED"
        elif role == "finance_manager":
            if row.status != "PREPARED":
                raise HTTPException(422, "须先完成制表人签审")
            if row.preparer_id == signer_id:
                raise HTTPException(422, "SOD硬拦截：财务经理不得与制表人为同一人")
            row.finance_manager_id = signer_id
            row.manager_signed_at = now
            row.status = "MANAGER_SIGNED"
        elif role == "cfo":
            if row.status != "MANAGER_SIGNED":
                raise HTTPException(422, "须先完成财务经理签审")
            if signer_id in {row.preparer_id, row.finance_manager_id}:
                raise HTTPException(
                    422, "SOD硬拦截：CFO 不得与制表人/财务经理为同一人"
                )
            row.cfo_id = signer_id
            row.cfo_signed_at = now
            row.status = "CFO_SIGNED"
        else:
            raise HTTPException(422, f"无效签审角色: {role}")
        if evidence_path:
            row.evidence_path = evidence_path
        if remark is not None:
            row.remark = remark
        self.db.commit()
        self.db.refresh(row)
        return row

    def build_audit_pack(self, tenant_id: int, period: str) -> Dict[str, Any]:
        changes = self.db.query(ItgcChangeRequest).filter_by(tenant_id=tenant_id).all()
        drills = self.db.query(ItgcBackupDrill).filter_by(tenant_id=tenant_id).all()
        privs = self.db.query(ItgcPrivilegedOp).filter_by(tenant_id=tenant_id).all()
        controls = (
            self.db.query(ItgcControlAssessment)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        inv = (
            self.db.query(InventoryGlReconciliation)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        fx = (
            self.db.query(FxBankReconciliation)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        elims = (
            self.db.query(GroupConsolidationElimination)
            .filter_by(tenant_id=tenant_id, period=period)
            .all()
        )
        checks = self.ensure_checklist(tenant_id, period)

        def dump(rows):
            return [
                {c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows
            ]

        return {
            "period": period,
            "generated_at": datetime.utcnow().isoformat(),
            "itgc": {
                "change_requests": dump(changes),
                "backup_drills": dump(drills),
                "privileged_ops": dump(privs),
                "control_assessments": dump(controls),
            },
            "inventory_fx": {
                "inventory_gl_reconciliations": dump(inv),
                "fx_bank_reconciliations": dump(fx),
            },
            "group_finance": {
                "consolidations": dump(elims),
                "financial_report_checklists": dump(checks),
            },
        }

    def export_csv(self, tenant_id: int, period: str) -> str:
        pack = self.build_audit_pack(tenant_id, period)
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(["section", "key", "value"])
        for section, payload in pack.items():
            if section in ("period", "generated_at"):
                writer.writerow([section, "", payload])
                continue
            for key, rows in payload.items():
                writer.writerow(
                    [section, key, json.dumps(rows, ensure_ascii=False, default=str)]
                )
        return buf.getvalue()
