# -*- coding: utf-8 -*-
"""F13 代码审查跟进修复回归测试。"""

import os
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.projects.gate_checks.gate_s8_s9 import check_gate_s8_to_s9
from app.models.acceptance import AcceptanceOrder
from app.models.field_commissioning import FieldTask
from app.models.hourly_rate import HourlyRateConfig
from app.models.project import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.core.config import settings
from app.schemas.field_commissioning import (
    ConfirmationCreate,
    TaskCreate,
    TaskUpdate,
    TimeExpenseCreate,
)
from app.services.acceptance_signed_evidence import has_valid_customer_signed_evidence
from app.services.field_commissioning import (
    FieldConfirmationService,
    FieldExpenseService,
    FieldTaskService,
)


def _tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"fcfix_{suffix}",
        tenant_name=f"Field Fix Tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _project(db, tenant_id: int, code: str) -> Project:
    project = Project(
        tenant_id=tenant_id,
        project_code=code,
        project_name=f"Project {code}",
        stage="S8",
        status="ST20",
        health="H1",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _user(db, username: str) -> User:
    user = User(
        username=username,
        password_hash="x",
        is_active=True,
        employee_id=None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def tenants(db_session):
    suffix = uuid.uuid4().hex[:8]
    return _tenant(db_session, f"a{suffix}"), _tenant(db_session, f"b{suffix}")


class TestCrossTenantTaskNo:
    def test_two_tenants_can_share_same_task_no(self, db_session, tenants):
        tenant_a, tenant_b = tenants
        project_a = _project(db_session, tenant_a.id, f"PJ-A-{uuid.uuid4().hex[:6]}")
        project_b = _project(db_session, tenant_b.id, f"PJ-B-{uuid.uuid4().hex[:6]}")

        svc_a = FieldTaskService(db_session, tenant_a.id)
        svc_b = FieldTaskService(db_session, tenant_b.id)
        # 绑定各自项目，避免跨租户项目外键语义干扰
        task_a = svc_a.create_task(
            TaskCreate(
                customer_name="客户A",
                project_id=project_a.id,
                phase="SAT",
                address="A现场",
            ),
            created_by=None,
        )
        task_b = svc_b.create_task(
            TaskCreate(
                customer_name="客户B",
                project_id=project_b.id,
                phase="SAT",
                address="B现场",
            ),
            created_by=None,
        )
        assert task_a.task_no == task_b.task_no
        assert task_a.tenant_id != task_b.tenant_id
        # 复合唯一约束下可并存
        rows = (
            db_session.query(FieldTask)
            .filter(FieldTask.task_no == task_a.task_no)
            .all()
        )
        assert len(rows) == 2


class TestConfirmationEvidenceLinkage:
    def test_confirmation_writes_signed_evidence_and_unblocks_s8_s9(
        self, db_session, tenants
    ):
        tenant_a, _ = tenants
        project = _project(db_session, tenant_a.id, f"PJ-EV-{uuid.uuid4().hex[:6]}")
        order = AcceptanceOrder(
            tenant_id=tenant_a.id,
            order_no=f"AO-FC-{uuid.uuid4().hex[:8]}",
            project_id=project.id,
            acceptance_type="FINAL",
            status="COMPLETED",
            overall_result="PASSED",
            pending_signed_document=True,
            is_officially_completed=False,
        )
        db_session.add(order)
        db_session.commit()
        db_session.refresh(order)

        task_svc = FieldTaskService(db_session, tenant_a.id)
        task = task_svc.create_task(
            TaskCreate(
                customer_name="终验客户",
                project_id=project.id,
                phase="SAT",
                address="客户现场",
            ),
            created_by=None,
        )
        confirm_svc = FieldConfirmationService(db_session, tenant_a.id)
        confirmation = confirm_svc.submit_confirmation(
            task.id,
            ConfirmationCreate(
                signer_name="客户李四",
                signature_image="data:image/png;base64,abc123",
                signed_at=datetime.now(),
                link_acceptance_order_id=order.id,
            ),
            created_by=None,
        )
        assert confirmation.linked_to_final_check is True

        db_session.refresh(order)
        assert order.customer_signed_file_path
        assert os.path.exists(
            os.path.join(settings.UPLOAD_DIR, order.customer_signed_file_path)
        )
        assert order.evidence_type == "OTHER"
        assert order.seal_type == "AUTHORIZED_SIGNATURE"
        assert order.customer_signed_at is not None
        assert order.pending_signed_document is False
        assert has_valid_customer_signed_evidence(order) is True
        assert order.is_officially_completed is True

        ok, missing = check_gate_s8_to_s9(db_session, project)
        assert not any("签署证据" in m for m in missing)


class TestFieldTaskStateMachine:
    def test_illegal_status_jump_rejected(self, db_session, tenants):
        tenant_a, _ = tenants
        project = _project(db_session, tenant_a.id, f"PJ-SM-{uuid.uuid4().hex[:6]}")
        svc = FieldTaskService(db_session, tenant_a.id)
        task = svc.create_task(
            TaskCreate(
                customer_name="状态机",
                project_id=project.id,
                phase="FIELD",
                address="地址",
            ),
            created_by=None,
        )
        # pending → cancelled 合法
        updated = svc.update_task(task.id, TaskUpdate(status="cancelled"))
        assert updated.status == "cancelled"

        # cancelled → completed 非法
        with pytest.raises(ValueError):
            svc.update_task(task.id, TaskUpdate(status="completed"))

        db_session.refresh(task)
        assert task.status == "cancelled"

    def test_progress_100_does_not_override_explicit_cancel(self, db_session, tenants):
        tenant_a, _ = tenants
        project = _project(db_session, tenant_a.id, f"PJ-SM2-{uuid.uuid4().hex[:6]}")
        svc = FieldTaskService(db_session, tenant_a.id)
        task = svc.create_task(
            TaskCreate(
                customer_name="取消优先",
                project_id=project.id,
                phase="FIELD",
                address="地址",
            ),
            created_by=None,
        )
        # 未显式传 status 时，progress=100 经状态机推进到 completed
        svc.update_task(task.id, TaskUpdate(progress=100))
        db_session.refresh(task)
        assert task.status == "completed"

        # 显式取消时不被 progress=100 覆盖为 completed
        task2 = svc.create_task(
            TaskCreate(
                customer_name="显式取消",
                project_id=project.id,
                phase="FIELD",
                address="地址2",
            ),
            created_by=None,
        )
        updated = svc.update_task(
            task2.id, TaskUpdate(status="cancelled", progress=100)
        )
        assert updated.status == "cancelled"

    def test_schema_rejects_unknown_status(self):
        with pytest.raises(ValidationError):
            TaskUpdate(status="done")


class TestExpenseValidationAndRateByDate:
    def test_negative_amounts_rejected_by_schema(self):
        with pytest.raises(ValidationError):
            TimeExpenseCreate(
                expense_date=date.today(),
                labor_hours=Decimal("-1"),
            )
        with pytest.raises(ValidationError):
            TimeExpenseCreate(
                expense_date=date.today(),
                travel_transport=Decimal("-10"),
            )

    def test_service_rejects_negative_even_if_bypassing_schema(
        self, db_session, tenants
    ):
        tenant_a, _ = tenants
        project = _project(db_session, tenant_a.id, f"PJ-EX-{uuid.uuid4().hex[:6]}")
        task = FieldTaskService(db_session, tenant_a.id).create_task(
            TaskCreate(
                customer_name="费用",
                project_id=project.id,
                phase="SAT",
                address="地址",
            ),
            created_by=None,
        )
        expense_svc = FieldExpenseService(db_session, tenant_a.id)
        # 构造绕过 pydantic 的对象
        bad = TimeExpenseCreate.model_construct(
            expense_date=date.today(),
            labor_hours=Decimal("-4"),
            travel_transport=Decimal("100"),
            travel_lodging=Decimal("0"),
            travel_allowance=Decimal("0"),
            travel_other=Decimal("0"),
            remark=None,
        )
        with pytest.raises(ValueError, match="不能为负数"):
            expense_svc.create_expense(task.id, bad, created_by=None)

    def test_hourly_rate_uses_expense_date(self, db_session, tenants):
        tenant_a, _ = tenants
        project = _project(db_session, tenant_a.id, f"PJ-RT-{uuid.uuid4().hex[:6]}")
        user = _user(db_session, f"rate_user_{uuid.uuid4().hex[:6]}")
        user.tenant_id = tenant_a.id
        db_session.commit()

        past_day = date.today() - timedelta(days=10)
        # 历史日时薪 200；今天起 300（与用户同租户，才能命中 HourlyRateService 主体范围）
        db_session.add(
            HourlyRateConfig(
                tenant_id=tenant_a.id,
                config_type="USER",
                user_id=user.id,
                hourly_rate=Decimal("200"),
                effective_date=past_day - timedelta(days=5),
                expiry_date=past_day + timedelta(days=1),
                is_active=True,
            )
        )
        db_session.add(
            HourlyRateConfig(
                tenant_id=tenant_a.id,
                config_type="USER",
                user_id=user.id,
                hourly_rate=Decimal("300"),
                effective_date=date.today() - timedelta(days=1),
                is_active=True,
            )
        )
        db_session.commit()

        task = FieldTaskService(db_session, tenant_a.id).create_task(
            TaskCreate(
                customer_name="时薪按日",
                project_id=project.id,
                phase="SAT",
                address="地址",
            ),
            created_by=user.id,
        )
        expense = FieldExpenseService(db_session, tenant_a.id).create_expense(
            task.id,
            TimeExpenseCreate(
                expense_date=past_day,
                labor_hours=Decimal("2"),
            ),
            created_by=user.id,
        )
        assert expense.labor_cost_amount == Decimal("400.00")

        # 若误用 today，会变成 600
        with patch(
            "app.services.field_commissioning.expense_service.date"
        ) as mock_date:
            mock_date.today.return_value = date.today()
            # 直接验证 _hourly_rate 传了 expense_date
            rate = FieldExpenseService(db_session, tenant_a.id)._hourly_rate(
                user.id, work_date=past_day
            )
            assert rate == Decimal("200")
