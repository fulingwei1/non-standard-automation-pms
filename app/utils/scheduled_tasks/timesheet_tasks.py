# -*- coding: utf-8 -*-
"""
定时任务 - 工时相关任务
包含：工时填报提醒、工时汇总、审批超时提醒、同步失败提醒等
"""
import logging
from datetime import date, datetime, timedelta

from app.dependencies import get_db_session

logger = logging.getLogger(__name__)


def _active_tenant_ids(db):
    """启用中的租户 ID 列表，供后台汇总按公司隔离处理。"""
    from app.models.tenant import Tenant, TenantStatus

    active = TenantStatus.ACTIVE.value
    return [
        row[0]
        for row in db.query(Tenant.id)
        .filter(Tenant.status.in_((active, active.lower())))
        .order_by(Tenant.id)
    ]


def _aggregate_for_tenants(db, year, month):
    """按租户循环执行月度工时汇总，显式设置租户上下文。"""
    from app.core.middleware.tenant_middleware import (
        set_current_tenant_id,
        set_current_user_is_superuser,
    )
    from app.services.timesheet.timesheet_aggregation_service import (
        TimesheetAggregationService,
    )

    results = []
    for tenant_id in _active_tenant_ids(db):
        set_current_tenant_id(tenant_id)
        set_current_user_is_superuser(False)
        try:
            service = TimesheetAggregationService(db)
            result = service.aggregate_monthly_timesheet(year, month)
            results.append({"tenant_id": tenant_id, **(result or {})})
        finally:
            set_current_tenant_id(None)
            set_current_user_is_superuser(None)
    return {
        "message": f"已按 {len(results)} 个租户完成汇总",
        "tenant_count": len(results),
        "results": results,
    }


