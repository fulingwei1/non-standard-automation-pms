# -*- coding: utf-8 -*-
"""销售费用合规红线引擎。"""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.sales_expense_compliance import (
    SalesExpenseClaim,
    SalesExpenseComplianceRule,
)
from app.services.sales_expense_compliance.base import to_money
from app.services.sales_expense_compliance.constants import (
    DEFAULT_THRESHOLDS,
    RULE_DUPLICATE_INVOICE,
    RULE_ENTERTAIN_PER_PERSON,
    RULE_ENTERTAIN_SAME_DAY,
    RULE_ENTERTAIN_SINGLE,
    RULE_INTERMEDIARY_EVIDENCE,
    RULE_PROJECT_CUSTOMER_REQUIRED,
    RULE_TRAVEL_EVIDENCE,
)


class RedlineHit:
    """红线命中结果。"""

    __slots__ = ("rule_code", "severity", "message", "threshold_value", "actual_value")

    def __init__(
        self,
        rule_code: str,
        severity: str,
        message: str,
        threshold_value: Optional[Decimal] = None,
        actual_value: Optional[Decimal] = None,
    ):
        self.rule_code = rule_code
        self.severity = severity
        self.message = message
        self.threshold_value = threshold_value
        self.actual_value = actual_value

    def as_dict(self) -> Dict[str, Any]:
        return {
            "rule_code": self.rule_code,
            "severity": self.severity,
            "message": self.message,
            "threshold_value": self.threshold_value,
            "actual_value": self.actual_value,
        }


