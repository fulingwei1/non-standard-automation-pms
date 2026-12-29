# -*- coding: utf-8 -*-
"""
服务模型 - 枚举定义
"""
from enum import Enum
from typing import Optional, Union


class ServiceTicketStatusEnum(str, Enum):
    """服务工单状态

    闭环：受理(PENDING) → 派工(ASSIGNED) → 现场/远程处理(IN_PROGRESS)
         → 客户确认(RESOLVED) → 结案复盘(CLOSED)
    """

    PENDING = "PENDING"  # 受理待派工
    ASSIGNED = "ASSIGNED"  # 已派工
    IN_PROGRESS = "IN_PROGRESS"  # 现场处理 / 远程解决
    RESOLVED = "RESOLVED"  # 待客户确认
    CLOSED = "CLOSED"  # 结案复盘


SERVICE_TICKET_STATUS_TRANSITIONS: dict[str, list[str]] = {
    ServiceTicketStatusEnum.PENDING.value: [
        ServiceTicketStatusEnum.ASSIGNED.value,
        ServiceTicketStatusEnum.IN_PROGRESS.value,
    ],
    ServiceTicketStatusEnum.ASSIGNED.value: [
        ServiceTicketStatusEnum.IN_PROGRESS.value,
    ],
    ServiceTicketStatusEnum.IN_PROGRESS.value: [
        ServiceTicketStatusEnum.RESOLVED.value,
    ],
    ServiceTicketStatusEnum.RESOLVED.value: [
        ServiceTicketStatusEnum.CLOSED.value,
        ServiceTicketStatusEnum.IN_PROGRESS.value,  # 客户驳回后重新处理
    ],
    ServiceTicketStatusEnum.CLOSED.value: [],
}


class ServiceTicketUrgencyEnum(str, Enum):
    """服务工单紧急程度"""

    LOW = "LOW"  # 低
    MEDIUM = "MEDIUM"  # 中
    HIGH = "HIGH"  # 高
    URGENT = "URGENT"  # 紧急


class ServiceTicketProblemTypeEnum(str, Enum):
    """故障分类（反哺研发改进）"""

    SOFTWARE = "SOFTWARE"  # 软件
    MECHANICAL = "MECHANICAL"  # 机械
    ELECTRICAL = "ELECTRICAL"  # 电气
    VISION = "VISION"  # 视觉
    OPERATION = "OPERATION"  # 操作问题
    CUSTOMER_MISUSE = "CUSTOMER_MISUSE"  # 客户误操作
    OTHER = "OTHER"  # 其他


class ServiceRecordTypeEnum(str, Enum):
    """服务记录类型"""

    INSTALLATION = "INSTALLATION"  # 安装调试
    TRAINING = "TRAINING"  # 操作培训
    MAINTENANCE = "MAINTENANCE"  # 定期维护
    REPAIR = "REPAIR"  # 故障维修
    OTHER = "OTHER"  # 其他


class ServiceRecordStatusEnum(str, Enum):
    """服务记录状态"""

    SCHEDULED = "SCHEDULED"  # 已排期
    IN_PROGRESS = "IN_PROGRESS"  # 进行中
    COMPLETED = "COMPLETED"  # 已完成
    CANCELLED = "CANCELLED"  # 已取消


class CommunicationTypeEnum(str, Enum):
    """沟通方式"""

    PHONE = "PHONE"  # 电话
    EMAIL = "EMAIL"  # 邮件
    ON_SITE = "ON_SITE"  # 现场
    WECHAT = "WECHAT"  # 微信
    MEETING = "MEETING"  # 会议
    OTHER = "OTHER"  # 其他


class SurveyStatusEnum(str, Enum):
    """满意度调查状态"""

    DRAFT = "DRAFT"  # 待发送
    SENT = "SENT"  # 已发送
    PENDING = "PENDING"  # 待回复
    COMPLETED = "COMPLETED"  # 已完成
    EXPIRED = "EXPIRED"  # 已过期


class SurveyTypeEnum(str, Enum):
    """调查类型"""

    PROJECT = "PROJECT"  # 项目满意度
    SERVICE = "SERVICE"  # 服务满意度
    PRODUCT = "PRODUCT"  # 产品满意度


class KnowledgeBaseStatusEnum(str, Enum):
    """知识库文章状态"""

    DRAFT = "DRAFT"  # 草稿
    PUBLISHED = "PUBLISHED"  # 已发布
    ARCHIVED = "ARCHIVED"  # 已归档


def _normalize_enum_value(
    value: Optional[Union[str, Enum]], aliases: dict[str, str]
) -> Optional[Union[str, Enum]]:
    if value is None or isinstance(value, Enum):
        return value
    raw_value = str(value)
    normalized = aliases.get(
        raw_value,
        aliases.get(raw_value.upper(), aliases.get(raw_value.lower(), raw_value)),
    )
    return normalized


