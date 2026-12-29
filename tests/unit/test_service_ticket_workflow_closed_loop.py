# -*- coding: utf-8 -*-
"""客诉/售后工单闭环：派工状态机、故障分类、升级不绕过状态。"""

import uuid
from datetime import datetime

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import after_sales
from app.api.v1.endpoints.service.tickets.assignment import assign_service_ticket
from app.api.v1.endpoints.service.tickets.status import (
    close_service_ticket,
    update_service_ticket_status,
)
from app.models.project import Customer, Project
from app.models.service import ServiceTicket
from app.models.service.enums import (
    ServiceTicketProblemTypeEnum,
    ServiceTicketStatusEnum,
    validate_service_ticket_transition,
)
from app.models.user import User
from app.schemas.service import ServiceTicketAssign, ServiceTicketClose
from app.services.after_sales.ticket_workflow import map_support_problem_type


def _seed(db_session, *, status: str = ServiceTicketStatusEnum.PENDING.value):
    suffix = uuid.uuid4().hex[:8]
    admin = User(
        username=f"wf-admin-{suffix}",
        password_hash="x",
        real_name="Workflow Admin",
        is_active=True,
        is_superuser=True,
    )
    engineer = User(
        username=f"wf-eng-{suffix}",
        password_hash="x",
        real_name="现场工程师",
        is_active=True,
    )
    customer = Customer(customer_code=f"WF-CUST-{suffix}", customer_name="闭环客户")
    db_session.add_all([admin, engineer, customer])
    db_session.flush()
    project = Project(
        project_code=f"WF-PROJ-{suffix}",
        project_name="闭环项目",
        customer_id=customer.id,
        pm_id=admin.id,
    )
    db_session.add(project)
    db_session.flush()
    ticket = ServiceTicket(
        ticket_no=f"WF-TICKET-{suffix}",
        project_id=project.id,
        customer_id=customer.id,
        problem_type=ServiceTicketProblemTypeEnum.MECHANICAL.value,
        problem_desc="传动机构异响",
        urgency="MEDIUM",
        reported_by=str(admin.id),
        reported_time=datetime(2026, 7, 4, 9, 0),
        status=status,
    )
    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)
    return admin, engineer, project, ticket


def test_fault_category_mapping_covers_vision_and_misuse():
    assert map_support_problem_type("TECHNICAL") == "OTHER"
    assert map_support_problem_type("视觉") == "VISION"
    assert map_support_problem_type("CUSTOMER_MISUSE") == "CUSTOMER_MISUSE"
    assert map_support_problem_type("机械") == "MECHANICAL"


def test_assign_moves_pending_to_assigned_with_audit(db_session):
    admin, engineer, _, ticket = _seed(db_session)

    assign_service_ticket(
        db=db_session,
        ticket_id=ticket.id,
        assign_in=ServiceTicketAssign(assignee_id=engineer.id),
        current_user=admin,
    )
    db_session.refresh(ticket)

    assert ticket.status == ServiceTicketStatusEnum.ASSIGNED.value
    assert ticket.assigned_to_id == engineer.id
    assert ticket.assigned_time is not None
    assert ticket.response_time is not None
    assert any(item.get("type") == "ASSIGNED" for item in (ticket.timeline or []))


def test_closed_loop_happy_path_with_customer_confirm(db_session):
    admin, engineer, _, ticket = _seed(db_session)

    assign_service_ticket(
        db=db_session,
        ticket_id=ticket.id,
        assign_in=ServiceTicketAssign(assignee_id=engineer.id),
        current_user=admin,
    )
    update_service_ticket_status(
        db=db_session,
        ticket_id=ticket.id,
        status=ServiceTicketStatusEnum.IN_PROGRESS.value,
        current_user=admin,
    )
    update_service_ticket_status(
        db=db_session,
        ticket_id=ticket.id,
        status=ServiceTicketStatusEnum.RESOLVED.value,
        current_user=admin,
    )
    close_service_ticket(
        db=db_session,
        ticket_id=ticket.id,
        close_in=ServiceTicketClose(solution="更换轴承并复测", root_cause="轴承磨损"),
        current_user=admin,
    )
    db_session.refresh(ticket)

    assert ticket.status == ServiceTicketStatusEnum.CLOSED.value
    assert ticket.resolved_time is not None
    assert any(item.get("type") == "CLOSED_AT" for item in (ticket.timeline or []))


def test_cannot_assign_closed_ticket(db_session):
    admin, engineer, _, ticket = _seed(
        db_session, status=ServiceTicketStatusEnum.CLOSED.value
    )

    with pytest.raises(HTTPException) as exc:
        assign_service_ticket(
            db=db_session,
            ticket_id=ticket.id,
            assign_in=ServiceTicketAssign(assignee_id=engineer.id),
            current_user=admin,
        )
    assert exc.value.status_code == 400


def test_escalate_does_not_bypass_state_machine(db_session, monkeypatch):
    admin, _, project, ticket = _seed(db_session)
    monkeypatch.setattr(after_sales, "_send_after_sales_notification", lambda *args, **kwargs: None)

    result = after_sales.escalate_ticket(
        project_id=project.id,
        ticket_id=ticket.id,
        reason="客户加急",
        db=db_session,
        current_user=admin,
    )
    db_session.refresh(ticket)

    assert result["new_priority"] == "HIGH"
    assert ticket.status == ServiceTicketStatusEnum.PENDING.value
    assert ticket.urgency == "HIGH"
    assert any(item.get("type") == "ESCALATED" for item in (ticket.timeline or []))


def test_illegal_transition_still_blocked():
    ok, _ = validate_service_ticket_transition("PENDING", "CLOSED")
    assert ok is False
    ok, _ = validate_service_ticket_transition("ASSIGNED", "RESOLVED")
    assert ok is False
    ok, _ = validate_service_ticket_transition("PENDING", "ASSIGNED")
    assert ok is True
