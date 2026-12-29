# -*- coding: utf-8 -*-
"""研发样机与报废处置台账路由聚合。"""

from fastapi import APIRouter, Depends

from app.api import deps
from app.core import security

from . import prototypes, scraps, summary

router = APIRouter(
    prefix="/rd-prototype-ledger",
    tags=["rd-prototype-ledger"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("engineering")),
    ],
)

# 汇总与导出优先挂载，避免被路径参数抢占
router.include_router(summary.router)
router.include_router(scraps.router)
router.include_router(prototypes.router)
