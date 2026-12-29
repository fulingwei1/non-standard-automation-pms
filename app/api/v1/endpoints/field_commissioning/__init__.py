# -*- coding: utf-8 -*-
"""现场调试闭环 API 路由聚合。"""

from fastapi import APIRouter

from app.api.v1.endpoints.field_commissioning import (
    confirmations,
    expenses,
    issues,
    legacy,
    tasks,
)

# 兼容旧测试：直接从本包导入 legacy 处理函数
from app.api.v1.endpoints.field_commissioning.legacy import (  # noqa: F401
    checkin_field_task,
    complete_field_task,
    get_field_dashboard,
    get_field_task,
    list_field_tasks,
    report_field_task_issue,
    update_field_task_progress,
)

router = APIRouter()
router.include_router(legacy.router)

# 新闭环能力：/field-commissioning/*
loop_router = APIRouter(
    prefix="/field-commissioning",
    tags=["field-commissioning"],
)
loop_router.include_router(tasks.router)
loop_router.include_router(issues.router)
loop_router.include_router(expenses.router)
loop_router.include_router(confirmations.router)
router.include_router(loop_router)

__all__ = [
    "router",
    "checkin_field_task",
    "complete_field_task",
    "get_field_dashboard",
    "get_field_task",
    "list_field_tasks",
    "report_field_task_issue",
    "update_field_task_progress",
]
