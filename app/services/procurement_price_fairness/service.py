# -*- coding: utf-8 -*-
"""采购三方比价门禁与价格公允性业务服务。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.procurement_price_fairness import (
    PpfApproval,
    PpfAuditLog,
    PpfConfig,
    PpfHistoryPrice,
    PpfQuote,
    PpfRfq,
)
from app.models.user import User
from app.services.procurement_price_fairness import award as award_mod
from app.services.procurement_price_fairness import engine
from app.services.procurement_price_fairness import history as history_mod
from app.services.procurement_price_fairness import reporting as reporting_mod
from app.services.procurement_price_fairness.defaults import (
    DEFAULT_COMPARISON_THRESHOLD,
    DEFAULT_DEVIATION_RATIO,
    DEFAULT_MIN_QUOTE_COUNT,
)
from app.services.procurement_price_fairness.helpers import (
    get_rfq_or_404,
    money,
    tenant_filter,
    unit_price,
)


class ProcurementPriceFairnessService:
    """询比价台账、三方比价门禁、历史价偏离与 IPO 导出。"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id

    # ---------- config ----------
    def get_or_create_config(self, tenant_id: Optional[int] = None) -> PpfConfig:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(PpfConfig)
        if tid is not None:
            query = query.filter(PpfConfig.tenant_id == tid)
        else:
            query = query.filter(PpfConfig.tenant_id.is_(None))
        config = query.first()
        if config:
            return config
        config = PpfConfig(
            tenant_id=tid,
            comparison_threshold_amount=DEFAULT_COMPARISON_THRESHOLD,
            min_quote_count=DEFAULT_MIN_QUOTE_COUNT,
            deviation_ratio_threshold=DEFAULT_DEVIATION_RATIO,
            require_premium_on_non_lowest=True,
            is_active=True,
        )
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return config

    def update_config(
        self,
        *,
        comparison_threshold_amount: Optional[Any] = None,
        min_quote_count: Optional[int] = None,
        deviation_ratio_threshold: Optional[Any] = None,
        require_premium_on_non_lowest: Optional[bool] = None,
        user_id: Optional[int] = None,
        tenant_id: Optional[int] = None,
    ) -> PpfConfig:
        config = self.get_or_create_config(tenant_id)
        if comparison_threshold_amount is not None:
            amount = money(comparison_threshold_amount)
            if amount < 0:
                raise HTTPException(status_code=400, detail="比价门槛金额不能为负")
            config.comparison_threshold_amount = amount
        if min_quote_count is not None:
            if min_quote_count < 1:
                raise HTTPException(status_code=400, detail="最低报价家数必须 >= 1")
            config.min_quote_count = min_quote_count
        if deviation_ratio_threshold is not None:
            ratio = engine.ratio(deviation_ratio_threshold)
            if ratio < 0:
                raise HTTPException(status_code=400, detail="偏离阈值不能为负")
            config.deviation_ratio_threshold = ratio
        if require_premium_on_non_lowest is not None:
            config.require_premium_on_non_lowest = require_premium_on_non_lowest
        if user_id is not None:
            config.updated_by = user_id
        self.db.commit()
        self.db.refresh(config)
        return config

    # ---------- audit ----------
    def _audit(
        self,
        *,
        action: str,
        rfq_id: Optional[int],
        actor_id: Optional[int],
        detail: Any,
        tenant_id: Optional[int],
    ) -> PpfAuditLog:
        log = PpfAuditLog(
            tenant_id=tenant_id if tenant_id is not None else self.tenant_id,
            rfq_id=rfq_id,
            action=action,
            actor_id=actor_id,
            detail=json.dumps(detail, ensure_ascii=False, default=str)
            if not isinstance(detail, str)
            else detail,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(log)
        # 审计日志随主事务提交；不单独 commit，保证与业务原子一致
        return log

    # ---------- rfq ----------
    def _next_rfq_no(self, tenant_id: Optional[int]) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"RFQ{stamp}"

    def create_rfq(
        self,
        *,
        material_code: str,
        material_name: str,
        quantity: Any = 1,
        estimated_amount: Any = 0,
        material_id: Optional[int] = None,
        specification: Optional[str] = None,
        project_id: Optional[int] = None,
        remark: Optional[str] = None,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
    ) -> PpfRfq:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        rfq = PpfRfq(
            tenant_id=tid,
            rfq_no=self._next_rfq_no(tid),
            project_id=project_id,
            material_id=material_id,
            material_code=material_code.strip(),
            material_name=material_name.strip(),
            specification=(specification or "").strip(),
            quantity=unit_price(quantity),
            estimated_amount=money(estimated_amount),
            status="DRAFT",
            created_by=user.id if user else None,
        )
        if remark:
            rfq.remark = remark
        self.db.add(rfq)
        self._audit(
            action="RFQ_CREATED",
            rfq_id=None,
            actor_id=user.id if user else None,
            detail={"material_code": rfq.material_code, "estimated_amount": str(rfq.estimated_amount)},
            tenant_id=tid,
        )
        self.db.flush()
        # 回填 rfq_id 到刚写入的审计（同事务内最新一条）
        last = (
            self.db.query(PpfAuditLog)
            .filter(PpfAuditLog.action == "RFQ_CREATED")
            .order_by(PpfAuditLog.id.desc())
            .first()
        )
        if last and last.rfq_id is None:
            last.rfq_id = rfq.id
        self.db.commit()
        self.db.refresh(rfq)
        return rfq

    def list_rfqs(
        self,
        *,
        tenant_id: Optional[int] = None,
        status_filter: Optional[str] = None,
        material_code: Optional[str] = None,
    ) -> List[PpfRfq]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(PpfRfq)
        query = tenant_filter(query, PpfRfq, tid)
        if status_filter:
            query = query.filter(PpfRfq.status == status_filter)
        if material_code:
            query = query.filter(PpfRfq.material_code.contains(material_code.strip()))
        return query.order_by(PpfRfq.id.desc()).all()

    def get_rfq(self, rfq_id: int, tenant_id: Optional[int] = None) -> PpfRfq:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return get_rfq_or_404(self.db, rfq_id, tid, PpfRfq)

    def add_quote(
        self,
        rfq_id: int,
        *,
        supplier_name: str,
        unit_price_untaxed: Any,
        unit_price_taxed: Any = None,
        tax_rate: Any = 13,
        supplier_id: Optional[int] = None,
        delivery_days: Optional[int] = None,
        payment_terms: Optional[str] = None,
        brand_model: Optional[str] = None,
        is_valid: bool = True,
        quoted_at: Optional[Any] = None,
        valid_until: Optional[Any] = None,
        remark: Optional[str] = None,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
    ) -> PpfQuote:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        rfq = self.get_rfq(rfq_id, tid)
        if rfq.status == "AWARDED":
            raise HTTPException(status_code=400, detail="已定标单据不可再登记报价")
        untaxed = unit_price(unit_price_untaxed)
        if untaxed < 0:
            raise HTTPException(status_code=400, detail="未税单价不能为负")
        taxed = (
            unit_price(unit_price_taxed)
            if unit_price_taxed is not None
            else (untaxed * (Decimal("1") + money(tax_rate) / Decimal("100"))).quantize(
                Decimal("0.0001")
            )
        )
        quote = PpfQuote(
            tenant_id=tid,
            rfq_id=rfq.id,
            supplier_id=supplier_id,
            supplier_name=supplier_name.strip(),
            unit_price_untaxed=untaxed,
            unit_price_taxed=taxed,
            tax_rate=money(tax_rate),
            delivery_days=delivery_days,
            payment_terms=payment_terms,
            brand_model=brand_model,
            is_valid=is_valid,
            quoted_at=quoted_at,
            valid_until=valid_until,
            remark=remark,
        )
        self.db.add(quote)
        if rfq.status == "DRAFT":
            rfq.status = "QUOTING"
        self._audit(
            action="QUOTE_ADDED",
            rfq_id=rfq.id,
            actor_id=user.id if user else None,
            detail={
                "supplier_name": quote.supplier_name,
                "unit_price_untaxed": str(quote.unit_price_untaxed),
            },
            tenant_id=tid,
        )
        self.db.commit()
        self.db.refresh(quote)
        return quote

    def submit_single_source(
        self,
        rfq_id: int,
        *,
        reason: str,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
    ) -> PpfApproval:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        rfq = self.get_rfq(rfq_id, tid)
        config = self.get_or_create_config(tid)
        quotes = list(rfq.quotes)
        gate = engine.check_comparison_gate(
            estimated_amount=rfq.estimated_amount,
            quotes=quotes,
            threshold=config.comparison_threshold_amount,
            min_quote_count=config.min_quote_count,
            is_single_source=True,
            single_source_reason=reason,
            single_source_approved=False,
        )
        if not gate["need_single_source"] and gate["allowed"]:
            raise HTTPException(
                status_code=400,
                detail="有效报价已满足三方比价要求，无需单一来源特批",
            )
        if not reason or not reason.strip():
            raise HTTPException(status_code=400, detail="请填写单一来源/指定品牌理由")
        rfq.is_single_source = True
        rfq.single_source_reason = reason.strip()
        rfq.single_source_approval_status = "PENDING"
        rfq.status = "PENDING_SINGLE_SOURCE"
        approval = PpfApproval(
            tenant_id=tid,
            rfq_id=rfq.id,
            approval_type="SINGLE_SOURCE",
            status="PENDING",
            reason=reason.strip(),
            requested_by=user.id if user else None,
            snapshot_json=json.dumps(gate, ensure_ascii=False),
        )
        self.db.add(approval)
        self._audit(
            action="SINGLE_SOURCE_SUBMITTED",
            rfq_id=rfq.id,
            actor_id=user.id if user else None,
            detail={"reason": reason.strip(), "gate": gate},
            tenant_id=tid,
        )
        self.db.commit()
        self.db.refresh(approval)
        return approval

    def decide_approval(
        self,
        approval_id: int,
        *,
        approve: bool,
        decision_note: Optional[str] = None,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
    ) -> PpfApproval:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(PpfApproval).filter(PpfApproval.id == approval_id)
        query = tenant_filter(query, PpfApproval, tid)
        approval = query.first()
        if not approval:
            raise HTTPException(status_code=404, detail="审批单不存在")
        if approval.status != "PENDING":
            raise HTTPException(status_code=400, detail="审批单已处理")
        rfq = self.get_rfq(approval.rfq_id, tid)
        approval.status = "APPROVED" if approve else "REJECTED"
        approval.decided_by = user.id if user else None
        approval.decided_at = datetime.now(timezone.utc)
        approval.decision_note = decision_note
        if approval.approval_type == "SINGLE_SOURCE":
            rfq.single_source_approval_status = approval.status
            rfq.status = "QUOTING" if approve else "DRAFT"
        elif approval.approval_type == "PREMIUM_DEVIATION":
            rfq.premium_approval_status = approval.status
            if not approve:
                rfq.status = "QUOTING"
        self._audit(
            action="APPROVAL_DECIDED",
            rfq_id=rfq.id,
            actor_id=user.id if user else None,
            detail={
                "approval_id": approval.id,
                "approval_type": approval.approval_type,
                "status": approval.status,
                "decision_note": decision_note,
            },
            tenant_id=tid,
        )
        self.db.commit()
        self.db.refresh(approval)
        return approval

    def list_approvals(
        self,
        *,
        tenant_id: Optional[int] = None,
        status_filter: Optional[str] = "PENDING",
        approval_type: Optional[str] = None,
    ) -> List[PpfApproval]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        query = self.db.query(PpfApproval)
        query = tenant_filter(query, PpfApproval, tid)
        if status_filter:
            query = query.filter(PpfApproval.status == status_filter)
        if approval_type:
            query = query.filter(PpfApproval.approval_type == approval_type)
        return query.order_by(PpfApproval.id.desc()).all()

    def evaluate_award_gate(
        self,
        rfq: PpfRfq,
        *,
        quote_id: int,
        premium_reason: Optional[str] = None,
        tenant_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        config = self.get_or_create_config(tid)
        return award_mod.evaluate_award_gate(
            self.db,
            rfq,
            quote_id=quote_id,
            config=config,
            premium_reason=premium_reason,
            tenant_id=tid,
        )

    def award(
        self,
        rfq_id: int,
        *,
        quote_id: int,
        premium_reason: Optional[str] = None,
        user: Optional[User] = None,
        tenant_id: Optional[int] = None,
        submit_premium_if_needed: bool = True,
    ) -> Dict[str, Any]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        rfq = self.get_rfq(rfq_id, tid)
        if rfq.status == "AWARDED":
            raise HTTPException(status_code=400, detail="单据已定标")
        if premium_reason:
            rfq.premium_reason = premium_reason.strip()
        evaluation = self.evaluate_award_gate(
            rfq, quote_id=quote_id, premium_reason=premium_reason, tenant_id=tid
        )
        return award_mod.award_rfq(
            self.db,
            rfq,
            quote_id=quote_id,
            evaluation=evaluation,
            premium_reason=premium_reason,
            user=user,
            tenant_id=tid,
            audit_fn=self._audit,
            submit_premium_if_needed=submit_premium_if_needed,
        )

    def rebuild_history(self, tenant_id: Optional[int] = None) -> List[PpfHistoryPrice]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return history_mod.rebuild_history_prices(self.db, tid)

    def list_history(
        self, *, tenant_id: Optional[int] = None, material_code: Optional[str] = None
    ) -> List[PpfHistoryPrice]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return history_mod.list_history_prices(
            self.db, tenant_id=tid, material_code=material_code
        )

    def list_deviation_alerts(
        self, *, tenant_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        config = self.get_or_create_config(tid)
        return reporting_mod.list_deviation_alerts(
            self.db,
            rfqs=self.list_rfqs(tenant_id=tid),
            threshold=config.deviation_ratio_threshold,
            tenant_id=tid,
        )

    def export_ipo_csv_rows(
        self, *, tenant_id: Optional[int] = None
    ) -> Tuple[List[str], List[List[Any]]]:
        tid = tenant_id if tenant_id is not None else self.tenant_id
        return reporting_mod.export_ipo_csv_rows(
            self.db, self.list_rfqs(tenant_id=tid), tid
        )

    def serialize_rfq(self, rfq: PpfRfq) -> Dict[str, Any]:
        return reporting_mod.serialize_rfq(rfq)
