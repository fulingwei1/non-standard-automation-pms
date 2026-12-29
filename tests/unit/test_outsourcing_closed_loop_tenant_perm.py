# -*- coding: utf-8 -*-
"""外协闭环：多租户隔离与 API 权限。"""

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.common.pagination import get_pagination_params
from app.core.auth import create_access_token
from app.core.config import settings
from app.core.security import get_password_hash
from app.models.outsourcing import OutsourcingOrder
from app.models.project.core import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.outsourcing_closed_loop import IssueCreate, IssueItemCreate
from app.services.outsourcing_closed_loop.issue_service import IssueService

pytestmark = pytest.mark.unit

ISSUES_URL = f"{settings.API_V1_PREFIX}/outsourcing-closed-loop/issues"


def _uid(prefix):
    return f"{prefix}{uuid.uuid4().hex[:8].upper()}"


def _pagination():
    return get_pagination_params(page=1, page_size=20)


def _make_tenant(db_session, suffix):
    tenant = Tenant(
        tenant_code=f"cl_{suffix}",
        tenant_name=f"闭环租户 {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)
    return tenant


def _service_user(user_id, tenant_id):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=False)


def _seed_order(db_session, tenant_id):
    vendor = Vendor(
        tenant_id=tenant_id,
        supplier_code=_uid("TV"),
        supplier_name="租户外协商",
        vendor_type="OUTSOURCING",
        status="ACTIVE",
    )
    project = Project(
        tenant_id=tenant_id,
        project_code=_uid("TP"),
        project_name="租户闭环项目",
    )
    db_session.add_all([vendor, project])
    db_session.flush()
    order = OutsourcingOrder(
        tenant_id=tenant_id,
        order_no=_uid("TO"),
        vendor_id=vendor.id,
        project_id=project.id,
        order_type="MACHINING",
        order_title="租户外协订单",
        order_date=date.today(),
        total_amount=Decimal("100.00"),
        status="APPROVED",
    )
    db_session.add(order)
    db_session.commit()
    return order


def _issue_payload(order):
    return IssueCreate(
        order_id=order.id,
        project_id=order.project_id,
        vendor_id=order.vendor_id,
        process_type="MACHINING",
        items=[IssueItemCreate(material_code="MAT-T", material_name="租户件", quantity=Decimal("2"))],
    )


def _create_db_user(db_session, *, username, tenant_id, is_superuser=False):
    user = User(
        tenant_id=tenant_id,
        username=username,
        password_hash=get_password_hash("test123456"),
        real_name=username,
        is_active=True,
        is_superuser=is_superuser,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_header(user):
    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def test_issue_hidden_from_other_tenant_user(db_session):
    tenant_a = _make_tenant(db_session, uuid.uuid4().hex[:8])
    tenant_b = _make_tenant(db_session, uuid.uuid4().hex[:8])
    user_a = _service_user(11, tenant_a.id)
    user_b = _service_user(22, tenant_b.id)
    order_a = _seed_order(db_session, tenant_a.id)
    order_b = _seed_order(db_session, tenant_b.id)
    service = IssueService(db_session)

    issue_a = service.create_issue(_issue_payload(order_a), user_a)
    issue_b = service.create_issue(_issue_payload(order_b), user_b)

    visible_a = service.list_issues(user_a, _pagination())
    visible_b = service.list_issues(user_b, _pagination())
    ids_a = {row.id for row in visible_a["items"]}
    ids_b = {row.id for row in visible_b["items"]}

    assert issue_a.id in ids_a
    assert issue_b.id not in ids_a
    assert issue_b.id in ids_b
    assert issue_a.id not in ids_b
    with pytest.raises(HTTPException) as exc_info:
        service.get_issue(issue_a.id, user_b)
    assert exc_info.value.status_code == 404


def test_list_issues_without_token_returns_401(client):
    response = client.get(ISSUES_URL)
    assert response.status_code == 401


def test_create_issue_without_token_returns_401(client):
    response = client.post(
        ISSUES_URL,
        json={
            "order_id": 1,
            "project_id": 1,
            "vendor_id": 1,
            "items": [{"quantity": "1"}],
        },
    )
    assert response.status_code == 401


def test_list_issues_without_permission_returns_403(client, db_session):
    tenant = _make_tenant(db_session, uuid.uuid4().hex[:8])
    user = _create_db_user(
        db_session,
        username=_uid("nopermr"),
        tenant_id=tenant.id,
        is_superuser=False,
    )
    response = client.get(ISSUES_URL, headers=_auth_header(user))
    assert response.status_code == 403


def test_create_issue_without_permission_returns_403(client, db_session):
    tenant = _make_tenant(db_session, uuid.uuid4().hex[:8])
    user = _create_db_user(
        db_session,
        username=_uid("nopermw"),
        tenant_id=tenant.id,
        is_superuser=False,
    )
    response = client.post(
        ISSUES_URL,
        json={
            "order_id": 1,
            "project_id": 1,
            "vendor_id": 1,
            "items": [{"quantity": "1"}],
        },
        headers=_auth_header(user),
    )
    assert response.status_code == 403
