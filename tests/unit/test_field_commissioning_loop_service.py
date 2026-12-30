# -*- coding: utf-8 -*-
"""F13 现场调试闭环服务层测试。"""

import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.ecn import Ecn
from app.models.field_commissioning import FieldTimeExpense
from app.models.project import Project, ProjectCost
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.schemas.field_commissioning import (
    ChecklistItemUpdate,
    ConfirmationCreate,
    IssueClose,
    IssueCreate,
    IssueEcnRequest,
    TaskCreate,
    TimeExpenseCreate,
)
from app.services.field_commissioning import (
    FieldConfirmationService,
    FieldExpenseService,
    FieldIssueService,
    FieldTaskService,
)


def _tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"fc_{suffix}",
        tenant_name=f"Field Tenant {suffix}",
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


@pytest.fixture
def tenants(db_session):
    suffix = uuid.uuid4().hex[:8]
    return _tenant(db_session, f"a{suffix}"), _tenant(db_session, f"b{suffix}")


@pytest.fixture
def project_a(db_session, tenants):
    tenant_a, _ = tenants
    return _project(db_session, tenant_a.id, f"PJ-FC-A-{uuid.uuid4().hex[:6]}")


class TestFieldCommissioningLoop:
    def test_task_checklist_issue_ecn_knowledge_flow(
        self, db_session, tenants, project_a
    ):
        tenant_a, tenant_b = tenants
        task_svc = FieldTaskService(db_session, tenant_a.id)
        issue_svc = FieldIssueService(db_session, tenant_a.id)

        task = task_svc.create_task(
            TaskCreate(
                customer_name="客户A",
                project_id=project_a.id,
                phase="SAT",
                address="客户现场A",
                labor_budget_hours=Decimal("16"),
                travel_budget_amount=Decimal("2000"),
            ),
            created_by=None,
        )
        assert task.task_no
        assert len(task.checklist_items) >= 3

        item = task.checklist_items[0]
        updated = task_svc.update_checklist_item(
            item.id,
            ChecklistItemUpdate(result_status="PASS", photo_urls="site://p1", signed_by="张工"),
            checked_by=None,
        )
        assert updated.result_status == "PASS"
        assert updated.is_signed is True

        issue = issue_svc.report_issue(
            task.id,
            IssueCreate(
                description="气缸行程不到位",
                category="MECHANICAL",
                severity="high",
                responsible_dept="设计部",
                machine_model="ICT-X",
                module_tag="气缸模组",
            ),
            reported_by="1",
        )
        assert issue.status == "open"

        issue, ecn = issue_svc.escalate_to_ecn(
            issue.id,
            IssueEcnRequest(ecn_type="DESIGN", change_reason="现场机械问题"),
            applicant=type("U", (), {"id": None, "username": "eng", "department": "ME"})(),
        )
        assert issue.ecn_id == ecn.id
        assert issue.ecn_no == ecn.ecn_no
        assert ecn.source_type == "FIELD_ISSUE"
        assert db_session.query(Ecn).filter(Ecn.id == ecn.id).first() is not None

        issue, knowledge = issue_svc.close_issue(
            issue.id,
            IssueClose(
                root_cause="行程开关偏移",
                solution="重新校准限位",
                deposit_knowledge=True,
            ),
            actor_id=None,
        )
        assert issue.status == "closed"
        assert knowledge is not None
        assert knowledge.machine_model == "ICT-X"

        rows, total = issue_svc.search_knowledge(keyword="气缸", machine_model="ICT")
        assert total >= 1
        assert rows[0].id == knowledge.id

        # 租户隔离：B 租户看不到 A 的知识
        other = FieldIssueService(db_session, tenant_b.id)
        _, total_b = other.search_knowledge(keyword="气缸")
        assert total_b == 0

    def test_expense_and_confirmation(self, db_session, tenants, project_a):
        tenant_a, _ = tenants
        task_svc = FieldTaskService(db_session, tenant_a.id)
        expense_svc = FieldExpenseService(db_session, tenant_a.id)
        confirm_svc = FieldConfirmationService(db_session, tenant_a.id)

        task = task_svc.create_task(
            TaskCreate(
                customer_name="客户B",
                project_id=project_a.id,
                phase="FAT",
                address="厂内调试区",
                labor_budget_hours=Decimal("8"),
                travel_budget_amount=Decimal("500"),
            ),
            created_by=None,
        )

        expense = expense_svc.create_expense(
            task.id,
            TimeExpenseCreate(
                expense_date=date.today(),
                labor_hours=Decimal("4"),
                travel_transport=Decimal("120"),
                travel_lodging=Decimal("200"),
            ),
            created_by=None,
        )
        assert expense.total_travel_amount == Decimal("320")
        assert expense.labor_cost_amount > 0
        assert (
            db_session.query(FieldTimeExpense)
            .filter(FieldTimeExpense.id == expense.id)
            .first()
            is not None
        )
        cost_count = (
            db_session.query(ProjectCost)
            .filter(
                ProjectCost.project_id == project_a.id,
                ProjectCost.source_module == "FIELD_COMMISSIONING",
            )
            .count()
        )
        # 若已终验可能切入期间费用，未终验应写入 project_costs
        assert cost_count >= 1 or expense.period_expense_routed

        budget = task_svc.budget_summary(task)
        assert budget["labor_hours_actual"] == 4.0
        assert budget["travel_amount_actual"] == 320.0

        confirmation = confirm_svc.submit_confirmation(
            task.id,
            ConfirmationCreate(
                signer_name="客户代表王五",
                signature_image="data:image/png;base64,abc",
                site_photo_urls="site://photo1",
                signed_at=datetime.now(),
            ),
            created_by=None,
        )
        assert len(confirmation.signature_digest) == 64
        assert confirmation.signer_name == "客户代表王五"
        db_session.refresh(task)
        assert task.status == "completed"

    def test_tenant_isolation_on_tasks(self, db_session, tenants, project_a):
        tenant_a, tenant_b = tenants
        svc_a = FieldTaskService(db_session, tenant_a.id)
        svc_b = FieldTaskService(db_session, tenant_b.id)
        task = svc_a.create_task(
            TaskCreate(
                customer_name="隔离测试",
                project_id=project_a.id,
                phase="FIELD",
                address="地址",
            ),
            created_by=None,
        )
        rows_b, total_b = svc_b.list_tasks()
        assert total_b == 0
        assert all(r.id != task.id for r in rows_b)
        with pytest.raises(ValueError):
            svc_b.get_task(task.id)