def normalize_service_ticket_status(value: Optional[Union[str, Enum]]) -> Optional[Union[str, Enum]]:
    return _normalize_enum_value(
        value,
        {
            "pending": ServiceTicketStatusEnum.PENDING.value,
            "draft": ServiceTicketStatusEnum.PENDING.value,
            "accepted": ServiceTicketStatusEnum.PENDING.value,
            "assigned": ServiceTicketStatusEnum.ASSIGNED.value,
            "dispatched": ServiceTicketStatusEnum.ASSIGNED.value,
            "in_progress": ServiceTicketStatusEnum.IN_PROGRESS.value,
            "onsite": ServiceTicketStatusEnum.IN_PROGRESS.value,
            "remote": ServiceTicketStatusEnum.IN_PROGRESS.value,
            "active": ServiceTicketStatusEnum.IN_PROGRESS.value,
            "pending_verify": ServiceTicketStatusEnum.RESOLVED.value,
            "customer_confirm": ServiceTicketStatusEnum.RESOLVED.value,
            "resolved": ServiceTicketStatusEnum.RESOLVED.value,
            "approved": ServiceTicketStatusEnum.RESOLVED.value,
            "closed": ServiceTicketStatusEnum.CLOSED.value,
            "completed": ServiceTicketStatusEnum.CLOSED.value,
        },
    )


def normalized_service_ticket_status_value(
    value: Optional[Union[str, Enum]],
) -> Optional[str]:
    normalized = normalize_service_ticket_status(value)
    if normalized is None:
        return None
    if isinstance(normalized, Enum):
        return str(normalized.value)
    return str(normalized)


def get_service_ticket_transition_rules() -> dict[str, list[str]]:
    return {
        current_status: list(next_statuses)
        for current_status, next_statuses in SERVICE_TICKET_STATUS_TRANSITIONS.items()
    }


def validate_service_ticket_transition(
    current_status: Optional[Union[str, Enum]],
    new_status: Optional[Union[str, Enum]],
) -> tuple[bool, Optional[str]]:
    normalized_current = normalized_service_ticket_status_value(current_status)
    normalized_new = normalized_service_ticket_status_value(new_status)
    valid_statuses = {status.value for status in ServiceTicketStatusEnum}

    if normalized_new not in valid_statuses:
        return False, f"无效的状态值: {normalized_new}"

    if normalized_current not in valid_statuses:
        return False, f"当前状态无效，不能转换: {normalized_current}"

    if normalized_current == normalized_new:
        return True, None

    allowed_statuses = SERVICE_TICKET_STATUS_TRANSITIONS.get(normalized_current, [])
    if normalized_new not in allowed_statuses:
        allowed_text = ", ".join(allowed_statuses) if allowed_statuses else "无"
        return (
            False,
            f"不允许的状态转换: {normalized_current} → {normalized_new}。允许的转换: {allowed_text}",
        )

    return True, None


def normalize_service_record_status(value: Optional[Union[str, Enum]]) -> Optional[Union[str, Enum]]:
    return _normalize_enum_value(
        value,
        {
            "scheduled": ServiceRecordStatusEnum.SCHEDULED.value,
            "draft": ServiceRecordStatusEnum.SCHEDULED.value,
            "pending": ServiceRecordStatusEnum.SCHEDULED.value,
            "in_progress": ServiceRecordStatusEnum.IN_PROGRESS.value,
            "active": ServiceRecordStatusEnum.IN_PROGRESS.value,
            "approved": ServiceRecordStatusEnum.COMPLETED.value,
            "completed": ServiceRecordStatusEnum.COMPLETED.value,
            "cancelled": ServiceRecordStatusEnum.CANCELLED.value,
            "canceled": ServiceRecordStatusEnum.CANCELLED.value,
        },
    )


def normalize_survey_status(value: Optional[Union[str, Enum]]) -> Optional[Union[str, Enum]]:
    return _normalize_enum_value(
        value,
        {
            "draft": SurveyStatusEnum.DRAFT.value,
            "sent": SurveyStatusEnum.SENT.value,
            "pending": SurveyStatusEnum.PENDING.value,
            "active": SurveyStatusEnum.PENDING.value,
            "approved": SurveyStatusEnum.SENT.value,
            "completed": SurveyStatusEnum.COMPLETED.value,
            "expired": SurveyStatusEnum.EXPIRED.value,
        },
    )


def normalize_knowledge_base_status(value: Optional[Union[str, Enum]]) -> Optional[Union[str, Enum]]:
    return _normalize_enum_value(
        value,
        {
            "draft": KnowledgeBaseStatusEnum.DRAFT.value,
            "草稿": KnowledgeBaseStatusEnum.DRAFT.value,
            "published": KnowledgeBaseStatusEnum.PUBLISHED.value,
            "已发布": KnowledgeBaseStatusEnum.PUBLISHED.value,
            "archived": KnowledgeBaseStatusEnum.ARCHIVED.value,
            "已归档": KnowledgeBaseStatusEnum.ARCHIVED.value,
        },
    )