class RedlineEngine:
    """可配置红线评估。"""

    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id
        self._rules = self._load_rules()

    def _load_rules(self) -> Dict[str, Dict[str, Any]]:
        rules = dict(DEFAULT_THRESHOLDS)
        rows = (
            self.db.query(SalesExpenseComplianceRule)
            .filter(
                SalesExpenseComplianceRule.tenant_id == self.tenant_id,
                SalesExpenseComplianceRule.is_enabled.is_(True),
            )
            .all()
        )
        for row in rows:
            base = dict(rules.get(row.rule_code, {}))
            base.update(
                {
                    "rule_name": row.rule_name,
                    "threshold_amount": row.threshold_amount,
                    "threshold_count": row.threshold_count,
                    "severity": row.severity,
                    "description": row.description,
                    "is_enabled": True,
                }
            )
            rules[row.rule_code] = base
        return rules

    def _enabled(self, code: str) -> bool:
        cfg = self._rules.get(code)
        if not cfg:
            return False
        return cfg.get("is_enabled", True) is not False

    def evaluate(self, data: Dict[str, Any], claim_id: Optional[int] = None) -> List[RedlineHit]:
        hits: List[RedlineHit] = []
        hits.extend(self._check_project_customer(data))
        hits.extend(self._check_entertainment(data, claim_id))
        hits.extend(self._check_travel(data))
        hits.extend(self._check_duplicate_invoice(data, claim_id))
        hits.extend(self._check_intermediary(data))
        return hits

    def _check_project_customer(self, data: Dict[str, Any]) -> List[RedlineHit]:
        if data.get("project_id") or data.get("customer_id"):
            return []
        if not self._enabled(RULE_PROJECT_CUSTOMER_REQUIRED):
            return []
        cfg = self._rules[RULE_PROJECT_CUSTOMER_REQUIRED]
        return [
            RedlineHit(
                RULE_PROJECT_CUSTOMER_REQUIRED,
                cfg.get("severity", "BLOCK"),
                cfg.get("description") or "必须关联项目或客户",
            )
        ]

    def _check_entertainment(
        self, data: Dict[str, Any], claim_id: Optional[int]
    ) -> List[RedlineHit]:
        if data.get("expense_type") != "ENTERTAINMENT":
            return []
        hits: List[RedlineHit] = []
        amount = to_money(data.get("amount"))
        hits.extend(self._single_entertain(amount))
        hits.extend(self._per_person_entertain(amount, data.get("attendee_count")))
        hits.extend(self._same_day_entertain(data, amount, claim_id))
        return hits

    def _single_entertain(self, amount: Decimal) -> List[RedlineHit]:
        if not self._enabled(RULE_ENTERTAIN_SINGLE):
            return []
        cfg = self._rules[RULE_ENTERTAIN_SINGLE]
        limit = to_money(cfg.get("threshold_amount") or Decimal("3000"))
        if amount <= limit:
            return []
        return [
            RedlineHit(
                RULE_ENTERTAIN_SINGLE,
                cfg.get("severity", "FLAG"),
                f"单笔招待费 {amount} 超过阈值 {limit}",
                limit,
                amount,
            )
        ]

    def _per_person_entertain(
        self, amount: Decimal, attendee_count: Optional[int]
    ) -> List[RedlineHit]:
        if not self._enabled(RULE_ENTERTAIN_PER_PERSON):
            return []
        if not attendee_count or attendee_count <= 0:
            return [
                RedlineHit(
                    RULE_ENTERTAIN_PER_PERSON,
                    "BLOCK",
                    "业务招待必须填写招待人数以便人均校验",
                )
            ]
        cfg = self._rules[RULE_ENTERTAIN_PER_PERSON]
        limit = to_money(cfg.get("threshold_amount") or Decimal("500"))
        per_person = to_money(amount / Decimal(attendee_count))
        if per_person <= limit:
            return []
        return [
            RedlineHit(
                RULE_ENTERTAIN_PER_PERSON,
                cfg.get("severity", "FLAG"),
                f"人均招待费 {per_person} 超过阈值 {limit}",
                limit,
                per_person,
            )
        ]

    def _same_day_entertain(
        self, data: Dict[str, Any], amount: Decimal, claim_id: Optional[int]
    ) -> List[RedlineHit]:
        if not self._enabled(RULE_ENTERTAIN_SAME_DAY):
            return []
        customer_id = data.get("customer_id")
        expense_date = data.get("expense_date")
        if not customer_id or not expense_date:
            return []
        cfg = self._rules[RULE_ENTERTAIN_SAME_DAY]
        query = self.db.query(
            func.count(SalesExpenseClaim.id),
            func.coalesce(func.sum(SalesExpenseClaim.amount), 0),
        ).filter(
            SalesExpenseClaim.tenant_id == self.tenant_id,
            SalesExpenseClaim.is_active.is_(True),
            SalesExpenseClaim.expense_type == "ENTERTAINMENT",
            SalesExpenseClaim.customer_id == customer_id,
            SalesExpenseClaim.expense_date == expense_date,
            SalesExpenseClaim.status.in_(
                ["DRAFT", "SUBMITTED", "ESCALATED", "APPROVED"]
            ),
        )
        if claim_id:
            query = query.filter(SalesExpenseClaim.id != claim_id)
        count, total = query.one()
        total_amount = to_money(total) + amount
        total_count = int(count or 0) + 1
        limit_amount = to_money(cfg.get("threshold_amount") or Decimal("5000"))
        limit_count = int(cfg.get("threshold_count") or 2)
        if total_count < limit_count and total_amount <= limit_amount:
            return []
        return [
            RedlineHit(
                RULE_ENTERTAIN_SAME_DAY,
                cfg.get("severity", "FLAG"),
                (
                    f"同日同客户招待累计 {total_count} 次/"
                    f"{total_amount}，超过阈值 {limit_count} 次或 {limit_amount}"
                ),
                limit_amount,
                total_amount,
            )
        ]

    def _check_travel(self, data: Dict[str, Any]) -> List[RedlineHit]:
        if data.get("expense_type") != "TRAVEL":
            return []
        if not self._enabled(RULE_TRAVEL_EVIDENCE):
            return []
        if data.get("has_travel_itinerary") and data.get("has_travel_approval"):
            return []
        cfg = self._rules[RULE_TRAVEL_EVIDENCE]
        return [
            RedlineHit(
                RULE_TRAVEL_EVIDENCE,
                cfg.get("severity", "BLOCK"),
                cfg.get("description") or "差旅缺少行程或审批佐证",
            )
        ]

    def _check_duplicate_invoice(
        self, data: Dict[str, Any], claim_id: Optional[int]
    ) -> List[RedlineHit]:
        invoice_no = (data.get("invoice_no") or "").strip()
        if not invoice_no or not self._enabled(RULE_DUPLICATE_INVOICE):
            return []
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.tenant_id == self.tenant_id,
            SalesExpenseClaim.is_active.is_(True),
            SalesExpenseClaim.invoice_no == invoice_no,
            SalesExpenseClaim.status != "REJECTED",
        )
        if claim_id:
            query = query.filter(SalesExpenseClaim.id != claim_id)
        if not query.first():
            return []
        cfg = self._rules[RULE_DUPLICATE_INVOICE]
        return [
            RedlineHit(
                RULE_DUPLICATE_INVOICE,
                cfg.get("severity", "BLOCK"),
                f"发票号 {invoice_no} 已存在报销记录",
            )
        ]

    def _check_intermediary(self, data: Dict[str, Any]) -> List[RedlineHit]:
        if data.get("expense_type") != "INTERMEDIARY":
            return []
        if not self._enabled(RULE_INTERMEDIARY_EVIDENCE):
            return []
        if data.get("has_intermediary_contract") and data.get(
            "has_service_delivery_evidence"
        ):
            return []
        cfg = self._rules[RULE_INTERMEDIARY_EVIDENCE]
        return [
            RedlineHit(
                RULE_INTERMEDIARY_EVIDENCE,
                cfg.get("severity", "BLOCK"),
                cfg.get("description") or "居间费须附合同与服务交付证据",
            )
        ]
