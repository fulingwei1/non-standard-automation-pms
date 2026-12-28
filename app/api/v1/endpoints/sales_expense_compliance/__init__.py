# -*- coding: utf-8 -*-
"""销售费用合规审查路由聚合。"""

from fastapi import APIRouter, Depends

from app.api import deps
from app.core import security

from . import claims, summary

router = APIRouter(
    prefix="/sales-expense-compliance",
    tags=["sales-expense-compliance"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("sales")),
    ],
)

router.include_router(summary.router)
router.include_router(claims.router)
