# -*- coding: utf-8 -*-
"""角色工作台聚合服务门面。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.user import User
from app.services.role_workbench import engineer, executive, pm


class RoleWorkbenchService:
    """按角色聚合项目、待办与经营总览。"""

    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user

    def list_pm_projects(self) -> List[Dict[str, Any]]:
        """当前租户可见的在制项目列表。"""
        return pm.list_pm_projects(self.db, self.user)

    def get_pm_summary(self, project_id: int) -> Dict[str, Any]:
        """单项目进度、齐套、风险、毛利与验收聚合。"""
        return pm.get_pm_summary(self.db, self.user, project_id)

    def get_engineer_inbox(self, limit: int = 20) -> Dict[str, Any]:
        """工程师待办：驳回评审、待批 ECN、呆滞复用。"""
        return engineer.get_engineer_inbox(self.db, self.user, limit=limit)

    def copy_yesterday_timesheet(self) -> Dict[str, Any]:
        """复制昨日工时为今日草稿。"""
        return engineer.copy_yesterday_timesheet(self.db, self.user)

    def report_hours_from_task(
        self,
        task_id: int,
        hours: Any,
        work_date: Optional[Any] = None,
        work_content: Optional[str] = None,
    ) -> Dict[str, Any]:
        """按任务生成 DRAFT 工时。"""
        return engineer.report_hours_from_task(
            self.db,
            self.user,
            task_id,
            hours,
            work_date=work_date,
            work_content=work_content,
        )

    def get_executive_overview(self, limit: int = 20) -> Dict[str, Any]:
        """管理层异常项目、毛利与回款排行。"""
        return executive.get_executive_overview(self.db, self.user, limit=limit)
