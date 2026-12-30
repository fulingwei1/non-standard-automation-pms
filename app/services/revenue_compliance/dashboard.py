# -*- coding: utf-8 -*-
"""IPO 收入合规 KPI 看板。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.revenue_compliance import (
    PreContractStockingRecord,
    RevenueRecognitionRecord,
)
from app.models.sales.contracts import Contract
from app.models.user import User
from app.services.revenue_compliance.constants import RECORD_CONFIRMED
from app.services.revenue_compliance.helpers import money, require_tenant_id
from app.services.revenue_compliance.rule_engine import RevenueRuleEngine
from app.services.revenue_compliance.walkthrough_service import WalkthroughService


class RevenueComplianceDashboard:
    def __init__(self, db: Session):
        self.db = db

    def summary(self, user: User) -> Dict[str, Any]:
        tid = require_tenant_id(user)

        confirmed_amt = (
            self.db.query(
                func.coalesce(
                    func.sum(RevenueRecognitionRecord.recognized_amount_gross), 0
                )
            )
            .filter(
                RevenueRecognitionRecord.tenant_id == tid,
                RevenueRecognitionRecord.status == RECORD_CONFIRMED,
            )
            .scalar()
        )

        uncontracted = (
            self.db.query(func.count(PreContractStockingRecord.id))
            .filter(
                PreContractStockingRecord.tenant_id == tid,
                PreContractStockingRecord.status.in_(
                    ["PENDING", "APPROVED", "OVERDUE"]
                ),
                PreContractStockingRecord.actual_contract_date.is_(None),
            )
            .scalar()
            or 0
        )

        overdue = (
            self.db.query(func.count(PreContractStockingRecord.id))
            .filter(
                PreContractStockingRecord.tenant_id == tid,
                PreContractStockingRecord.is_overdue.is_(True),
            )
            .scalar()
            or 0
        )

        cutoff_flags = RevenueRuleEngine(self.db).scan_cutoff_risks(
            tid, as_of=date.today()
        )
        record_cutoff = (
            self.db.query(func.count(RevenueRecognitionRecord.id))
            .filter(
                RevenueRecognitionRecord.tenant_id == tid,
                RevenueRecognitionRecord.cutoff_risk_flag.isnot(None),
            )
            .scalar()
            or 0
        )

        # 六单完整率：抽样最近合同
        contracts = (
            self.db.query(Contract)
            .filter(Contract.tenant_id == tid)
            .order_by(Contract.id.desc())
            .limit(30)
            .all()
        )
        complete = 0
        sampled = 0
        timeline_flags = 0
        wt_svc = WalkthroughService(self.db)
        for c in contracts:
            chain = wt_svc._build_chain(tid, c, as_of=date.today())
            sampled += 1
            if chain.get("six_doc_complete"):
                complete += 1
            for f in chain.get("red_flags") or []:
                if f.get("flag") == "TIMELINE_ANOMALY":
                    timeline_flags += 1

        ratio = round(complete / sampled, 4) if sampled else 0.0

        return {
            "confirmed_revenue_gross": str(money(confirmed_amt)),
            "six_doc_completeness_ratio": ratio,
            "six_doc_sampled_contracts": sampled,
            "six_doc_complete_contracts": complete,
            "pre_contract_unlinked_count": int(uncontracted),
            "pre_contract_overdue_count": int(overdue),
            "cutoff_red_flag_count": len(cutoff_flags) + int(record_cutoff),
            "timeline_anomaly_count": timeline_flags,
        }
