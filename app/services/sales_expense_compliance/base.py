# -*- coding: utf-8 -*-
"""销售费用合规服务公共基类。"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.project import Customer, Project
from app.models.sales_expense_compliance import SalesExpenseClaim
from app.models.user import User

MONEY_QUANT = Decimal("0.01")


def to_money(value) -> Decimal:
    """统一金额为 Decimal(14,2)。"""
    if value is None:
        return Decimal("0.00")
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


class SalesExpenseBaseService:
    """租户校验与实体加载。"""

    def __init__(self, db: Session):
        self.db = db

    def _require_tenant(self, user: User) -> Optional[int]:
        tenant_id = getattr(user, "tenant_id", None)
        if tenant_id is None and not getattr(user, "is_superuser", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="缺少租户上下文",
            )
        return tenant_id

    def _tenant_filter(self, query, model, user: User):
        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            return query
        return query.filter(model.tenant_id == tenant_id)

    def _get_claim(self, claim_id: int, user: User) -> SalesExpenseClaim:
        query = self.db.query(SalesExpenseClaim).filter(
            SalesExpenseClaim.id == claim_id,
            SalesExpenseClaim.is_active.is_(True),
        )
        query = self._tenant_filter(query, SalesExpenseClaim, user)
        item = query.first()
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="费用单不存在"
            )
        return item

    def _resolve_project_customer(
        self, project_id: Optional[int], customer_id: Optional[int], user: User
    ):
        """校验并解析项目/客户，返回 (project, customer)。"""
        project = None
        customer = None
        if project_id is not None:
            query = self.db.query(Project).filter(Project.id == project_id)
            tenant_id = self._require_tenant(user)
            if tenant_id is not None:
                query = query.filter(
                    (Project.tenant_id == tenant_id) | (Project.tenant_id.is_(None))
                )
            project = query.first()
            if not project:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="项目不存在"
                )
            if customer_id is None and project.customer_id:
                customer_id = project.customer_id
        if customer_id is not None:
            query = self.db.query(Customer).filter(Customer.id == customer_id)
            tenant_id = self._require_tenant(user)
            if tenant_id is not None and hasattr(Customer, "tenant_id"):
                query = query.filter(
                    (Customer.tenant_id == tenant_id) | (Customer.tenant_id.is_(None))
                )
            customer = query.first()
            if not customer:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="客户不存在"
                )
        return project, customer
