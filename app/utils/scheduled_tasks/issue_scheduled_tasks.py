# -*- coding: utf-8 -*-
"""
问题管理定时任务模块
包含问题逾期检查、阻塞问题预警、问题升级等任务
"""
import logging
from datetime import datetime, timedelta

from sqlalchemy import func

from app.dependencies import get_db_session
from app.models.issue import Issue, IssueStatisticsSnapshot
from app.utils.scheduled_tasks.base import iter_active_tenants

# 模块级 logger
logger = logging.getLogger(__name__)


def _create_issue_alert(db, issue, *, alert_no, title, content, level, now):
    """创建问题相关预警，显式写入租户 ID，避免跨租户串数。"""
    from app.models.alert import AlertRecord

    alert = AlertRecord(
        alert_no=alert_no,
        rule_id=1,
        target_type="issue",
        target_id=issue.id,
        target_no=issue.issue_code if hasattr(issue, "issue_code") else str(issue.id),
        target_name=issue.title,
        alert_title=title,
        alert_content=content,
        alert_level=level,
        status="PENDING",
        triggered_at=now,
        project_id=issue.project_id,
        tenant_id=issue.tenant_id,
    )
    db.add(alert)
    return alert


def _existing_pending_alert(db, issue_id, keyword):
    from app.models.alert import AlertRecord

    return (
        db.query(AlertRecord)
        .filter(
            AlertRecord.target_type == "issue",
            AlertRecord.target_id == issue_id,
            AlertRecord.alert_title.contains(keyword),
            AlertRecord.status == "PENDING",
        )
        .first()
    )