def daily_timesheet_reminder_task():
    """
    每日工时填报提醒任务
    每天上午9:00执行，提醒未填报昨天工时的用户
    """
    from app.services.timesheet.reminder import notify_timesheet_missing

    try:
        with get_db_session() as db:
            count = notify_timesheet_missing(db)
            logger.info(f"[{datetime.now()}] 每日工时填报提醒完成: 发送 {count} 条提醒")

            return {"reminder_count": count, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"[{datetime.now()}] 每日工时填报提醒失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def weekly_timesheet_reminder_task():
    """
    每周工时填报提醒任务
    每周一上午10:00执行，提醒未完成上周工时填报的用户
    """
    from app.services.timesheet.reminder import notify_weekly_timesheet_missing

    try:
        with get_db_session() as db:
            count = notify_weekly_timesheet_missing(db)
            logger.info(f"[{datetime.now()}] 每周工时填报提醒完成: 发送 {count} 条提醒")

            return {"reminder_count": count, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"[{datetime.now()}] 每周工时填报提醒失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def timesheet_anomaly_alert_task():
    """
    异常工时预警任务
    每天下午14:00执行，检测并提醒异常工时记录
    """
    from app.models.timesheet_reminder import ReminderTypeEnum
    from app.services.timesheet.reminder.anomaly_detector import TimesheetAnomalyDetector
    from app.services.timesheet.reminder.notification_sender import NotificationSender
    from app.services.timesheet.reminder.reminder_manager import TimesheetReminderManager

    try:
        with get_db_session() as db:
            # 使用新的异常检测器
            detector = TimesheetAnomalyDetector(db)
            anomalies = detector.detect_all_anomalies(
                start_date=date.today() - timedelta(days=1), end_date=date.today()
            )

            # 为每个异常创建提醒
            manager = TimesheetReminderManager(db)
            sender = NotificationSender(db)
            reminder_count = 0

            for anomaly in anomalies:
                # 创建提醒记录
                reminder = manager.create_reminder_record(
                    reminder_type=ReminderTypeEnum.ANOMALY_TIMESHEET,
                    user_id=anomaly.user_id,
                    user_name=anomaly.user_name,
                    title=f"异常工时预警：{anomaly.anomaly_type.value}",
                    content=anomaly.description,
                    source_type="anomaly",
                    source_id=anomaly.id,
                    extra_data=anomaly.anomaly_data,
                    priority="HIGH",
                )

                # 发送通知
                sender.send_reminder_notification(reminder)
                manager.mark_reminder_sent(reminder.id, ["SYSTEM"])
                reminder_count += 1

            logger.info(
                f"[{datetime.now()}] 异常工时预警完成: 检测到 {len(anomalies)} 条异常，发送 {reminder_count} 条提醒"
            )

            return {
                "anomaly_count": len(anomalies),
                "reminder_count": reminder_count,
                "timestamp": datetime.now().isoformat(),
            }
    except Exception as e:
        logger.error(f"[{datetime.now()}] 异常工时预警失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def timesheet_approval_timeout_reminder_task():
    """
    工时审批超时提醒任务
    每天上午11:00和下午15:00执行，提醒审批超时的记录
    """
    from app.services.timesheet.reminder import notify_approval_timeout

    try:
        with get_db_session() as db:
            count = notify_approval_timeout(db, timeout_hours=24)
            logger.info(f"[{datetime.now()}] 工时审批超时提醒完成: 发送 {count} 条提醒")

            return {"reminder_count": count, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"[{datetime.now()}] 工时审批超时提醒失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def timesheet_sync_failure_alert_task():
    """
    工时数据同步失败提醒任务
    每天下午16:00执行，检查并提醒同步失败的记录
    """
    from app.services.timesheet.reminder import notify_sync_failure

    try:
        with get_db_session() as db:
            count = notify_sync_failure(db)
            logger.info(f"[{datetime.now()}] 工时数据同步失败提醒完成: 发送 {count} 条提醒")

            return {"alert_count": count, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error(f"[{datetime.now()}] 工时数据同步失败提醒失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}


def daily_timesheet_aggregation_task():
    """
    每日工时汇总任务
    每天凌晨1点执行，汇总前一天的数据
    """
    with get_db_session() as db:
        try:
            # 汇总前一天的数据
            yesterday = date.today() - timedelta(days=1)
            year = yesterday.year
            month = yesterday.month
            result = _aggregate_for_tenants(db, year, month)

            logger.info(
                f"[{datetime.now()}] 每日工时汇总完成（{year}年{month}月）: "
                f"{result.get('message', '')}"
            )

            return result
        except Exception as e:
            logger.error(f"[{datetime.now()}] 每日工时汇总失败: {str(e)}")
            import traceback

            traceback.print_exc()
            return {"error": str(e)}


def weekly_timesheet_aggregation_task():
    """
    每周工时汇总任务
    每周一凌晨2点执行，汇总上一周的数据
    """
    with get_db_session() as db:
        try:
            # 汇总上一周的数据（上周一到上周日）
            today = date.today()
            days_since_monday = today.weekday()
            last_monday = today - timedelta(days=days_since_monday + 7)
            last_sunday = last_monday + timedelta(days=6)

            # 如果跨月，需要分别汇总
            if last_monday.month == last_sunday.month:
                year = last_monday.year
                month = last_monday.month
                result = _aggregate_for_tenants(db, year, month)
                logger.info(f"[{datetime.now()}] 每周工时汇总完成（{year}年{month}月）")
            else:
                first = _aggregate_for_tenants(db, last_monday.year, last_monday.month)
                second = _aggregate_for_tenants(db, last_sunday.year, last_sunday.month)
                logger.info(f"[{datetime.now()}] 每周工时汇总：跨月情况，分别汇总")
                result = {
                    "message": "跨月汇总完成",
                    "months": [first, second],
                }

            return result
        except Exception as e:
            logger.error(f"[{datetime.now()}] 每周工时汇总失败: {str(e)}")
            import traceback

            traceback.print_exc()
            return {"error": str(e)}


def monthly_timesheet_aggregation_task():
    """
    每月工时汇总任务
    每月1号凌晨3点执行，汇总上一个月的数据
    """
    with get_db_session() as db:
        try:
            # 计算上个月
            today = date.today()
            if today.month == 1:
                year = today.year - 1
                month = 12
            else:
                year = today.year
                month = today.month - 1

            result = _aggregate_for_tenants(db, year, month)

            logger.info(
                f"[{datetime.now()}] 月度工时汇总完成（{year}年{month}月）: "
                f"{result.get('message', '')}"
            )

            return result
        except Exception as e:
            logger.error(f"[{datetime.now()}] 月度工时汇总失败: {str(e)}")
            import traceback

            traceback.print_exc()
            return {"error": str(e)}


def calculate_monthly_labor_cost_task():
    """
    计算月度人工成本任务
    每月5号凌晨执行，计算上月的人工成本分摊
    """
    from app.services.cost.labor_cost_service import LaborCostCalculationService

    try:
        with get_db_session() as db:
            # 计算上个月
            today = date.today()
            if today.month == 1:
                year = today.year - 1
                month = 12
            else:
                year = today.year
                month = today.month - 1

            service = LaborCostCalculationService(db)
            result = service.calculate_monthly_costs(year, month)

            logger.info(
                f"[{datetime.now()}] 月度人工成本计算完成（{year}年{month}月）: "
                f"{result.get('message', '')}"
            )

            return result
    except Exception as e:
        logger.error(f"[{datetime.now()}] 月度人工成本计算失败: {str(e)}")
        import traceback

        traceback.print_exc()
        return {"error": str(e)}
