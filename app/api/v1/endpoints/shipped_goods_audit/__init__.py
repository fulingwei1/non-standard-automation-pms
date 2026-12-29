# -*- coding: utf-8 -*-
"""发出商品台账与存货盘点/函证 API。

对外缀挂在 router 上，api.py 仅 include_router(router)。
"""

from fastapi import APIRouter

from app.api.v1.endpoints.shipped_goods_audit.confirmations import (
    router as confirmations_router,
)
from app.api.v1.endpoints.shipped_goods_audit.counts import router as counts_router
from app.api.v1.endpoints.shipped_goods_audit.exports import router as exports_router
from app.api.v1.endpoints.shipped_goods_audit.ledgers import router as ledgers_router

router = APIRouter(
    prefix="/shipped-goods-audit",
    tags=["发出商品审计"],
)
router.include_router(ledgers_router)
router.include_router(confirmations_router)
router.include_router(counts_router)
router.include_router(exports_router)

__all__ = ["router"]
