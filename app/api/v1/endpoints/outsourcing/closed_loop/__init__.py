# -*- coding: utf-8 -*-
"""外协闭环 API 聚合。"""

from fastapi import APIRouter

from .issues import router as issues_router
from .qc_inbounds import router as qc_inbounds_router
from .reconciliations import router as reconciliations_router

router = APIRouter(prefix="/outsourcing-closed-loop", tags=["外协闭环"])
router.include_router(issues_router)
router.include_router(qc_inbounds_router)
router.include_router(reconciliations_router)

__all__ = ["router"]