def check_overdue_issues():
    """
    问题逾期预警服务
    每小时执行一次，检查逾期问题并发送提醒
    """
    try:
        with get_db_session() as db:
            now = datetime.now()
            overdue_total = 0
            alert_count = 0

            for _tenant_id in iter_active_tenants(db):
                overdue_issues = (
                    db.query(Issue)
                    .filter(Issue.status.in_(["OPEN", "IN_PROGRESS"]), Issue.due_date < now)
                    .all()
                )
                overdue_total += len(overdue_issues)

                for issue in overdue_issues:
                    if _existing_pending_alert(db, issue.id, "逾期"):
                        continue

                    overdue_days = (now - issue.due_date).days
                    urgency = (
                        "CRITICAL"
                        if overdue_days >= 7
                        else "HIGH"
                        if overdue_days >= 3
                        else "MEDIUM"
                    )
                    _create_issue_alert(
                        db,
                        issue,
                        alert_no=f"ALT-IO-{issue.id}-{now.strftime('%Y%m%d%H%M%S')}",
                        title="问题逾期预警",
                        content=(
                            f'问题 "{issue.title}" 已逾期 {overdue_days} 天，'
                            f'截止日期为 {issue.due_date.strftime("%Y-%m-%d")}，'
                            f"当前状态为 {issue.status}。"
                        ),
                        level=urgency,
                        now=now,
                    )
                    alert_count += 1

            db.commit()

            logger.info(
                f"问题逾期检查完成: 发现 {overdue_total} 个逾期问题, 生成 {alert_count} 个预警"
            )

            return {
                "overdue_issues": overdue_total,
                "alerts_created": alert_count,
                "timestamp": now.isoformat(),
            }

    except Exception as e:
        logger.error(f"问题逾期检查失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def check_blocking_issues():
    """
    阻塞问题预警服务
    每小时执行一次，检查阻塞问题并触发项目健康度更新
    """
    try:
        with get_db_session() as db:
            blocking_total = 0
            alert_count = 0
            now = datetime.now()

            for _tenant_id in iter_active_tenants(db):
                blocking_issues = (
                    db.query(Issue)
                    .filter(Issue.priority == "URGENT", Issue.status.in_(["OPEN", "IN_PROGRESS"]))
                    .all()
                )
                blocking_total += len(blocking_issues)

                for issue in blocking_issues:
                    if _existing_pending_alert(db, issue.id, "阻塞"):
                        continue

                    days_open = (now - issue.created_at).days if issue.created_at else 0
                    _create_issue_alert(
                        db,
                        issue,
                        alert_no=f"ALT-IB-{issue.id}-{now.strftime('%Y%m%d%H%M%S')}",
                        title="阻塞问题预警",
                        content=(
                            f'紧急问题 "{issue.title}" 已存在 {days_open} 天仍未解决，'
                            f"可能影响项目进度。问题描述："
                            f"{issue.description[:100] if issue.description else ''}..."
                        ),
                        level="CRITICAL",
                        now=now,
                    )
                    alert_count += 1

            db.commit()

            logger.info(
                f"阻塞问题检查完成: 发现 {blocking_total} 个阻塞问题, 生成 {alert_count} 个预警"
            )

            return {
                "blocking_issues": blocking_total,
                "alerts_created": alert_count,
                "timestamp": now.isoformat(),
            }

    except Exception as e:
        logger.error(f"阻塞问题检查失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def check_timeout_issues():
    """
    问题超时升级服务
    每天执行一次，检查长时间未处理的问题并自动升级
    """
    try:
        with get_db_session() as db:
            timeout_threshold = datetime.now() - timedelta(days=7)
            timeout_total = 0
            upgraded_count = 0

            for _tenant_id in iter_active_tenants(db):
                timeout_issues = (
                    db.query(Issue)
                    .filter(
                        Issue.status.in_(["OPEN", "IN_PROGRESS"]),
                        Issue.updated_at < timeout_threshold,
                    )
                    .all()
                )
                timeout_total += len(timeout_issues)

                for issue in timeout_issues:
                    if issue.priority == "LOW":
                        issue.priority = "MEDIUM"
                        upgraded_count += 1
                    elif issue.priority == "MEDIUM":
                        issue.priority = "HIGH"
                        upgraded_count += 1
                    elif issue.priority == "HIGH":
                        issue.priority = "URGENT"
                        upgraded_count += 1

                    from app.models.issue import IssueFollowUpRecord

                    follow_up = IssueFollowUpRecord(
                        issue_id=issue.id,
                        follow_up_type="STATUS_CHANGE",
                        content=f"问题超时自动升级优先级至 {issue.priority}",
                        operator_id=None,
                        operator_name="系统",
                        old_status=issue.status,
                        new_status=issue.status,
                        tenant_id=issue.tenant_id,
                    )
                    db.add(follow_up)
                    db.add(issue)

            db.commit()

            logger.info(
                f"问题超时检查完成: 发现 {timeout_total} 个超时问题, 升级 {upgraded_count} 个问题优先级"
            )

            return {
                "timeout_count": timeout_total,
                "upgraded_count": upgraded_count,
                "timestamp": datetime.now().isoformat(),
            }

    except Exception as e:
        logger.error(f"问题超时检查失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def daily_issue_statistics_snapshot():
    """
    问题统计快照服务
    每天凌晨3点执行，按租户生成问题统计快照并保存到数据库
    """
    try:
        with get_db_session() as db:
            snapshot_count = 0
            total_issues_all = 0

            for tenant_id in iter_active_tenants(db):
                total_issues = db.query(Issue).count()
                open_issues = db.query(Issue).filter(Issue.status == "OPEN").count()
                processing_issues = db.query(Issue).filter(Issue.status == "IN_PROGRESS").count()
                resolved_issues = db.query(Issue).filter(Issue.status == "RESOLVED").count()

                urgent_issues = db.query(Issue).filter(Issue.priority == "URGENT").count()
                high_priority_issues = db.query(Issue).filter(Issue.priority == "HIGH").count()
                medium_priority_issues = db.query(Issue).filter(Issue.priority == "MEDIUM").count()
                low_priority_issues = db.query(Issue).filter(Issue.priority == "LOW").count()

                project_stats = (
                    db.query(Issue.project_id, func.count(Issue.id).label("issue_count"))
                    .filter(Issue.project_id.isnot(None))
                    .group_by(Issue.project_id)
                    .all()
                )

                snapshot = IssueStatisticsSnapshot(
                    tenant_id=tenant_id,
                    snapshot_date=datetime.now().date(),
                    total_issues=total_issues,
                    open_issues=open_issues,
                    processing_issues=processing_issues,
                    resolved_issues=resolved_issues,
                    urgent_issues=urgent_issues,
                    high_priority_issues=high_priority_issues,
                    medium_priority_issues=medium_priority_issues,
                    low_priority_issues=low_priority_issues,
                    status_distribution={str(p.project_id): p.issue_count for p in project_stats},
                )
                db.add(snapshot)
                snapshot_count += 1
                total_issues_all += total_issues

            db.commit()

            logger.info(
                f"问题统计快照生成完成: 租户数 {snapshot_count}, 合计问题数 {total_issues_all}"
            )

            return {
                "tenant_count": snapshot_count,
                "total_issues": total_issues_all,
                "timestamp": datetime.now().isoformat(),
            }

    except Exception as e:
        logger.error(f"问题统计快照生成失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def check_issue_assignment_timeout():
    """
    问题分配超时检查
    每小时执行一次，检查长时间未分配的问题
    """
    try:
        with get_db_session() as db:
            assignment_timeout = datetime.now() - timedelta(hours=24)
            unassigned_total = 0
            alert_count = 0
            now = datetime.now()

            for _tenant_id in iter_active_tenants(db):
                unassigned_issues = (
                    db.query(Issue)
                    .filter(
                        Issue.status == "OPEN",
                        Issue.assignee_id.is_(None),
                        Issue.created_at < assignment_timeout,
                    )
                    .all()
                )
                unassigned_total += len(unassigned_issues)

                for issue in unassigned_issues:
                    if _existing_pending_alert(db, issue.id, "分配超时"):
                        continue

                    _create_issue_alert(
                        db,
                        issue,
                        alert_no=f"ALT-IA-{issue.id}-{now.strftime('%Y%m%d%H%M%S')}",
                        title="问题分配超时预警",
                        content=(
                            f'问题 "{issue.title}" 已创建超过24小时仍未分配处理人，请及时分配。'
                        ),
                        level="MEDIUM",
                        now=now,
                    )
                    alert_count += 1

            db.commit()

            logger.info(
                f"问题分配超时检查完成: 发现 {unassigned_total} 个未分配问题, 生成 {alert_count} 个预警"
            )

            return {
                "unassigned_issues": unassigned_total,
                "alerts_created": alert_count,
                "timestamp": now.isoformat(),
            }

    except Exception as e:
        logger.error(f"问题分配超时检查失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def check_issue_resolution_timeout():
    """
    问题解决超时检查
    每天执行一次，检查超过预期解决时间的问题
    """
    try:
        with get_db_session() as db:
            now = datetime.now()
            overdue_total = 0
            alert_count = 0

            for _tenant_id in iter_active_tenants(db):
                overdue_resolution_issues = (
                    db.query(Issue)
                    .filter(
                        Issue.status == "IN_PROGRESS",
                        Issue.due_date.isnot(None),
                        Issue.due_date < now.date(),
                    )
                    .all()
                )
                overdue_total += len(overdue_resolution_issues)

                for issue in overdue_resolution_issues:
                    if _existing_pending_alert(db, issue.id, "解决超时"):
                        continue

                    overdue_days = (now.date() - issue.due_date).days
                    urgency = "HIGH" if overdue_days >= 3 else "MEDIUM"
                    _create_issue_alert(
                        db,
                        issue,
                        alert_no=f"ALT-IR-{issue.id}-{now.strftime('%Y%m%d%H%M%S')}",
                        title="问题解决超时预警",
                        content=(
                            f'问题 "{issue.title}" 已超过预期解决时间 {overdue_days} 天，'
                            f'截止日期为 {issue.due_date.strftime("%Y-%m-%d")}。'
                        ),
                        level=urgency,
                        now=now,
                    )
                    alert_count += 1

            db.commit()

            logger.info(
                f"问题解决超时检查完成: 发现 {overdue_total} 个超时问题, 生成 {alert_count} 个预警"
            )

            return {
                "overdue_resolution_issues": overdue_total,
                "alerts_created": alert_count,
                "timestamp": now.isoformat(),
            }

    except Exception as e:
        logger.error(f"问题解决超时检查失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


# 导出所有任务函数
__all__ = [
    "check_overdue_issues",
    "check_blocking_issues",
    "check_timeout_issues",
    "daily_issue_statistics_snapshot",
    "check_issue_assignment_timeout",
    "check_issue_resolution_timeout",
]
