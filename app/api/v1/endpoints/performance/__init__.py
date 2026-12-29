# -*- coding: utf-8 -*-
"""
绩效管理 API - 模块化结构
"""

from fastapi import APIRouter

from .appeals import router as appeals_router
from .coaching import router as coaching_router
from .employee_api import router as employee_api_router
from .evaluation_tasks import router as evaluation_tasks_router
from .forced_distribution import router as forced_distribution_router
from .goal_alignment import router as goal_alignment_router
from .hr_api import router as hr_api_router
from .individual import router as individual_router
from .integration import router as integration_router
from .interview_pip import router as interview_pip_router
from .loop_settings import router as loop_settings_router
from .manager_api import router as manager_api_router
from .project import router as project_router
from .team import router as team_router

router = APIRouter()

router.include_router(evaluation_tasks_router)
router.include_router(individual_router)
router.include_router(team_router)
router.include_router(project_router)
router.include_router(appeals_router)
router.include_router(employee_api_router)
router.include_router(manager_api_router)
router.include_router(hr_api_router)
router.include_router(integration_router)
# 绩效闭环增强（可启停）
router.include_router(loop_settings_router)
router.include_router(goal_alignment_router)
router.include_router(coaching_router)
router.include_router(forced_distribution_router)
router.include_router(interview_pip_router)

__all__ = ["router"]
