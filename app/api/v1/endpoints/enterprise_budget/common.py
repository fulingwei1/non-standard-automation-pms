# -*- coding: utf-8 -*-
"""全面预算 API 公共依赖。"""

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.models.user import User
from app.schemas.enterprise_budget import PlanResponse
from app.services.enterprise_budget.errors import EnterpriseBudgetError

router = APIRouter(
    prefix="/enterprise-budget",
    tags=["enterprise-budget"],
)


def tenant_id(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(status_code=400, detail="当前用户缺少租户上下文")
    return int(user.tenant_id)


def handle(exc: EnterpriseBudgetError) -> HTTPException:
    status = 404 if exc.code == "EB_NOT_FOUND" else 400
    if exc.code == "EB_BUDGET_HARD_BLOCK":
        status = 409
    return HTTPException(status_code=status, detail=exc.to_dict())


def plan_dict(plan) -> Dict[str, Any]:
    return PlanResponse.model_validate(plan).model_dump(mode="json")


def serialize_money(obj):
    if isinstance(obj, list):
        return [serialize_money(x) for x in obj]
    if isinstance(obj, dict):
        return {k: serialize_money(v) for k, v in obj.items()}
    if hasattr(obj, "quantize"):
        return str(obj)
    return obj
