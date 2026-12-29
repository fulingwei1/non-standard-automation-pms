# -*- coding: utf-8 -*-
"""
售后服务 API

提供客户反馈、维修保养、技术支持工单的管理功能
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.endpoints.installation_dispatch.utils import generate_order_no
from app.core import security
from app.models.installation_dispatch import InstallationDispatchOrder
from app.models.after_sales import (
    AfterSalesCostEntry,
    AfterSalesFieldService,
    AfterSalesFeedback,
    AfterSalesKnowledge,
    AfterSalesMaintenance,
    AfterSalesSLA,
    AfterSalesSatisfaction,
    AfterSalesSpareIssue,
    AfterSalesSparePart,
    AfterSalesWarranty,
)
from app.models.project import Project, ProjectWarranty
from app.models.service import ServiceTicket
from app.models.user import User
from app.models.warehouse import Inventory, Warehouse
from app.schemas.service import ServiceTicketCreate
from app.services.after_sales.ticket_workflow import (
    append_ticket_timeline,
    map_support_problem_type,
)
from app.services.after_sales.warranty_calculator import (
    compute_warranty_window,
    evaluate_project_warranty,
    expire_outdated_warranties,
    format_date_safe,
    is_warranty_active,
)
from app.services.after_sales.warranty_cost_service import (
    ENTRY_TYPE_EXPENSE,
    ENTRY_TYPE_REVENUE,
    EXPENSE_CATEGORY_AFTER_SALES,
    EXPENSE_CATEGORY_WARRANTY,
    FIELD_SERVICE_PARTS_ESTIMATE_SOURCE,
    REVENUE_CATEGORY_AFTER_SALES,
    post_after_sales_cost,
    record_spare_issue_and_costs,
    summarize_warranty_costs,
)
from app.services.notification.channels.base import (
    NotificationChannel,
    NotificationPriority,
    NotificationRequest,
)
from app.services.notification.unified_notification_service import get_notification_service
from app.utils.permission_helpers import check_project_access_or_raise

router = APIRouter()
logger = logging.getLogger(__name__)

AFTER_SALES_TABLE_MODELS = (
    AfterSalesFeedback,
    AfterSalesMaintenance,
    AfterSalesWarranty,
    AfterSalesSparePart,
    AfterSalesSpareIssue,
    AfterSalesCostEntry,
    AfterSalesFieldService,
    AfterSalesSLA,
    AfterSalesSatisfaction,
    AfterSalesKnowledge,
)

AFTER_SALES_SPARE_WAREHOUSE_CODE = "AFTER_SALES_SPARES"
AFTER_SALES_SPARE_WAREHOUSE_NAME = "售后备件仓"

FIELD_SERVICE_STATUS_TRANSITIONS = {
    "PLANNED": ["IN_PROGRESS", "CANCELLED"],
    "IN_PROGRESS": ["COMPLETED", "CANCELLED"],
    "COMPLETED": [],
    "CANCELLED": [],
}


def _ensure_after_sales_tables(db: Session) -> None:
    bind = db.get_bind()
    for model in AFTER_SALES_TABLE_MODELS:
        model.__table__.create(bind=bind, checkfirst=True)
    ProjectWarranty.__table__.create(bind=bind, checkfirst=True)
    inspector = inspect(bind)
    if inspector.has_table("after_sales_field_services"):
        columns = {
            column["name"]
            for column in inspector.get_columns("after_sales_field_services")
        }
        optional_columns = {
            "dispatch_order_id": "INTEGER",
            "service_fee": "NUMERIC(12, 2) DEFAULT 0",
            "warranty_source": "VARCHAR(30)",
            "charge_required": "BOOLEAN DEFAULT 0",
            "charge_reason": "VARCHAR(50)",
            "charge_status": "VARCHAR(20) DEFAULT 'NOT_REQUIRED'",
        }
        for column_name, column_definition in optional_columns.items():
            if column_name not in columns:
                db.execute(
                    text(
                        "ALTER TABLE after_sales_field_services "
                        f"ADD COLUMN {column_name} {column_definition}"
                    )
                )
        db.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_asfs_dispatch_order "
                "ON after_sales_field_services(dispatch_order_id)"
            )
        )
    if inspector.has_table("after_sales_cost_entries"):
        cost_columns = {
            column["name"]
            for column in inspector.get_columns("after_sales_cost_entries")
        }
        cost_optional_columns = {
            "entry_type": "VARCHAR(20) DEFAULT 'EXPENSE'",
            "expense_category": "VARCHAR(40) DEFAULT 'WARRANTY_EXPENSE'",
        }
        for column_name, column_definition in cost_optional_columns.items():
            if column_name not in cost_columns:
                db.execute(
                    text(
                        "ALTER TABLE after_sales_cost_entries "
                        f"ADD COLUMN {column_name} {column_definition}"
                    )
                )
        db.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_asce_entry_type "
                "ON after_sales_cost_entries(entry_type)"
            )
        )
        db.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_asce_expense_category "
                "ON after_sales_cost_entries(expense_category)"
            )
        )


def _to_decimal(value, default: str = "0") -> Decimal:
    value = _query_default(value)
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def _query_default(value):
    if value.__class__.__module__.startswith("fastapi.params"):
        return value.default
    return value


def _spare_part_status(quantity: int, min_stock: int | None = None) -> str:
    if quantity <= 0:
        return "OUT_OF_STOCK"
    if min_stock is not None and quantity <= min_stock:
        return "LOW_STOCK"
    return "IN_STOCK"


def _evaluate_project_warranty(db: Session, project: Project, planned_date: date) -> dict:
    return evaluate_project_warranty(db, project, planned_date)


def _charge_status(charge_required: bool, total_cost: Decimal) -> str:
    if not charge_required:
        return "NOT_REQUIRED"
    return "PENDING" if total_cost > 0 else "TO_BE_PRICED"


def _is_warranty_active(
    start_date: Optional[date],
    end_date: Optional[date],
    status_value: Optional[str],
    as_of: date,
) -> bool:
    return is_warranty_active(start_date, end_date, status_value, as_of)


def _project_under_warranty(db: Session, project_id: int, planned_date: date) -> bool:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return False
    return bool(_evaluate_project_warranty(db, project, planned_date)["is_warranty"])


def _ensure_project_access(db: Session, current_user: User, project_id: int) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail=f"项目不存在 (ID: {project_id})")
    check_project_access_or_raise(
        db, current_user, project_id, "您没有权限访问该项目的售后数据"
    )
    return project


def _tenant_id_of(user: User) -> Optional[int]:
    return getattr(user, "tenant_id", None)


def _spare_warehouse_code(tenant_id: Optional[int]) -> str:
    if tenant_id is None:
        return AFTER_SALES_SPARE_WAREHOUSE_CODE
    return f"{AFTER_SALES_SPARE_WAREHOUSE_CODE}-T{tenant_id}"


def _dispatch_task_type(service_type: str) -> str:
    normalized = (service_type or "OTHER").upper()
    allowed = {"INSTALLATION", "DEBUGGING", "TRAINING", "MAINTENANCE", "REPAIR", "OTHER"}
    return normalized if normalized in allowed else "OTHER"


def _create_dispatch_order_for_field_service(
    db: Session,
    *,
    project: Project,
    field_service: AfterSalesFieldService,
    current_user: User,
    priority: str = "NORMAL",
) -> InstallationDispatchOrder:
    if not project.customer_id:
        raise HTTPException(status_code=400, detail="项目缺少客户，无法生成现场服务派工单")

    assigned = field_service.engineer_id is not None
    dispatch = InstallationDispatchOrder(
        order_no=generate_order_no(db),
        project_id=project.id,
        customer_id=project.customer_id,
        task_type=_dispatch_task_type(field_service.service_type),
        task_title=f"售后现场服务：{field_service.service_type}",
        task_description=field_service.service_content,
        scheduled_date=field_service.planned_date,
        estimated_hours=_to_decimal(field_service.service_hours) if field_service.service_hours else None,
        assigned_to_id=field_service.engineer_id,
        assigned_to_name=field_service.engineer_name,
        assigned_by_id=current_user.id if assigned else None,
        assigned_by_name=(current_user.real_name or current_user.username) if assigned else None,
        assigned_time=datetime.now() if assigned else None,
        status="ASSIGNED" if assigned else "PENDING",
        priority=priority,
        remark=f"after_sales_field_service_id={field_service.id}",
    )
    db.add(dispatch)
    db.flush()
    field_service.dispatch_order_id = dispatch.id
    db.add(field_service)
    return dispatch


def _get_or_create_spare_warehouse(
    db: Session, tenant_id: Optional[int] = None
) -> Warehouse:
    warehouse_code = _spare_warehouse_code(tenant_id)
    query = db.query(Warehouse).filter(Warehouse.warehouse_code == warehouse_code)
    if tenant_id is not None:
        query = query.filter(Warehouse.tenant_id == tenant_id)
    warehouse = query.first()
    if warehouse:
        return warehouse

    warehouse = Warehouse(
        tenant_id=tenant_id,
        warehouse_code=warehouse_code,
        warehouse_name=AFTER_SALES_SPARE_WAREHOUSE_NAME,
        warehouse_type="AFTER_SALES",
        is_active=True,
    )
    db.add(warehouse)
    db.flush()
    return warehouse


def _spare_part_batch_no(project_id: int) -> str:
    return f"AS-PROJ-{project_id}"


def _get_spare_part_inventory(
    db: Session,
    part: AfterSalesSparePart,
    *,
    create: bool,
    tenant_id: Optional[int] = None,
) -> Inventory | None:
    resolved_tenant = tenant_id if tenant_id is not None else getattr(part, "tenant_id", None)
    warehouse = _get_or_create_spare_warehouse(db, resolved_tenant)
    batch_no = _spare_part_batch_no(part.project_id)
    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.warehouse_id == warehouse.id,
            Inventory.material_code == part.part_no,
            Inventory.batch_no == batch_no,
        )
        .first()
    )
    if inventory or not create:
        return inventory

    inventory = Inventory(
        tenant_id=resolved_tenant,
        warehouse_id=warehouse.id,
        material_code=part.part_no,
        material_name=part.part_name,
        specification=part.part_spec,
        unit="件",
        quantity=Decimal("0"),
        available_quantity=Decimal("0"),
        reserved_quantity=Decimal("0"),
        min_stock=_to_decimal(part.min_stock),
        batch_no=batch_no,
    )
    db.add(inventory)
    db.flush()
    return inventory


def _sync_spare_part_inventory(
    db: Session, part: AfterSalesSparePart, tenant_id: Optional[int] = None
) -> Inventory:
    inventory = _get_spare_part_inventory(
        db, part, create=True, tenant_id=tenant_id or getattr(part, "tenant_id", None)
    )
    quantity = _to_decimal(part.quantity)
    inventory.material_name = part.part_name
    inventory.specification = part.part_spec
    inventory.quantity = quantity
    inventory.available_quantity = quantity
    inventory.min_stock = _to_decimal(part.min_stock)
    inventory.last_inbound_date = datetime.now() if quantity > 0 else inventory.last_inbound_date
    db.add(inventory)
    return inventory


def _format_service_ticket(ticket: ServiceTicket) -> dict:
    subject = ticket.problem_desc or ticket.problem_type or ticket.ticket_no
    return {
        "id": ticket.id,
        "ticket_no": ticket.ticket_no,
        "subject": subject,
        "description": ticket.problem_desc,
        "category": ticket.problem_type,
        "priority": ticket.urgency,
        "status": ticket.status,
        "created_at": ticket.created_at,
        "assignee_name": ticket.assigned_to_name,
        "source": "service_ticket",
    }


def _send_after_sales_notification(
    db: Session,
    *,
    project_id: int | None,
    current_user: User,
    event: str,
    title: str,
    content: str,
    source_type: str,
    source_id: int,
    priority: str = NotificationPriority.NORMAL,
) -> None:
    """Send a system notification for after-sales write-side events."""
    recipient_ids: set[int] = set()
    if project_id is not None:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project and project.pm_id:
            recipient_ids.add(project.pm_id)

    if not recipient_ids and current_user and current_user.id:
        recipient_ids.add(current_user.id)

    if not recipient_ids:
        return

    notification_service = get_notification_service(db)
    for recipient_id in sorted(recipient_ids):
        request = NotificationRequest(
            recipient_id=recipient_id,
            notification_type=f"AFTER_SALES_{event}",
            category="project",
            title=title,
            content=content,
            priority=priority,
            channels=[NotificationChannel.SYSTEM],
            source_type=source_type,
            source_id=source_id,
            link_url=(
                f"/projects/{project_id}/after-sales"
                if project_id is not None
                else "/service/knowledge-base"
            ),
            extra_data={"project_id": project_id, "event": event},
            force_send=True,
        )
        try:
            notification_service.send_notification(request)
        except Exception:
            logger.exception(
                "售后通知发送失败: event=%s source_type=%s source_id=%s recipient_id=%s",
                event,
                source_type,
                source_id,
                recipient_id,
            )


# ==================== 客户反馈管理 ====================

@router.get("/projects/{project_id}/feedback", response_model=List[dict])
def get_project_feedback(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """获取项目客户反馈列表"""
    _ensure_after_sales_tables(db)
    feedbacks = db.query(AfterSalesFeedback).filter(
        AfterSalesFeedback.project_id == project_id
    ).order_by(AfterSalesFeedback.created_at.desc()).all()
    
    return [
        {
            "id": f.id,
            "feedback_type": f.feedback_type,
            "feedback_content": f.feedback_content,
            "priority": f.priority,
            "status": f.status,
            "created_at": f.created_at,
            "assignee_name": f.assignee.username if f.assignee else None,
        }
        for f in feedbacks
    ]


@router.post("/projects/{project_id}/feedback", status_code=status.HTTP_201_CREATED)
def create_feedback(
    project_id: int,
    feedback_type: str = Query(..., description="反馈类型：COMPLAINT/SUGGESTION/PRAISE"),
    feedback_content: str = Query(..., description="反馈内容"),
    priority: str = Query("MEDIUM", description="优先级"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """创建客户反馈"""
    _ensure_after_sales_tables(db)
    feedback = AfterSalesFeedback(
        project_id=project_id,
        feedback_type=feedback_type,
        feedback_content=feedback_content,
        priority=priority,
        status="PENDING",
    )
    
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="FEEDBACK_CREATED",
        title="客户反馈已创建",
        content=f"项目 {project_id} 新增客户反馈：{feedback_type}",
        source_type="after_sales_feedback",
        source_id=feedback.id,
        priority=NotificationPriority.HIGH if priority in {"HIGH", "URGENT"} else NotificationPriority.NORMAL,
    )
    
    return {"id": feedback.id, "message": "反馈创建成功"}


@router.put("/projects/{project_id}/feedback/{feedback_id}")
def update_feedback(
    project_id: int,
    feedback_id: int,
    feedback_status: Optional[str] = Query(None, alias="status"),
    resolution: str = Query(""),
    assigned_to: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """更新客户反馈处理状态。"""
    _ensure_after_sales_tables(db)
    feedback = (
        db.query(AfterSalesFeedback)
        .filter(
            AfterSalesFeedback.id == feedback_id,
            AfterSalesFeedback.project_id == project_id,
        )
        .first()
    )
    if not feedback:
        raise HTTPException(status_code=404, detail="客户反馈不存在")

    if feedback_status:
        feedback.status = feedback_status
        if feedback_status in {"RESOLVED", "CLOSED"} and not feedback.resolved_at:
            feedback.resolved_at = datetime.now()
    if resolution:
        feedback.resolution = resolution
    if assigned_to is not None:
        feedback.assigned_to = assigned_to

    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="FEEDBACK_UPDATED",
        title="客户反馈已更新",
        content=f"项目 {project_id} 客户反馈状态更新为 {feedback.status}",
        source_type="after_sales_feedback",
        source_id=feedback.id,
    )
    return {
        "id": feedback.id,
        "status": feedback.status,
        "resolution": feedback.resolution,
        "resolved_at": feedback.resolved_at,
    }


# ==================== 维修保养管理 ====================

@router.get("/projects/{project_id}/maintenance", response_model=List[dict])
def get_project_maintenance(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """获取项目维修保养记录"""
    _ensure_after_sales_tables(db)
    records = db.query(AfterSalesMaintenance).filter(
        AfterSalesMaintenance.project_id == project_id
    ).order_by(AfterSalesMaintenance.scheduled_date.desc()).all()
    
    return [
        {
            "id": r.id,
            "maintenance_type": r.maintenance_type,
            "maintenance_content": r.maintenance_content,
            "scheduled_date": r.scheduled_date,
            "status": r.status,
            "technician_name": r.technician.username if r.technician else None,
        }
        for r in records
    ]


@router.post("/projects/{project_id}/maintenance", status_code=status.HTTP_201_CREATED)
def create_maintenance(
    project_id: int,
    maintenance_type: str = Query(..., description="保养类型"),
    maintenance_content: str = Query(..., description="保养内容"),
    scheduled_date: date = Query(..., description="计划日期"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """创建维修保养记录"""
    _ensure_after_sales_tables(db)
    record = AfterSalesMaintenance(
        project_id=project_id,
        maintenance_type=maintenance_type,
        maintenance_content=maintenance_content,
        scheduled_date=scheduled_date,
        status="SCHEDULED",
    )
    
    db.add(record)
    db.commit()
    db.refresh(record)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="MAINTENANCE_CREATED",
        title="维修保养记录已创建",
        content=f"项目 {project_id} 新增维修保养：{maintenance_type}",
        source_type="after_sales_maintenance",
        source_id=record.id,
    )
    
    return {"id": record.id, "message": "保养记录创建成功"}


@router.put("/projects/{project_id}/maintenance/{maintenance_id}")
def update_maintenance(
    project_id: int,
    maintenance_id: int,
    maintenance_status: Optional[str] = Query(None, alias="status"),
    completed_date: Optional[date] = Query(None),
    notes: str = Query(""),
    technician_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """更新维修保养记录状态。"""
    _ensure_after_sales_tables(db)
    record = (
        db.query(AfterSalesMaintenance)
        .filter(
            AfterSalesMaintenance.id == maintenance_id,
            AfterSalesMaintenance.project_id == project_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="维修保养记录不存在")

    if maintenance_status:
        record.status = maintenance_status
        if maintenance_status == "COMPLETED" and not record.completed_date:
            record.completed_date = completed_date or date.today()
    if completed_date:
        record.completed_date = completed_date
    if notes:
        record.notes = notes
    if technician_id is not None:
        record.technician_id = technician_id

    db.add(record)
    db.commit()
    db.refresh(record)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="MAINTENANCE_UPDATED",
        title="维修保养记录已更新",
        content=f"项目 {project_id} 维修保养状态更新为 {record.status}",
        source_type="after_sales_maintenance",
        source_id=record.id,
    )
    return {
        "id": record.id,
        "status": record.status,
        "completed_date": record.completed_date,
        "notes": record.notes,
    }


# ==================== 技术支持工单 ====================

@router.get("/projects/{project_id}/support-tickets", response_model=List[dict])
def get_project_support_tickets(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """获取项目技术支持工单"""
    _ensure_after_sales_tables(db)
    service_tickets = (
        db.query(ServiceTicket)
        .filter(ServiceTicket.project_id == project_id)
        .order_by(ServiceTicket.created_at.desc())
        .all()
    )

    return [_format_service_ticket(ticket) for ticket in service_tickets]


@router.post("/projects/{project_id}/support-tickets", status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    project_id: int,
    subject: str = Query(..., description="主题"),
    description: str = Query(..., description="问题描述"),
    category: str = Query("MECHANICAL", description="故障分类：MECHANICAL/ELECTRICAL/VISION/SOFTWARE/CUSTOMER_MISUSE/OTHER"),
    priority: str = Query("MEDIUM", description="优先级"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("aftersales:manage")),
):
    """创建技术支持工单"""
    _ensure_after_sales_tables(db)
    project = _ensure_project_access(db, current_user, project_id)
    if not project.customer_id:
        raise HTTPException(status_code=400, detail="项目缺少客户，无法创建统一服务工单")

    from app.api.v1.endpoints.service.tickets.crud import (
        create_service_ticket as create_central_service_ticket,
    )

    ticket = create_central_service_ticket(
        db=db,
        ticket_in=ServiceTicketCreate(
            project_id=project_id,
            customer_id=project.customer_id,
            problem_type=map_support_problem_type(category),
            problem_desc=description or subject,
            urgency=priority,
            reported_by=str(current_user.id or current_user.username),
            reported_time=datetime.now(),
        ),
        current_user=current_user,
    )
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="SUPPORT_TICKET_CREATED",
        title="技术支持工单已创建",
        content=f"项目 {project_id} 新增技术支持工单：{subject}",
        source_type="after_sales_support_ticket",
        source_id=ticket.id,
        priority=NotificationPriority.HIGH if priority in {"HIGH", "URGENT"} else NotificationPriority.NORMAL,
    )
    
    return {
        "id": ticket.id,
        "ticket_no": ticket.ticket_no,
        "message": "工单创建成功",
        "source": "service_ticket",
    }



# ==================== 质保管理 ====================

@router.get("/projects/{project_id}/warranty")
def get_warranty(project_id: int, as_of: Optional[date] = Query(None), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """获取项目质保信息"""
    _ensure_after_sales_tables(db)
    project = _ensure_project_access(db, current_user, project_id)
    as_of_date = _query_default(as_of) or date.today()
    expire_outdated_warranties(db, project_id, as_of_date)
    db.commit()

    warranties = db.query(AfterSalesWarranty).filter(AfterSalesWarranty.project_id == project_id).all()
    response = []
    for w in warranties:
        is_under_warranty = _is_warranty_active(
            w.warranty_start,
            w.warranty_end,
            w.status,
            as_of_date,
        )
        response.append(
            {
                "id": w.id,
                "source": "after_sales_warranty",
                "warranty_no": w.warranty_no,
                "warranty_type": w.warranty_type,
                "warranty_start": format_date_safe(w.warranty_start),
                "warranty_end": format_date_safe(w.warranty_end),
                "warranty_months": w.warranty_months,
                "status": w.status,
                "scope": w.scope,
                "is_under_warranty": is_under_warranty,
                "charge_required": not is_under_warranty,
            }
        )

    project_warranties = (
        db.query(ProjectWarranty)
        .filter(ProjectWarranty.project_id == project_id)
        .all()
    )
    for w in project_warranties:
        is_under_warranty = _is_warranty_active(
            w.warranty_start_date,
            w.warranty_end_date,
            w.warranty_status,
            as_of_date,
        )
        response.append(
            {
                "id": w.id,
                "source": "project_warranty",
                "warranty_no": None,
                "warranty_type": None,
                "warranty_start": format_date_safe(w.warranty_start_date),
                "warranty_end": format_date_safe(w.warranty_end_date),
                "warranty_months": w.warranty_period_months,
                "status": w.warranty_status,
                "scope": w.warranty_notes,
                "is_under_warranty": is_under_warranty,
                "charge_required": not is_under_warranty,
            }
        )

    if not response:
        evaluation = _evaluate_project_warranty(db, project, as_of_date)
        window_start = evaluation.get("warranty_start") or project.warranty_start_date
        window_end = evaluation.get("warranty_end") or project.warranty_end_date
        if window_start or window_end or evaluation.get("warranty_source"):
            is_under_warranty = bool(evaluation.get("is_warranty"))
            response.append(
                {
                    "id": evaluation.get("warranty_id"),
                    "source": evaluation.get("warranty_source") or "project_core",
                    "warranty_no": None,
                    "warranty_type": None,
                    "warranty_start": format_date_safe(window_start),
                    "warranty_end": format_date_safe(window_end),
                    "warranty_months": project.warranty_period_months,
                    "status": "ACTIVE" if is_under_warranty else "EXPIRED",
                    "scope": None,
                    "is_under_warranty": is_under_warranty,
                    "charge_required": not is_under_warranty,
                }
            )
    return response

@router.post("/projects/{project_id}/warranty", status_code=status.HTTP_201_CREATED)
def create_warranty(
    project_id: int,
    warranty_type: str = Query("STANDARD"),
    warranty_months: int = Query(12),
    scope: str = Query(""),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """创建质保记录（基于验收日 + 合同质保月数，避免重复 ACTIVE）。"""
    _ensure_after_sales_tables(db)
    project = _ensure_project_access(db, current_user, project_id)
    months = int(_query_default(warranty_months) or project.warranty_period_months or 12)
    window = compute_warranty_window(db, project, warranty_months=months)
    start = window["warranty_start"]
    end = window["warranty_end"]

    expire_outdated_warranties(db, project_id, date.today())
    existing_active = (
        db.query(AfterSalesWarranty)
        .filter(
            AfterSalesWarranty.project_id == project_id,
            AfterSalesWarranty.status == "ACTIVE",
        )
        .first()
    )
    if existing_active:
        existing_active.warranty_type = warranty_type or existing_active.warranty_type
        existing_active.warranty_months = months
        existing_active.warranty_start = start
        existing_active.warranty_end = end
        if scope:
            existing_active.scope = scope
        existing_active.customer_id = project.customer_id
        if existing_active.tenant_id is None:
            existing_active.tenant_id = _tenant_id_of(current_user)
        db.add(existing_active)
        db.commit()
        db.refresh(existing_active)
        return {
            "id": existing_active.id,
            "warranty_no": existing_active.warranty_no,
            "warranty_start": format_date_safe(existing_active.warranty_start),
            "warranty_end": format_date_safe(existing_active.warranty_end),
            "reused_existing": True,
        }

    warranty_no_base = f"WRT-{project_id}-{start.strftime('%Y%m%d')}"
    collision = (
        db.query(AfterSalesWarranty)
        .filter(AfterSalesWarranty.warranty_no.like(f"{warranty_no_base}%"))
        .count()
    )
    warranty_no = (
        warranty_no_base if collision == 0 else f"{warranty_no_base}-{collision + 1}"
    )
    w = AfterSalesWarranty(
        tenant_id=_tenant_id_of(current_user),
        project_id=project_id,
        customer_id=project.customer_id,
        warranty_no=warranty_no,
        warranty_type=warranty_type,
        warranty_start=start,
        warranty_end=end,
        warranty_months=months,
        scope=scope,
        status="ACTIVE",
    )
    db.add(w)
    if not project.warranty_period_months:
        project.warranty_period_months = months
    if not project.warranty_start_date:
        project.warranty_start_date = start
    if not project.warranty_end_date:
        project.warranty_end_date = end
    db.add(project)
    db.commit()
    db.refresh(w)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="WARRANTY_CREATED",
        title="质保记录已创建",
        content=f"项目 {project_id} 新增质保记录：{warranty_type}",
        source_type="after_sales_warranty",
        source_id=w.id,
    )
    return {
        "id": w.id,
        "warranty_no": w.warranty_no,
        "warranty_start": format_date_safe(w.warranty_start),
        "warranty_end": format_date_safe(w.warranty_end),
        "reused_existing": False,
    }


# ==================== 备件管理 ====================

@router.get("/projects/{project_id}/spare-parts")
def get_spare_parts(project_id: int, db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """获取项目备件列表"""
    _ensure_after_sales_tables(db)
    _ensure_project_access(db, current_user, project_id)
    parts = db.query(AfterSalesSparePart).filter(AfterSalesSparePart.project_id == project_id).all()
    response = []
    for part in parts:
        inventory = _get_spare_part_inventory(
            db, part, create=False, tenant_id=_tenant_id_of(current_user)
        )
        response.append(
            {
                "id": part.id,
                "part_no": part.part_no,
                "part_name": part.part_name,
                "quantity": part.quantity,
                "min_stock": part.min_stock,
                "unit_price": float(part.unit_price or 0),
                "status": part.status,
                "supplier": part.supplier,
                "inventory_quantity": float(inventory.quantity or 0) if inventory else None,
                "inventory_available_quantity": (
                    float(inventory.available_quantity or 0) if inventory else None
                ),
            }
        )
    return response

@router.post("/projects/{project_id}/spare-parts", status_code=status.HTTP_201_CREATED)
def create_spare_part(project_id: int, part_name: str = Query(...), part_spec: str = Query(""), quantity: int = Query(0), supplier: str = Query(""), part_no: str = Query(""), min_stock: int = Query(1), unit_price: Decimal = Query(Decimal("0")), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """添加备件"""
    _ensure_after_sales_tables(db)
    _ensure_project_access(db, current_user, project_id)
    tenant_id = _tenant_id_of(current_user)
    normalized_part_no = _query_default(part_no) or f"SP-{project_id}-{datetime.now().strftime('%H%M%S')}"
    min_stock_value = int(_query_default(min_stock) or 1)
    p = AfterSalesSparePart(
        tenant_id=tenant_id,
        project_id=project_id,
        part_no=normalized_part_no,
        part_name=part_name,
        part_spec=part_spec,
        quantity=quantity,
        min_stock=min_stock_value,
        unit_price=_to_decimal(unit_price),
        supplier=supplier,
        status=_spare_part_status(quantity, min_stock_value),
    )
    db.add(p)
    db.flush()
    inventory = _sync_spare_part_inventory(db, p, tenant_id=tenant_id)
    db.commit()
    db.refresh(p)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="SPARE_PART_CREATED",
        title="备件已添加",
        content=f"项目 {project_id} 新增备件：{part_name}",
        source_type="after_sales_spare_part",
        source_id=p.id,
    )
    return {
        "id": p.id,
        "part_no": p.part_no,
        "quantity": p.quantity,
        "inventory_available_quantity": float(inventory.available_quantity or 0),
    }


@router.post("/projects/{project_id}/spare-parts/{part_id}/issue")
def issue_spare_part(
    project_id: int,
    part_id: int,
    quantity: int = Query(..., gt=0),
    field_service_id: Optional[int] = Query(None),
    ticket_id: Optional[int] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """领用备件：扣减库存，写入独立领用台账，并归集质保/过保成本。"""
    _ensure_after_sales_tables(db)
    project = _ensure_project_access(db, current_user, project_id)
    part = (
        db.query(AfterSalesSparePart)
        .filter(AfterSalesSparePart.id == part_id, AfterSalesSparePart.project_id == project_id)
        .first()
    )
    if not part:
        raise HTTPException(status_code=404, detail="备件不存在")
    if (part.quantity or 0) < quantity:
        raise HTTPException(status_code=400, detail="备件库存不足")

    inventory = _get_spare_part_inventory(
        db, part, create=False, tenant_id=_tenant_id_of(current_user)
    )
    issue_quantity = _to_decimal(quantity)
    if not inventory or _to_decimal(inventory.available_quantity) < issue_quantity:
        raise HTTPException(status_code=400, detail="库存台账可用数量不足")

    part.quantity = (part.quantity or 0) - quantity
    part.status = _spare_part_status(part.quantity, part.min_stock)
    inventory.quantity = _to_decimal(inventory.quantity) - issue_quantity
    inventory.available_quantity = _to_decimal(inventory.available_quantity) - issue_quantity
    inventory.last_outbound_date = datetime.now()

    field_service = None
    is_warranty = True
    if field_service_id is not None:
        field_service = (
            db.query(AfterSalesFieldService)
            .filter(
                AfterSalesFieldService.id == field_service_id,
                AfterSalesFieldService.project_id == project_id,
            )
            .first()
        )
        if not field_service:
            raise HTTPException(status_code=404, detail="现场服务记录不存在")
        is_warranty = bool(field_service.is_warranty)
        field_service.parts_cost = _to_decimal(field_service.parts_cost) + (
            _to_decimal(part.unit_price) * issue_quantity
        )
        field_service.total_cost = (
            _to_decimal(field_service.travel_cost)
            + _to_decimal(field_service.parts_cost)
            + _to_decimal(field_service.service_fee)
        )
        field_service.charge_status = _charge_status(
            bool(field_service.charge_required),
            _to_decimal(field_service.total_cost),
        )
        db.add(field_service)
    else:
        as_of = date.today()
        is_warranty = bool(
            _evaluate_project_warranty(db, project, as_of).get("is_warranty")
        )

    ledger = record_spare_issue_and_costs(
        db,
        project_id=project_id,
        part=part,
        quantity=quantity,
        unit_price=_to_decimal(part.unit_price),
        is_warranty=is_warranty,
        field_service_id=field_service.id if field_service else None,
        ticket_id=_query_default(ticket_id)
        or (field_service.ticket_id if field_service else None),
        tenant_id=_tenant_id_of(current_user),
        issued_by=current_user.id,
    )

    db.add(part)
    db.add(inventory)
    db.commit()
    db.refresh(part)
    db.refresh(inventory)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="SPARE_PART_ISSUED",
        title="备件已领用",
        content=f"项目 {project_id} 领用备件 {part.part_name} × {quantity}",
        source_type="after_sales_spare_part",
        source_id=part.id,
    )
    return {
        "id": part.id,
        "part_no": part.part_no,
        "quantity": part.quantity,
        "inventory_available_quantity": float(inventory.available_quantity or 0),
        "field_service_parts_cost": (
            float(field_service.parts_cost or 0) if field_service is not None else None
        ),
        "is_warranty": is_warranty,
        "cost_bucket": ledger["issue"].cost_bucket,
        "issue_id": ledger["issue"].id,
        "cost_entry_id": ledger["cost_entry"].id,
        "issued_amount": float(ledger["total_amount"]),
        "voided_parts_estimates": ledger.get("voided_parts_estimates", 0),
    }


# ==================== 现场服务 ====================

@router.get("/projects/{project_id}/field-services")
def get_field_services(project_id: int, db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """获取项目现场服务记录"""
    _ensure_after_sales_tables(db)
    _ensure_project_access(db, current_user, project_id)
    services = db.query(AfterSalesFieldService).filter(AfterSalesFieldService.project_id == project_id).all()
    return [{"id": s.id, "service_no": s.service_no, "service_type": s.service_type, "service_content": s.service_content, "planned_date": str(s.planned_date) if s.planned_date else None, "engineer_name": s.engineer_name, "status": s.status, "is_warranty": s.is_warranty, "warranty_source": s.warranty_source, "charge_required": s.charge_required, "charge_reason": s.charge_reason, "charge_status": s.charge_status, "service_fee": float(s.service_fee or 0), "travel_cost": float(s.travel_cost or 0), "parts_cost": float(s.parts_cost or 0), "total_cost": float(s.total_cost or 0), "dispatch_order_id": s.dispatch_order_id, "ticket_id": s.ticket_id} for s in services]

@router.post("/projects/{project_id}/field-services", status_code=status.HTTP_201_CREATED)
def create_field_service(
    project_id: int,
    service_type: str = Query(...),
    service_content: str = Query(...),
    planned_date: date = Query(...),
    engineer_name: str = Query(""),
    engineer_id: Optional[int] = Query(None),
    ticket_id: Optional[int] = Query(None),
    force_warranty_override: bool = Query(False, description="仅管理员可强制覆盖系统质保判定"),
    is_warranty: Optional[bool] = Query(None),
    priority: str = Query("NORMAL"),
    service_fee: Decimal = Query(Decimal("0")),
    travel_cost: Decimal = Query(Decimal("0")),
    parts_cost: Decimal = Query(Decimal("0")),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """创建现场服务记录（质保判定以系统计算为准，默认忽略客户端覆盖）。"""
    _ensure_after_sales_tables(db)
    project = _ensure_project_access(db, current_user, project_id)

    engineer_id_value = _query_default(engineer_id)
    engineer_name_value = _query_default(engineer_name) or ""
    if engineer_id_value and not engineer_name_value:
        engineer = db.query(User).filter(User.id == engineer_id_value).first()
        if not engineer:
            raise HTTPException(status_code=404, detail="服务工程师不存在")
        engineer_name_value = engineer.real_name or engineer.username

    warranty_evaluation = _evaluate_project_warranty(db, project, planned_date)
    warranty_flag = bool(warranty_evaluation["is_warranty"])
    warranty_source = warranty_evaluation["warranty_source"]
    # 默认禁止客户端覆盖质保判定；仅显式 force + 超管才允许
    if (
        bool(_query_default(force_warranty_override))
        and _query_default(is_warranty) is not None
        and bool(getattr(current_user, "is_superuser", False))
    ):
        warranty_flag = bool(_query_default(is_warranty))
        warranty_source = "manual_override"

    ticket_id_value = _query_default(ticket_id)
    if ticket_id_value is not None:
        ticket = (
            db.query(ServiceTicket)
            .filter(ServiceTicket.id == ticket_id_value, ServiceTicket.project_id == project_id)
            .first()
        )
        if not ticket:
            raise HTTPException(status_code=404, detail="关联服务工单不存在")

    service_fee_value = _to_decimal(service_fee)
    travel_cost_value = _to_decimal(travel_cost)
    parts_cost_value = _to_decimal(parts_cost)
    # 质保内不向客户收取服务费；内部成本仍记台账
    if warranty_flag:
        service_fee_value = Decimal("0")
    total_cost = service_fee_value + travel_cost_value + parts_cost_value
    charge_required = not warranty_flag
    service_no_base = f"FS-{project_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    s = AfterSalesFieldService(
        tenant_id=_tenant_id_of(current_user),
        project_id=project_id,
        customer_id=project.customer_id,
        ticket_id=ticket_id_value,
        service_no=service_no_base,
        service_type=service_type,
        service_content=service_content,
        planned_date=planned_date,
        engineer_id=engineer_id_value,
        engineer_name=engineer_name_value,
        status="PLANNED",
        is_warranty=warranty_flag,
        warranty_source=warranty_source,
        service_fee=service_fee_value,
        travel_cost=travel_cost_value,
        parts_cost=parts_cost_value,
        total_cost=total_cost,
        charge_required=charge_required,
        charge_reason="OUT_OF_WARRANTY" if charge_required else "WARRANTY_COVERED",
        charge_status=_charge_status(charge_required, total_cost),
    )
    db.add(s)
    db.flush()
    dispatch = _create_dispatch_order_for_field_service(
        db,
        project=project,
        field_service=s,
        current_user=current_user,
        priority=_query_default(priority) or "NORMAL",
    )

    # 独立售后台账：费用进期间费用口径，过保服务费记收入；绝不写 ProjectCost
    expense_category = (
        EXPENSE_CATEGORY_WARRANTY if warranty_flag else EXPENSE_CATEGORY_AFTER_SALES
    )
    if travel_cost_value > 0:
        post_after_sales_cost(
            db,
            project_id=project_id,
            amount=travel_cost_value,
            cost_category="WARRANTY_TRAVEL" if warranty_flag else "BILLABLE_TRAVEL",
            is_warranty=warranty_flag,
            source_type="after_sales_field_service_travel",
            source_id=s.id,
            source_no=s.service_no,
            description=f"售后差旅费用 {s.service_no}",
            cost_date=planned_date,
            tenant_id=_tenant_id_of(current_user),
            field_service_id=s.id,
            ticket_id=ticket_id_value,
            created_by=current_user.id,
            entry_type=ENTRY_TYPE_EXPENSE,
            expense_category=expense_category,
        )
    if parts_cost_value > 0:
        # 手工预估备件成本；若后续真实出库，将被 spare issue 替代（防重复）
        post_after_sales_cost(
            db,
            project_id=project_id,
            amount=parts_cost_value,
            cost_category="WARRANTY_PARTS" if warranty_flag else "BILLABLE_PARTS",
            is_warranty=warranty_flag,
            source_type=FIELD_SERVICE_PARTS_ESTIMATE_SOURCE,
            source_id=s.id,
            source_no=s.service_no,
            description=f"售后服务备件预估 {s.service_no}",
            cost_date=planned_date,
            tenant_id=_tenant_id_of(current_user),
            field_service_id=s.id,
            ticket_id=ticket_id_value,
            created_by=current_user.id,
            entry_type=ENTRY_TYPE_EXPENSE,
            expense_category=expense_category,
        )
    if service_fee_value > 0:
        # 过保服务费 = 售后收入，不计入成本合计
        post_after_sales_cost(
            db,
            project_id=project_id,
            amount=service_fee_value,
            cost_category="AFTER_SALES_REVENUE",
            is_warranty=False,
            source_type="after_sales_field_service_fee",
            source_id=s.id,
            source_no=s.service_no,
            description=f"过保服务费收入 {s.service_no}",
            cost_date=planned_date,
            tenant_id=_tenant_id_of(current_user),
            field_service_id=s.id,
            ticket_id=ticket_id_value,
            created_by=current_user.id,
            entry_type=ENTRY_TYPE_REVENUE,
            expense_category=REVENUE_CATEGORY_AFTER_SALES,
        )

    db.commit()
    db.refresh(s)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="FIELD_SERVICE_CREATED",
        title="现场服务记录已创建",
        content=f"项目 {project_id} 新增现场服务：{service_type}",
        source_type="after_sales_field_service",
        source_id=s.id,
    )
    return {
        "id": s.id,
        "service_no": s.service_no,
        "dispatch_order_id": dispatch.id,
        "is_warranty": s.is_warranty,
        "warranty_source": s.warranty_source,
        "charge_required": s.charge_required,
        "charge_status": s.charge_status,
        "total_cost": float(s.total_cost or 0),
        "ticket_id": s.ticket_id,
    }


@router.put("/projects/{project_id}/field-services/{service_id}/status")
def update_field_service_status(
    project_id: int,
    service_id: int,
    service_status: str = Query(..., alias="status"),
    actual_date: Optional[date] = Query(None),
    service_hours: Optional[int] = Query(None),
    report_content: str = Query(""),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """更新现场服务状态，并同步关联安装调试派工单。"""
    _ensure_after_sales_tables(db)
    service = (
        db.query(AfterSalesFieldService)
        .filter(AfterSalesFieldService.id == service_id, AfterSalesFieldService.project_id == project_id)
        .first()
    )
    if not service:
        raise HTTPException(status_code=404, detail="现场服务记录不存在")

    _ensure_project_access(db, current_user, project_id)
    next_status = _query_default(service_status)
    if next_status not in FIELD_SERVICE_STATUS_TRANSITIONS:
        raise HTTPException(status_code=400, detail="现场服务状态无效")

    current_fs_status = service.status or "PLANNED"
    if next_status != current_fs_status:
        allowed = FIELD_SERVICE_STATUS_TRANSITIONS.get(current_fs_status, [])
        if next_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"不允许的现场服务状态转换: {current_fs_status} → {next_status}。"
                    f"允许的转换: {', '.join(allowed) if allowed else '无'}"
                ),
            )

    dispatch = (
        db.query(InstallationDispatchOrder)
        .filter(InstallationDispatchOrder.id == service.dispatch_order_id)
        .first()
        if service.dispatch_order_id
        else None
    )
    if not dispatch:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail=f"项目不存在 (ID: {project_id})")
        dispatch = _create_dispatch_order_for_field_service(
            db,
            project=project,
            field_service=service,
            current_user=current_user,
        )

    service.status = next_status
    actual_date_value = _query_default(actual_date)
    service_hours_value = _query_default(service_hours)
    report_content_value = _query_default(report_content) or ""

    if next_status == "IN_PROGRESS":
        # 仅在派工单处于可前进状态时同步，避免非法回退
        if dispatch.status in {"PENDING", "ASSIGNED", "IN_PROGRESS"}:
            if dispatch.status in {"PENDING", "ASSIGNED"}:
                dispatch.status = "IN_PROGRESS"
            dispatch.start_time = dispatch.start_time or datetime.now()
            dispatch.progress = max(dispatch.progress or 0, 10)
    elif next_status == "COMPLETED":
        service.actual_date = actual_date_value or date.today()
        if service_hours_value is not None:
            service.service_hours = service_hours_value
        if report_content_value:
            service.report_content = report_content_value
        if dispatch.status != "CANCELLED":
            dispatch.status = "COMPLETED"
            dispatch.end_time = dispatch.end_time or datetime.now()
            dispatch.progress = 100
            dispatch.actual_hours = (
                _to_decimal(service_hours_value)
                if service_hours_value is not None
                else _to_decimal(service.service_hours)
            )
            dispatch.execution_notes = report_content_value or dispatch.execution_notes
    elif next_status == "CANCELLED":
        if dispatch.status not in {"COMPLETED"}:
            dispatch.status = "CANCELLED"

    db.add(service)
    db.add(dispatch)
    db.commit()
    db.refresh(service)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="FIELD_SERVICE_UPDATED",
        title="现场服务状态已更新",
        content=f"项目 {project_id} 现场服务状态更新为 {service.status}",
        source_type="after_sales_field_service",
        source_id=service.id,
    )
    return {
        "id": service.id,
        "status": service.status,
        "dispatch_order_id": service.dispatch_order_id,
    }



# ==================== SLA 管理 ====================

@router.get("/projects/{project_id}/sla-stats")
def get_sla_stats(project_id: int, db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """获取项目 SLA 统计"""
    _ensure_after_sales_tables(db)
    from app.models.after_sales import AfterSalesSLA
    sla_records = db.query(AfterSalesSLA).filter(AfterSalesSLA.project_id == project_id).all()
    total = len(sla_records)
    response_met = sum(1 for s in sla_records if s.response_met)
    resolve_met = sum(1 for s in sla_records if s.resolve_met)
    return {
        "total": total,
        "response_met_rate": round(response_met / total * 100, 1) if total else 0,
        "resolve_met_rate": round(resolve_met / total * 100, 1) if total else 0,
        "avg_response_hours": round(sum(s.actual_response_hours or 0 for s in sla_records) / total, 1) if total else 0,
        "avg_resolve_hours": round(sum(s.actual_resolve_hours or 0 for s in sla_records) / total, 1) if total else 0,
    }


# ==================== 客户满意度 ====================

@router.get("/projects/{project_id}/satisfaction")
def get_satisfaction(project_id: int, db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """获取项目满意度统计"""
    _ensure_after_sales_tables(db)
    from app.models.after_sales import AfterSalesSatisfaction
    records = db.query(AfterSalesSatisfaction).filter(AfterSalesSatisfaction.project_id == project_id).all()
    total = len(records)
    if not total:
        return {"total": 0, "avg_overall": 0, "avg_nps": 0}
    return {
        "total": total,
        "avg_overall": round(sum(r.overall_score or 0 for r in records) / total, 1),
        "avg_response": round(sum(r.response_score or 0 for r in records) / total, 1),
        "avg_quality": round(sum(r.quality_score or 0 for r in records) / total, 1),
        "avg_attitude": round(sum(r.attitude_score or 0 for r in records) / total, 1),
        "avg_nps": round(sum(r.nps_score or 0 for r in records) / total, 1),
        "promoters": sum(1 for r in records if (r.nps_score or 0) >= 9),
        "passives": sum(1 for r in records if 7 <= (r.nps_score or 0) <= 8),
        "detractors": sum(1 for r in records if (r.nps_score or 0) <= 6),
    }

@router.post("/projects/{project_id}/satisfaction", status_code=status.HTTP_201_CREATED)
def create_satisfaction(project_id: int, overall_score: int = Query(..., ge=1, le=10), response_score: int = Query(5, ge=1, le=10), quality_score: int = Query(5, ge=1, le=10), attitude_score: int = Query(5, ge=1, le=10), nps_score: int = Query(5, ge=0, le=10), comments: str = Query(""), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """提交满意度评价"""
    _ensure_after_sales_tables(db)
    from app.models.after_sales import AfterSalesSatisfaction
    s = AfterSalesSatisfaction(project_id=project_id, overall_score=overall_score, response_score=response_score, quality_score=quality_score, attitude_score=attitude_score, nps_score=nps_score, comments=comments)
    db.add(s)
    db.commit()
    db.refresh(s)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="SATISFACTION_CREATED",
        title="满意度评价已提交",
        content=f"项目 {project_id} 新增满意度评价，综合评分 {overall_score}",
        source_type="after_sales_satisfaction",
        source_id=s.id,
    )
    return {"id": s.id, "message": "满意度评价已提交"}


# ==================== 知识库 ====================

@router.get("/knowledge")
def search_knowledge(keyword: str = Query(""), category: str = Query(None), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """搜索售后知识库"""
    _ensure_after_sales_tables(db)
    from app.models.after_sales import AfterSalesKnowledge
    query = db.query(AfterSalesKnowledge).filter(AfterSalesKnowledge.status == "PUBLISHED")
    if keyword:
        query = query.filter(AfterSalesKnowledge.title.contains(keyword) | AfterSalesKnowledge.keywords.contains(keyword) | AfterSalesKnowledge.content.contains(keyword))
    if category:
        query = query.filter(AfterSalesKnowledge.category == category)
    results = query.order_by(AfterSalesKnowledge.view_count.desc()).limit(20).all()
    return [{"id": k.id, "title": k.title, "category": k.category, "keywords": k.keywords, "view_count": k.view_count, "helpful_count": k.helpful_count} for k in results]

@router.post("/knowledge", status_code=status.HTTP_201_CREATED)
def create_knowledge(title: str = Query(...), category: str = Query("FAQ"), content: str = Query(...), keywords: str = Query(""), project_type: str = Query(""), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """添加知识库文章"""
    _ensure_after_sales_tables(db)
    from app.models.after_sales import AfterSalesKnowledge
    k = AfterSalesKnowledge(title=title, category=category, content=content, keywords=keywords, project_type=project_type, status="PUBLISHED", created_by=current_user.id)
    db.add(k)
    db.commit()
    db.refresh(k)
    _send_after_sales_notification(
        db,
        project_id=None,
        current_user=current_user,
        event="KNOWLEDGE_CREATED",
        title="售后知识已创建",
        content=f"新增售后知识：{title}",
        source_type="after_sales_knowledge",
        source_id=k.id,
    )
    return {"id": k.id, "message": "知识库文章已创建"}


# ==================== 工单升级 ====================

@router.post("/projects/{project_id}/support-tickets/{ticket_id}/escalate")
def escalate_ticket(project_id: int, ticket_id: int, reason: str = Query(...), db: Session = Depends(deps.get_db), current_user: User = Depends(security.get_current_active_user)):
    """工单升级：仅提升优先级并写审计时间线，不绕过状态机。"""
    _ensure_after_sales_tables(db)
    _ensure_project_access(db, current_user, project_id)
    service_ticket = (
        db.query(ServiceTicket)
        .filter(ServiceTicket.id == ticket_id, ServiceTicket.project_id == project_id)
        .first()
    )
    if not service_ticket:
        raise HTTPException(status_code=404, detail="工单不存在")
    # 升级优先级（不改变工单状态，避免 PENDING→IN_PROGRESS 非法跳过派工）
    priority_order = ["LOW", "MEDIUM", "HIGH", "URGENT"]
    current_priority = service_ticket.urgency or "LOW"
    current_idx = priority_order.index(current_priority) if current_priority in priority_order else 0
    new_priority = current_priority
    if current_idx < len(priority_order) - 1:
        new_priority = priority_order[current_idx + 1]
    service_ticket.urgency = new_priority
    append_ticket_timeline(
        service_ticket,
        event_type="ESCALATED",
        user_name=current_user.real_name or current_user.username,
        description=f"优先级升级 {current_priority} → {new_priority}：{reason}",
        extra={"from_priority": current_priority, "to_priority": new_priority},
    )
    ticket_no = service_ticket.ticket_no
    source_id = service_ticket.id
    previous_status = service_ticket.status
    db.commit()
    db.refresh(service_ticket)
    _send_after_sales_notification(
        db,
        project_id=project_id,
        current_user=current_user,
        event="TICKET_ESCALATED",
        title="售后工单已升级",
        content=f"项目 {project_id} 售后工单 {ticket_no} 已升级：{reason}",
        source_type="after_sales_support_ticket",
        source_id=source_id,
        priority=NotificationPriority.HIGH,
    )
    return {
        "id": source_id,
        "new_priority": new_priority,
        "status": previous_status,
        "message": f"工单已升级为 {new_priority}，原因：{reason}",
    }


@router.get("/projects/{project_id}/warranty-costs")
def get_warranty_costs(
    project_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.get_current_active_user),
):
    """获取项目售后质保成本汇总（IPO 质保费用核查）。"""
    _ensure_after_sales_tables(db)
    _ensure_project_access(db, current_user, project_id)
    return summarize_warranty_costs(db, project_id)
