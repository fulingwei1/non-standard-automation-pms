# -*- coding: utf-8 -*-
"""装配联调 + 装箱发运闭环 API。"""

from fastapi import APIRouter

from app.api.v1.endpoints.assembly_shipping import assembly, shipment

router = APIRouter(prefix="/assembly-shipping", tags=["assembly-shipping"])
router.include_router(assembly.router)
router.include_router(shipment.router)

__all__ = ["router"]
