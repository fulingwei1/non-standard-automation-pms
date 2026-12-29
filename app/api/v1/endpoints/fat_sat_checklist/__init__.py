# -*- coding: utf-8 -*-
"""FAT/SAT 调试点检 API 路由聚合。"""

from fastapi import APIRouter, Depends

from app.api import deps
from app.api.v1.endpoints.fat_sat_checklist import defects, gates, releases, runs, templates
from app.core import security

router = APIRouter(
    prefix="/fat-sat-checklist",
    tags=["FAT/SAT调试点检"],
    dependencies=[
        Depends(security.get_current_active_user),
        Depends(deps.require_module("acceptance")),
    ],
)

router.include_router(templates.router)
router.include_router(runs.router)
router.include_router(defects.router)
router.include_router(releases.router)
router.include_router(gates.router)
