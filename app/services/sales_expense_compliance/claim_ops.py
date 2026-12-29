# -*- coding: utf-8 -*-
"""销售费用单 CRUD 与提交。"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import joinedload

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.sales_expense_compliance import (
    SalesExpenseClaim,
    SalesExpenseRedlineHit,
)
from app.models.user import User
from app.utils.number_generator import generate_sequential_no

from .audit import write_audit_log
from .base import SalesExpenseBaseService, to_money
from .constants import EXPENSE_TYPES
from .redline_engine import RedlineEngine, RedlineHit


class ClaimOpsMixin(SalesExpenseBaseService):
    """费用单录入与提交。"""

    def create_claim(self, data: Dict[str, Any], user: User) -> SalesExpenseClaim:
        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            raise HTTPException(status_code=403, detail="超管需指定租户后操作")
        self._validate_create_payload(data)
        project, customer = self._resolve_project_customer(
            data.get("project_id"), data.get("customer_id"), user
        )
        claim_no = generate_sequential_no(
            self.db, SalesExpenseClaim, "claim_no", "SEC", separator="-"
        )
        item = SalesExpenseClaim(
            tenant_id=tenant_id,
            claim_no=claim_no,
            expense_type=data["expense_type"],
            expense_date=data["expense_date"],
            amount=to_money(data["amount"]),
            attendee_count=data.get("attendee_count"),
            project_id=project.id if project else data.get("project_id"),
            customer_id=customer.id if customer else data.get("customer_id"),
            project_code=getattr(project, "project_code", None) if project else None,
            customer_name=self._customer_name(customer),
            invoice_no=(data.get("invoice_no") or "").strip() or None,
            has_travel_itinerary=bool(data.get("has_travel_itinerary")),
            has_travel_approval=bool(data.get("has_travel_approval")),
            has_intermediary_contract=bool(data.get("has_intermediary_contract")),
            has_service_delivery_evidence=bool(
                data.get("has_service_delivery_evidence")
            ),
            purpose=data.get("purpose"),
            exception_reason=data.get("exception_reason"),
            status="DRAFT",
            created_by=user.id,
        )
        self.db.add(item)
        self.db.flush()
        write_audit_log(self.db, item, "CREATE", user, detail="创建费用单草稿")
        self.db.commit()
        self.db.refresh(item)
        return item

    def _validate_create_payload(self, data: Dict[str, Any]) -> None:
        if data.get("expense_type") not in EXPENSE_TYPES:
            raise HTTPException(status_code=422, detail="无效的费用类型")
        if to_money(data.get("amount")) <= 0:
            raise HTTPException(status_code=422, detail="金额必须大于0")
        if not data.get("project_id") and not data.get("customer_id"):
            raise HTTPException(
                status_code=422, detail="费用单必须关联具体项目或客户"
            )

    def _customer_name(self, customer) -> Optional[str]:
        if not customer:
            return None
        return (
            getattr(customer, "customer_name", None)
            or getattr(customer, "name", None)
        )

    def update_claim(
        self, claim_id: int, data: Dict[str, Any], user: User
    ) -> SalesExpenseClaim:
        item = self._get_claim(claim_id, user)
        if item.status not in {"DRAFT", "REJECTED"}:
            raise HTTPException(status_code=400, detail="仅草稿/已驳回可编辑")
        if "expense_type" in data and data["expense_type"] not in EXPENSE_TYPES:
            raise HTTPException(status_code=422, detail="无效的费用类型")
        if "amount" in data and to_money(data["amount"]) <= 0:
            raise HTTPException(status_code=422, detail="金额必须大于0")

        project_id = data.get("project_id", item.project_id)
        customer_id = data.get("customer_id", item.customer_id)
        if project_id is None and customer_id is None:
            raise HTTPException(
                status_code=422, detail="费用单必须关联具体项目或客户"
            )
        project, customer = self._resolve_project_customer(
            project_id, customer_id, user
        )
        self._apply_update_fields(item, data, project, customer)
        item.status = "DRAFT"
        item.has_redline = False
        write_audit_log(self.db, item, "UPDATE", user, detail="更新费用单")
        self.db.commit()
        self.db.refresh(item)
        return item

    def _apply_update_fields(self, item, data, project, customer) -> None:
        mapping = {
            "expense_type": "expense_type",
            "expense_date": "expense_date",
            "attendee_count": "attendee_count",
            "purpose": "purpose",
            "exception_reason": "exception_reason",
            "has_travel_itinerary": "has_travel_itinerary",
            "has_travel_approval": "has_travel_approval",
            "has_intermediary_contract": "has_intermediary_contract",
            "has_service_delivery_evidence": "has_service_delivery_evidence",
        }
        for src, dest in mapping.items():
            if src in data:
                setattr(item, dest, data[src])
        if "amount" in data:
            item.amount = to_money(data["amount"])
        if "invoice_no" in data:
            item.invoice_no = (data.get("invoice_no") or "").strip() or None
        item.project_id = project.id if project else data.get("project_id")
        item.customer_id = customer.id if customer else data.get("customer_id")
        item.project_code = getattr(project, "project_code", None) if project else None
        item.customer_name = self._customer_name(customer)

    def get_claim(self, claim_id: int, user: User) -> SalesExpenseClaim:
        item = self._get_claim(claim_id, user)
        # 触发关系加载
        _ = list(item.redline_hits)
        _ = list(item.audit_logs)
        return item

    def list_claims(
        self,
        user: User,
        *,
        keyword: Optional[str] = None,
        expense_type: Optional[str] = None,
        status: Optional[str] = None,
        has_redline: Optional[bool] = None,
        project_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        date_from=None,
        date_to=None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[SalesExpenseClaim], int]:
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.is_active.is_(True)
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        query = apply_keyword_filter(
            query,
            SalesExpenseClaim,
            keyword,
            ["claim_no", "project_code", "customer_name", "invoice_no", "purpose"],
        )
        if expense_type:
            query = query.filter(SalesExpenseClaim.expense_type == expense_type)
        if status:
            query = query.filter(SalesExpenseClaim.status == status)
        if has_redline is not None:
            query = query.filter(SalesExpenseClaim.has_redline.is_(has_redline))
        if project_id:
            query = query.filter(SalesExpenseClaim.project_id == project_id)
        if customer_id:
            query = query.filter(SalesExpenseClaim.customer_id == customer_id)
        if date_from:
            query = query.filter(SalesExpenseClaim.expense_date >= date_from)
        if date_to:
            query = query.filter(SalesExpenseClaim.expense_date <= date_to)
        total = query.count()
        rows = (
            apply_pagination(query.order_by(SalesExpenseClaim.id.desc()), offset, limit)
            .options(joinedload(SalesExpenseClaim.redline_hits))
            .all()
        )
        return rows, total

    def submit_claim(
        self, claim_id: int, data: Dict[str, Any], user: User
    ) -> SalesExpenseClaim:
        item = self._get_claim(claim_id, user)
        if item.status not in {"DRAFT", "REJECTED"}:
            raise HTTPException(status_code=400, detail="仅草稿/已驳回可提交")
        hits = RedlineEngine(self.db, item.tenant_id).evaluate(
            self._claim_as_eval_payload(item, data), claim_id=item.id
        )
        self._replace_redline_hits(item, hits)
        action, detail = self._apply_submit_status(item, data, hits)
        item.submitted_by = user.id
        item.submitted_at = datetime.now()
        write_audit_log(
            self.db,
            item,
            action,
            user,
            detail=detail,
            extra={"redlines": [h.as_dict() for h in hits]},
        )
        self.db.commit()
        self.db.refresh(item)
        return item

    def _apply_submit_status(
        self, item: SalesExpenseClaim, data: Dict[str, Any], hits: List[RedlineHit]
    ):
        block_hits = [h for h in hits if h.severity == "BLOCK"]
        flag_hits = [h for h in hits if h.severity != "BLOCK"]
        if block_hits:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "存在硬拦截红线，无法提交",
                    "redlines": [h.as_dict() for h in block_hits],
                },
            )
        if not flag_hits:
            item.status = "SUBMITTED"
            item.has_redline = False
            return "SUBMIT", "提交审批"
        exception_reason = (
            data.get("exception_reason") or item.exception_reason or ""
        ).strip()
        if not exception_reason:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "触发合规红线必须填写例外说明并升级审批",
                    "redlines": [h.as_dict() for h in flag_hits],
                },
            )
        item.exception_reason = exception_reason
        item.status = "ESCALATED"
        item.has_redline = True
        return "SUBMIT_ESCALATED", "红线触发，升级审批"

    def _claim_as_eval_payload(
        self, item: SalesExpenseClaim, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        return {
            "expense_type": item.expense_type,
            "expense_date": item.expense_date,
            "amount": item.amount,
            "attendee_count": item.attendee_count,
            "project_id": item.project_id,
            "customer_id": item.customer_id,
            "invoice_no": item.invoice_no,
            "has_travel_itinerary": item.has_travel_itinerary,
            "has_travel_approval": item.has_travel_approval,
            "has_intermediary_contract": item.has_intermediary_contract,
            "has_service_delivery_evidence": item.has_service_delivery_evidence,
            "exception_reason": data.get("exception_reason") or item.exception_reason,
        }

    def _replace_redline_hits(
        self, item: SalesExpenseClaim, hits: List[RedlineHit]
    ) -> None:
        item.redline_hits.clear()
        self.db.flush()
        for hit in hits:
            item.redline_hits.append(
                SalesExpenseRedlineHit(
                    tenant_id=item.tenant_id,
                    rule_code=hit.rule_code,
                    severity=hit.severity,
                    message=hit.message,
                    threshold_value=hit.threshold_value,
                    actual_value=hit.actual_value,
                )
            )
