# -*- coding: utf-8 -*-
"""
售前管理 API - 模块化结构
"""

from fastapi import APIRouter

from .analytics import router as analytics_router
from .bids import router as bids_router
from .dashboard import router as dashboard_router
from .expenses import router as expenses_router
from .forecast import router as forecast_router
from .config_tiers import router as config_tiers_router
from .document_suite import router as document_suite_router
from .lifecycle import router as lifecycle_router
from .project_library import router as project_library_router
from .proposals import router as proposals_router
from .solution_compare import router as solution_compare_router
from .statistics import router as statistics_router
from .task_management import router as task_management_router
from .templates import router as templates_router
from .technical_parameters import router as technical_parameters_router
from .tickets import router as tickets_router
from .workbench import router as workbench_router

router = APIRouter()

router.include_router(
    tickets_router, prefix="/tickets", tags=["presale-tickets"]
)  # 移除/presale前缀
router.include_router(proposals_router)
router.include_router(templates_router)
router.include_router(
    technical_parameters_router,
    prefix="/technical-parameters",
    tags=["presale-technical-parameters"],
)
router.include_router(bids_router, tags=["presale-bids"])  # 移除/presale前缀
router.include_router(statistics_router)
router.include_router(analytics_router)
router.include_router(dashboard_router)
router.include_router(task_management_router)
router.include_router(expenses_router)
router.include_router(solution_compare_router)
router.include_router(forecast_router)
router.include_router(workbench_router, prefix="/workbench", tags=["presale-workbench"])

__all__ = ["router"]


router.include_router(project_library_router)

router.include_router(lifecycle_router)
router.include_router(config_tiers_router)
router.include_router(document_suite_router)
