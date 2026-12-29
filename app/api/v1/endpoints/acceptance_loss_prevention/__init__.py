# -*- coding: utf-8 -*-
"""验收止损闭环 API。"""

from fastapi import APIRouter

from app.api.v1.endpoints.acceptance_loss_prevention import (
    burn_alerts,
    config,
    fat_gate,
    overdue,
    standby,
    tech_metrics,
)

router = APIRouter(
    prefix="/acceptance-loss",
    tags=["acceptance-loss-prevention"],
)
router.include_router(config.router)
router.include_router(standby.router)
router.include_router(burn_alerts.router)
router.include_router(tech_metrics.router)
router.include_router(fat_gate.router)
router.include_router(overdue.router)
