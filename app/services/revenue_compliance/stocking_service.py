# -*- coding: utf-8 -*-
"""先备货 / 先发货后签合同合规治理。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.assembly_shipping import ShipmentOrder
from app.models.revenue_compliance import PreContractStockingRecord
from app.models.sales.contracts import Contract
from app.models.user import User
from app.utils.number_generator import generate_sequential_no
from app.services.revenue_compliance.constants import (
    SIGNED_CONTRACT_STATUSES,
    STOCKING_APPROVED,
    STOCKING_CONTRACTED,
    STOCKING_NO_PREFIX,
    STOCKING_OVERDUE,
    STOCKING_PENDING,
    TRIGGER_SHIPMENT,
    TRIGGER_STOCKING,
)
from app.services.revenue_compliance.helpers import money, require_tenant_id


class PreContractStockingService:
    """无合同先备货/先发货特批台账。"""

    def __init__(self, db: Session):
        self.db = db

    def list_records(
        self,
        user: User,
        pagination,
        *,
        keyword: Optional[str] = None,
        status_filter: Optional[str] = None,
        overdue_only: bool = False,
    ) -> Dict[str, Any]:
        tid = require_tenant_id(user)
        self.refresh_overdue(tid)
        q = self.db.query(PreContractStockingRecord).filter(
            PreContractStockingRecord.tenant_id == tid
        )
        if status_filter:
            q = q.filter(PreContractStockingRecord.status == status_filter)
        if overdue_only:
            q = q.filter(PreContractStockingRecord.is_overdue.is_(True))
        if keyword:
            q = apply_keyword_filter(
                q,
                PreContractStockingRecord,
                keyword,
                ["stocking_no", "special_reason", "trigger_ref", "remark"],
            )
        total = q.count()
        items = apply_pagination(
            q.order_by(PreContractStockingRecord.id.desc()),
            pagination.offset,
            pagination.limit,
        ).all()
        return {
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
            "pages": (total + pagination.page_size - 1) // pagination.page_size
            if pagination.page_size
            else 0,
        }

    def create_special_approval(
        self,
        user: User,
        *,
        special_reason: str,
        estimated_amount: Decimal,
        approver_id: int,
        expected_contract_date: date,
        first_action_date: Optional[date] = None,
        project_id: Optional[int] = None,
        opportunity_id: Optional[int] = None,
        trigger_type: str = TRIGGER_STOCKING,
        trigger_ref: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> PreContractStockingRecord:
        tid = require_tenant_id(user)
        if not (special_reason or "").strip():
            raise HTTPException(400, "必须登记特批原因")
        if approver_id == user.id:
            raise HTTPException(400, "审批人不得与申请人相同")
        if expected_contract_date < (first_action_date or date.today()):
            raise HTTPException(400, "预计补签截止日不得早于首次备货/发货日")

        stocking_no = generate_sequential_no(
            self.db,
            PreContractStockingRecord,
            "stocking_no",
            STOCKING_NO_PREFIX,
            tenant_id=tid,
        )
        row = PreContractStockingRecord(
            tenant_id=tid,
            stocking_no=stocking_no,
            project_id=project_id,
            opportunity_id=opportunity_id,
            trigger_type=trigger_type or TRIGGER_STOCKING,
            trigger_ref=trigger_ref,
            first_action_date=first_action_date or date.today(),
            estimated_amount=money(estimated_amount),
            special_reason=special_reason.strip(),
            applicant_id=user.id,
            approver_id=approver_id,
            expected_contract_date=expected_contract_date,
            status=STOCKING_PENDING,
            is_overdue=False,
            revenue_blocked=True,
            remark=remark,
            created_by=user.id,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def approve(
        self, user: User, stocking_id: int, note: Optional[str] = None
    ) -> PreContractStockingRecord:
        tid = require_tenant_id(user)
        row = self._get(tid, stocking_id)
        if row.approver_id != user.id:
            raise HTTPException(403, "仅指定审批人可审批该特批单")
        if row.applicant_id == user.id:
            raise HTTPException(400, "审批人不得与申请人相同")
        if row.status not in (STOCKING_PENDING, STOCKING_OVERDUE):
            raise HTTPException(400, f"当前状态 {row.status} 不可审批")
        row.status = STOCKING_APPROVED
        row.approved_at = datetime.utcnow()
        row.revenue_blocked = True
        if note:
            row.remark = ((row.remark or "") + f"\n审批意见: {note}").strip()
        self.db.commit()
        self.db.refresh(row)
        return row

    def link_contract(
        self,
        user: User,
        stocking_id: int,
        contract_id: int,
        actual_contract_date: Optional[date] = None,
    ) -> PreContractStockingRecord:
        """补签合同回填闭环。"""
        tid = require_tenant_id(user)
        row = self._get(tid, stocking_id)
        contract = (
            self.db.query(Contract)
            .filter(Contract.tenant_id == tid, Contract.id == contract_id)
            .first()
        )
        if not contract:
            raise HTTPException(404, "合同不存在")
        if (contract.status or "").upper() not in SIGNED_CONTRACT_STATUSES:
            raise HTTPException(400, "仅可关联已签署/执行中的正式合同")

        signed_date = actual_contract_date or contract.signing_date or date.today()
        row.contract_id = contract_id
        row.actual_contract_date = signed_date
        row.days_to_contract = (signed_date - row.first_action_date).days
        row.status = STOCKING_CONTRACTED
        row.is_overdue = False
        row.revenue_blocked = False
        if not row.project_id and contract.project_id:
            row.project_id = contract.project_id
        self.db.commit()
        self.db.refresh(row)
        return row

    def refresh_overdue(self, tenant_id: int, as_of: Optional[date] = None) -> int:
        today = as_of or date.today()
        rows = (
            self.db.query(PreContractStockingRecord)
            .filter(
                PreContractStockingRecord.tenant_id == tenant_id,
                PreContractStockingRecord.status.in_(
                    [STOCKING_PENDING, STOCKING_APPROVED, STOCKING_OVERDUE]
                ),
                PreContractStockingRecord.actual_contract_date.is_(None),
            )
            .all()
        )
        changed = 0
        for row in rows:
            overdue = today > row.expected_contract_date
            if overdue and row.status != STOCKING_OVERDUE:
                row.status = STOCKING_OVERDUE
                row.is_overdue = True
                row.revenue_blocked = True
                changed += 1
            elif overdue and not row.is_overdue:
                row.is_overdue = True
                changed += 1
            elif not overdue and row.is_overdue and row.status == STOCKING_OVERDUE:
                # 不应回退状态，仅校正标记
                pass
        if changed:
            self.db.commit()
        return changed

    def scan_and_register_candidates(self, user: User) -> List[Dict[str, Any]]:
        """
        自动扫描：尚无正式已签合同，但已发生提前发货的项目。
        仅返回候选清单；正式登记仍须走特批接口补齐原因与审批人。
        """
        tid = require_tenant_id(user)
        candidates: List[Dict[str, Any]] = []

        shipments = (
            self.db.query(ShipmentOrder)
            .filter(
                ShipmentOrder.tenant_id == tid,
                ShipmentOrder.ship_date.isnot(None),
            )
            .all()
        )
        for ship in shipments:
            signed_contract = (
                self.db.query(Contract)
                .filter(
                    Contract.tenant_id == tid,
                    Contract.project_id == ship.project_id,
                    Contract.status.in_(list(SIGNED_CONTRACT_STATUSES)),
                )
                .first()
            )
            if signed_contract:
                continue
            existing = (
                self.db.query(PreContractStockingRecord)
                .filter(
                    PreContractStockingRecord.tenant_id == tid,
                    PreContractStockingRecord.project_id == ship.project_id,
                    PreContractStockingRecord.trigger_ref == ship.shipment_no,
                )
                .first()
            )
            candidates.append(
                {
                    "project_id": ship.project_id,
                    "trigger_type": TRIGGER_SHIPMENT,
                    "trigger_ref": ship.shipment_no,
                    "first_action_date": ship.ship_date.isoformat(),
                    "already_registered": existing is not None,
                    "stocking_no": existing.stocking_no if existing else None,
                    "message": "尚无正式已签合同但已发货",
                }
            )
        return candidates

    def is_revenue_blocked(
        self,
        tenant_id: int,
        *,
        contract_id: Optional[int] = None,
        project_id: Optional[int] = None,
    ) -> Optional[PreContractStockingRecord]:
        q = self.db.query(PreContractStockingRecord).filter(
            PreContractStockingRecord.tenant_id == tenant_id,
            PreContractStockingRecord.revenue_blocked.is_(True),
            PreContractStockingRecord.status.in_(
                [STOCKING_PENDING, STOCKING_APPROVED, STOCKING_OVERDUE]
            ),
        )
        if project_id is not None:
            q = q.filter(PreContractStockingRecord.project_id == project_id)
        if contract_id is not None:
            # 未回填 contract_id 的项目级拦截也算
            alt = q.filter(
                (PreContractStockingRecord.contract_id == contract_id)
                | (PreContractStockingRecord.contract_id.is_(None))
            )
            return alt.first()
        return q.first()

    def _get(self, tenant_id: int, stocking_id: int) -> PreContractStockingRecord:
        row = (
            self.db.query(PreContractStockingRecord)
            .filter(
                PreContractStockingRecord.tenant_id == tenant_id,
                PreContractStockingRecord.id == stocking_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="特批单不存在")
        return row
