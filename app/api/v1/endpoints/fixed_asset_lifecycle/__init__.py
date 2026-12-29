# -*- coding: utf-8 -*-
"""固定资产全生命周期 API。

对外缀挂在 router 上，api.py 仅 include_router(router)。
"""

from fastapi import APIRouter

from app.api.v1.endpoints.fixed_asset_lifecycle.ops import router as ops_router
from app.api.v1.endpoints.fixed_asset_lifecycle.policies_assets import (
    router as policies_assets_router,
)

router = APIRouter(
    prefix="/fixed-asset-lifecycle",
    tags=["固定资产全生命周期"],
)
router.include_router(ops_router)
router.include_router(policies_assets_router)

__all__ = ["router"]
