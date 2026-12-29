# -*- coding: utf-8 -*-
"""
定时任务 - 项目健康度任务
包含：健康度计算、每日健康度快照
"""
import logging
from datetime import date, datetime

from app.dependencies import get_db_session
from app.models.project import Project
from app.utils.scheduled_tasks.base import iter_active_tenants

logger = logging.getLogger(__name__)


def calculate_project_health():
    """
    计算项目健康度
    每小时执行一次，按租户自动计算所有活跃项目的健康度
    """
    try:
        from app.services.health_calculator import HealthCalculator

        with get_db_session() as db:
            totals = {"total": 0, "updated": 0, "unchanged": 0, "tenant_count": 0, "details": []}

            for tenant_id in iter_active_tenants(db):
                calculator = HealthCalculator(db)
                result = calculator.batch_calculate()
                totals["total"] += result.get("total", 0)
                totals["updated"] += result.get("updated", 0)
                totals["unchanged"] += result.get("unchanged", 0)
                totals["tenant_count"] += 1
                totals["details"].append({"tenant_id": tenant_id, **result})

            logger.info(
                f"健康度计算完成: 租户 {totals['tenant_count']} 个, "
                f"总计 {totals['total']} 个项目, "
                f"更新 {totals['updated']} 个, 未变化 {totals['unchanged']} 个"
            )

            return totals
    except Exception as e:
        logger.error(f"健康度计算失败: {e}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def daily_health_snapshot():
    """
    每日健康度快照
    每天凌晨2点执行，按租户生成所有项目的健康度快照
    """
    try:
        from app.models.alert import ProjectHealthSnapshot
        from app.services.health_calculator import HealthCalculator

        with get_db_session() as db:
            today = date.today()
            snapshot_count = 0

            for tenant_id in iter_active_tenants(db):
                calculator = HealthCalculator(db)
                projects = (
                    db.query(Project)
                    .filter(Project.is_active.is_(True), Project.is_archived.is_(False))
                    .all()
                )

                for project in projects:
                    existing = (
                        db.query(ProjectHealthSnapshot)
                        .filter(
                            ProjectHealthSnapshot.project_id == project.id,
                            ProjectHealthSnapshot.snapshot_date == today,
                        )
                        .first()
                    )
                    if existing:
                        continue

                    snapshot = ProjectHealthSnapshot(
                        tenant_id=tenant_id,
                        project_id=project.id,
                        snapshot_date=today,
                        **calculator.build_health_snapshot_data(project),
                    )
                    db.add(snapshot)
                    snapshot_count += 1

            db.commit()

            logger.info(f"健康度快照生成完成: 生成 {snapshot_count} 个快照")

            return {"snapshot_count": snapshot_count, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"健康度快照生成失败: {e}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}
