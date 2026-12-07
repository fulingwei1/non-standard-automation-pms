# -*- coding: utf-8 -*-
"""
异常事件管理服务
"""

import logging
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.common.pagination import get_pagination_params
from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.alert import (
    ExceptionAction,
    ExceptionEscalation,
    ExceptionEvent,
)
from app.models.issue import Issue
from app.models.user import User
from app.schemas.alert import (
    ExceptionEventCreate,
    ExceptionEventResolve,
    ExceptionEventResponse,
    ExceptionEventUpdate,
    ExceptionEventVerify,
)
from app.schemas.common import PaginatedResponse
from app.services.notification.channels.base import NotificationPriority, NotificationRequest
from app.services.notification.unified_notification_service import get_notification_service
from app.utils.db_helpers import save_obj

logger = logging.getLogger(__name__)


def _resolve_user_id(current_user) -> Optional[int]:
    """兼容传入 User 对象或直接传入用户 ID。"""
    if current_user is None:
        return None
    if isinstance(current_user, int):
        return current_user
    return getattr(current_user, "id", None)


class ExceptionEventsService:
    """异常事件管理服务"""

    def __init__(self, db: Session):
        self.db = db

    def get_exception_events(
        self,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        event_type: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        project_id: Optional[int] = None,
    ) -> PaginatedResponse:
        """获取异常事件列表"""
        query = self.db.query(ExceptionEvent).options(joinedload(ExceptionEvent.project))

        # 搜索条件
        query = apply_keyword_filter(
            query,
            ExceptionEvent,
            keyword,
            ["event_no", "event_title", "event_description"],
        )

        # 筛选条件
        if severity:
            query = query.filter(ExceptionEvent.severity == severity)

        if status:
            query = query.filter(ExceptionEvent.status == status)

        if event_type:
            query = query.filter(ExceptionEvent.event_type == event_type)

        if start_date:
            query = query.filter(ExceptionEvent.discovered_at >= start_date)

        if end_date:
            query = query.filter(ExceptionEvent.discovered_at <= end_date)

        if project_id:
            query = query.filter(ExceptionEvent.project_id == project_id)

        # 按发现时间倒序（兼容模型字段演进）
        order_field = getattr(ExceptionEvent, "discovered_at", None) or getattr(
            ExceptionEvent, "created_at", None
        )
        if order_field is not None:
            query = query.order_by(order_field.desc())

        # 分页
        pagination = get_pagination_params(page=page, page_size=page_size)
        total = query.count()
        query = apply_pagination(query, pagination.offset, pagination.limit)
        items = query.all()

        return PaginatedResponse(
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
            pages=pagination.pages_for_total(total),
            items=[ExceptionEventResponse.model_validate(item) for item in items],
        )

    def get_exception_event(self, event_id: int) -> Optional[ExceptionEvent]:
        """获取单个异常事件"""
        return (
            self.db.query(ExceptionEvent)
            .options(
                joinedload(ExceptionEvent.project),
                joinedload(ExceptionEvent.actions),
                joinedload(ExceptionEvent.escalations),
            )
            .filter(ExceptionEvent.id == event_id)
            .first()
        )

    def _generate_event_no(self) -> str:
        """生成异常编号：EX + 日期(yymmdd) + 3 位序号。"""
        prefix = f"EX{datetime.now(timezone.utc).strftime('%y%m%d')}"

        last_no = (
            self.db.query(ExceptionEvent.event_no)
            .filter(ExceptionEvent.event_no.like(f"{prefix}%"))
            .order_by(ExceptionEvent.event_no.desc())
            .first()
        )

        seq = 1
        if last_no is not None:
            raw = (
                last_no[0]
                if isinstance(last_no, (tuple, list))
                else getattr(last_no, "event_no", None)
            )
            try:
                seq = int(str(raw)[-3:]) + 1
            except (TypeError, ValueError):
                seq = 1

        return f"{prefix}{seq:03d}"

    def create_exception_event(
        self, event_data: ExceptionEventCreate, current_user: User
    ) -> ExceptionEvent:
        """创建异常事件"""
        user_id = _resolve_user_id(current_user)
        now = datetime.now(timezone.utc)

        exception_event = ExceptionEvent(
            event_no=self._generate_event_no(),
            source_type=event_data.source_type,
            source_id=event_data.source_id,
            alert_id=event_data.alert_id,
            project_id=event_data.project_id,
            machine_id=event_data.machine_id,
            event_type=event_data.event_type,
            severity=event_data.severity,
            event_title=event_data.event_title,
            event_description=event_data.event_description,
            discovered_at=now,
            discovered_by=user_id,
            discovery_location=event_data.discovery_location,
            impact_scope=event_data.impact_scope,
            impact_description=event_data.impact_description,
            schedule_impact=event_data.schedule_impact,
            cost_impact=event_data.cost_impact or 0,
            responsible_dept=event_data.responsible_dept,
            responsible_user_id=event_data.responsible_user_id,
            due_date=event_data.due_date,
            attachments=event_data.attachments,
            status="OPEN",
            created_by=user_id,
        )

        save_obj(self.db, exception_event)

        # 自动分配处理人
        self._auto_assign_handler(exception_event)

        # 发送通知
        self._send_exception_notification(exception_event, "created")

        return exception_event

    def update_exception_event(
        self, event_id: int, event_data: ExceptionEventUpdate, current_user: User
    ) -> Optional[ExceptionEvent]:
        """更新异常事件"""
        exception_event = self.get_exception_event(event_id)
        if not exception_event:
            return None

        # 更新字段（仅允许模型上真实存在的列）
        updatable_fields = {
            "severity",
            "event_title",
            "event_description",
            "impact_scope",
            "impact_description",
            "schedule_impact",
            "cost_impact",
            "responsible_dept",
            "responsible_user_id",
            "due_date",
            "root_cause",
            "cause_category",
            "solution",
            "preventive_measures",
            "status",
        }
        update_data = event_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field in updatable_fields:
                setattr(exception_event, field, value)

        exception_event.updated_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(exception_event)

        return exception_event

    def resolve_exception_event(
        self, event_id: int, resolve_data: ExceptionEventResolve, current_user: User
    ) -> Optional[ExceptionEvent]:
        """解决异常事件"""
        exception_event = self.get_exception_event(event_id)
        if not exception_event:
            return None

        if exception_event.status == "RESOLVED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="异常事件已经解决")

        now = datetime.now(timezone.utc)
        exception_event.status = "RESOLVED"
        exception_event.resolved_by = _resolve_user_id(current_user)
        exception_event.resolved_at = now
        exception_event.solution = resolve_data.solution
        exception_event.resolution_note = resolve_data.resolution_note
        exception_event.preventive_measures = resolve_data.preventive_measures
        exception_event.updated_at = now

        self.db.commit()
        self.db.refresh(exception_event)

        # 发送通知
        self._send_exception_notification(exception_event, "resolved")

        return exception_event

    def verify_exception_event(
        self, event_id: int, verify_data: ExceptionEventVerify, current_user: User
    ) -> Optional[ExceptionEvent]:
        """验证异常事件解决方案"""
        exception_event = self.get_exception_event(event_id)
        if not exception_event:
            return None

        if exception_event.status != "RESOLVED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="只能验证已解决的异常事件"
            )

        now = datetime.now(timezone.utc)
        verification_result = (verify_data.verification_result or "").upper()
        exception_event.status = "VERIFIED" if verification_result == "VERIFIED" else "REOPENED"
        exception_event.verification_result = verification_result
        exception_event.verified_by = _resolve_user_id(current_user)
        exception_event.verified_at = now
        exception_event.updated_at = now

        self.db.commit()
        self.db.refresh(exception_event)

        return exception_event

    def add_exception_action(
        self, event_id: int, action_data: dict, current_user: User
    ) -> ExceptionAction:
        """添加异常事件处理动作"""
        exception_action = ExceptionAction(
            event_id=event_id,
            action_type=action_data["action_type"],
            action_content=action_data.get("description", ""),
            old_status=action_data.get("old_status"),
            new_status=action_data.get("new_status"),
            created_by=_resolve_user_id(current_user),
        )

        save_obj(self.db, exception_action)

        return exception_action

    def escalate_exception_event(
        self, event_id: int, escalation_data: dict, current_user: User
    ) -> ExceptionEvent:
        """升级异常事件"""
        exception_event = self.get_exception_event(event_id)
        if not exception_event:
            return None

        user_id = _resolve_user_id(current_user)
        now = datetime.now(timezone.utc)

        escalation = ExceptionEscalation(
            event_id=event_id,
            escalation_level=escalation_data["escalation_level"],
            escalated_from=user_id,
            escalated_to=escalation_data["escalated_to"],
            escalated_at=now,
            escalation_reason=escalation_data["escalation_reason"],
        )

        self.db.add(escalation)

        # 更新事件状态
        exception_event.status = "ESCALATED"
        exception_event.responsible_user_id = escalation_data["escalated_to"]
        exception_event.updated_at = now

        self.db.commit()
        self.db.refresh(exception_event)

        # 发送升级通知
        self._send_escalation_notification(exception_event, escalation)

        return exception_event

    def create_exception_from_issue(self, issue_id: int, current_user: User) -> ExceptionEvent:
        """从问题创建异常事件"""
        issue = self.db.query(Issue).filter(Issue.id == issue_id).first()
        if not issue:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="问题不存在")

        user_id = _resolve_user_id(current_user)

        exception_event = ExceptionEvent(
            event_no=self._generate_event_no(),
            source_type="issue",
            source_id=issue.id,
            project_id=issue.project_id,
            event_type="quality_issue",
            severity=self._determine_exception_severity(issue),
            event_title=f"【异常】{issue.title}",
            event_description=issue.description,
            discovered_at=datetime.now(timezone.utc),
            discovered_by=user_id,
            status="OPEN",
            created_by=user_id,
        )

        save_obj(self.db, exception_event)

        return exception_event

    def _auto_assign_handler(self, exception_event: ExceptionEvent):
        """自动分配处理人

        分配策略（按优先级）：
        1. 如果关联项目有项目经理，分配给项目经理
        2. 如果有责任部门，分配给该部门负责人
        3. 严重程度为 critical 时，额外升级通知
        """
        try:
            assigned = False

            # 策略1: 项目经理
            if exception_event.project_id and exception_event.project:
                pm_id = getattr(exception_event.project, "pm_id", None)
                if pm_id:
                    exception_event.responsible_user_id = pm_id
                    exception_event.status = "ASSIGNED"
                    self.db.commit()
                    self.db.refresh(exception_event)
                    assigned = True
                    logger.info(
                        "异常事件已自动分配给项目经理 (event_id=%s, pm_id=%s)",
                        exception_event.id,
                        pm_id,
                    )

            # 策略2: 按部门查找负责人
            if not assigned and exception_event.responsible_dept:
                dept_user = (
                    self.db.query(User)
                    .filter(
                        User.department == exception_event.responsible_dept,
                        User.is_active == True,
                        User.position.in_(["部门经理", "主管", "负责人", "manager"]),
                    )
                    .first()
                )
                if dept_user:
                    exception_event.responsible_user_id = dept_user.id
                    exception_event.status = "ASSIGNED"
                    self.db.commit()
                    self.db.refresh(exception_event)
                    assigned = True
                    logger.info(
                        "异常事件已自动分配给部门负责人 (event_id=%s, user_id=%s, dept=%s)",
                        exception_event.id,
                        dept_user.id,
                        exception_event.responsible_dept,
                    )

            if not assigned:
                logger.warning(
                    "异常事件未能自动分配处理人 (event_id=%s, type=%s, severity=%s)",
                    exception_event.id,
                    exception_event.event_type,
                    exception_event.severity,
                )

        except Exception as e:
            logger.error("自动分配处理人失败 (event_id=%s): %s", exception_event.id, str(e))

    def _determine_exception_severity(self, issue: Issue) -> str:
        """根据问题确定异常严重程度"""
        severity_mapping = {
            "critical": "critical",
            "high": "high",
            "medium": "medium",
            "low": "low",
        }
        return severity_mapping.get(issue.severity, "medium")

    def _send_exception_notification(self, exception_event: ExceptionEvent, action: str):
        """发送异常事件通知"""
        try:
            notification_service = get_notification_service(self.db)

            action_labels = {
                "created": "新建",
                "resolved": "已解决",
                "escalated": "已升级",
                "verified": "已验证",
            }
            action_label = action_labels.get(action, action)

            title = f"异常事件{action_label}: {getattr(exception_event, 'event_title', '') or ''}"
            content = (
                f"异常编号: {getattr(exception_event, 'event_no', 'N/A')}\n"
                f"类型: {exception_event.event_type}\n"
                f"严重程度: {exception_event.severity}\n"
                f"状态: {exception_event.status}\n"
                f"描述: {getattr(exception_event, 'event_description', '') or ''}"
            )

            # 通知责任人
            recipient_ids = set()
            if getattr(exception_event, "responsible_user_id", None):
                recipient_ids.add(exception_event.responsible_user_id)
            if getattr(exception_event, "discovered_by", None):
                recipient_ids.add(exception_event.discovered_by)
            if getattr(exception_event, "created_by", None):
                recipient_ids.add(exception_event.created_by)

            for recipient_id in recipient_ids:
                if not recipient_id:
                    continue
                request = NotificationRequest(
                    recipient_id=recipient_id,
                    notification_type="exception_event",
                    category="alert",
                    title=title,
                    content=content,
                    priority=(
                        NotificationPriority.HIGH
                        if exception_event.severity in ("critical", "high")
                        else NotificationPriority.NORMAL
                    ),
                    source_type="exception_event",
                    source_id=exception_event.id,
                )
                notification_service.send_notification(request)

            logger.info(
                "异常事件通知已发送 (event_id=%s, action=%s, recipients=%s)",
                exception_event.id,
                action,
                recipient_ids,
            )
        except Exception as e:
            logger.error(
                "发送异常事件通知失败 (event_id=%s, action=%s): %s",
                exception_event.id,
                action,
                str(e),
            )

    def _send_escalation_notification(
        self, exception_event: ExceptionEvent, escalation: ExceptionEscalation
    ):
        """发送升级通知"""
        try:
            notification_service = get_notification_service(self.db)

            title = f"异常事件升级通知: {getattr(exception_event, 'event_title', '') or ''}"
            content = (
                f"异常编号: {getattr(exception_event, 'event_no', 'N/A')}\n"
                f"升级级别: {escalation.escalation_level}\n"
                f"升级原因: {escalation.escalation_reason}\n"
                f"严重程度: {exception_event.severity}\n"
                f"描述: {getattr(exception_event, 'event_description', '') or ''}"
            )

            # 通知被升级的处理人
            if escalation.escalated_to:
                request = NotificationRequest(
                    recipient_id=escalation.escalated_to,
                    notification_type="exception_escalation",
                    category="alert",
                    title=title,
                    content=content,
                    priority=NotificationPriority.HIGH,
                    source_type="exception_event",
                    source_id=exception_event.id,
                    force_send=True,  # 升级通知强制发送
                )
                notification_service.send_notification(request)

            logger.info(
                "升级通知已发送 (event_id=%s, escalation_id=%s, escalated_to=%s)",
                exception_event.id,
                escalation.id,
                escalation.escalated_to,
            )
        except Exception as e:
            logger.error("发送升级通知失败 (event_id=%s): %s", exception_event.id, str(e))

    # ------------------------------------------------------------------
    # 简化别名方法（向后兼容）
    # ------------------------------------------------------------------

    def create_event(self, event_data, current_user=None):
        """create_exception_event 的别名"""
        if current_user is not None:
            return self.create_exception_event(event_data, current_user)
        # 简化模式：event_data 包含所有信息
        return self.create_exception_event(event_data, event_data)

    def get_event(self, event_id: int):
        """get_exception_event 的别名"""
        return self.get_exception_event(event_id)

    def list_events(self, page: int = 1, page_size: int = 20, **kwargs):
        """get_exception_events 的别名"""
        return self.get_exception_events(page=page, page_size=page_size, **kwargs)
