# -*- coding: utf-8 -*-
"""销售费用合规审查单元测试。"""

import uuid
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException

from app.core.middleware.tenant_middleware import (
    set_current_tenant_id,
    set_current_user_is_superuser,
)
from app.models.project import Customer, Project
from app.models.sales_expense_compliance import SalesExpenseAuditLog
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.services.sales_expense_compliance import SalesExpenseComplianceService
from app.services.sales_expense_compliance.constants import (
    RULE_DUPLICATE_INVOICE,
    RULE_ENTERTAIN_PER_PERSON,
    RULE_INTERMEDIARY_EVIDENCE,
)
from app.services.sales_expense_compliance.redline_engine import RedlineEngine


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _make_tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"sec_{suffix}",
        tenant_name=f"sec tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _make_user(db, tenant_id: int, username: str) -> User:
    user = User(
        username=username,
        email=f"{username}@example.com",
        password_hash="x",
        real_name=username,
        is_active=True,
        is_superuser=False,
        tenant_id=tenant_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_customer(db, tenant_id: int, suffix: str) -> Customer:
    customer = Customer(
        tenant_id=tenant_id,
        customer_code=f"C{suffix}",
        customer_name=f"客户{suffix}",
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


def _make_project(db, tenant_id: int, customer: Customer, suffix: str) -> Project:
    project = Project(
        tenant_id=tenant_id,
        project_code=f"PJ{suffix}",
        project_name=f"项目{suffix}",
        customer_id=customer.id,
        customer_name=customer.customer_name,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@pytest.fixture
def two_tenants(db):
    suffix = uuid.uuid4().hex[:8]
    return _make_tenant(db, f"a{suffix}"), _make_tenant(db, f"b{suffix}")


@pytest.fixture
def ctx(db, two_tenants):
    tenant_a, tenant_b = two_tenants
    suffix = uuid.uuid4().hex[:6]
    user_a = _make_user(db, tenant_a.id, f"ua_{suffix}")
    user_b = _make_user(db, tenant_b.id, f"ub_{suffix}")
    approver_a = _make_user(db, tenant_a.id, f"ap_{suffix}")
    customer_a = _make_customer(db, tenant_a.id, suffix)
    project_a = _make_project(db, tenant_a.id, customer_a, suffix)
    customer_b = _make_customer(db, tenant_b.id, f"b{suffix}")
    return {
        "user_a": user_a,
        "user_b": user_b,
        "approver_a": approver_a,
        "customer_a": customer_a,
        "project_a": project_a,
        "customer_b": customer_b,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
    }


class TestProjectCustomerRequired:
    def test_create_requires_project_or_customer(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        with pytest.raises(HTTPException) as exc:
            svc.create_claim(
                {
                    "expense_type": "TRAVEL",
                    "expense_date": date.today(),
                    "amount": Decimal("100.00"),
                    "has_travel_itinerary": True,
                    "has_travel_approval": True,
                },
                ctx["user_a"],
            )
        assert exc.value.status_code == 422

    def test_create_with_project_ok(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "TRAVEL",
                "expense_date": date.today(),
                "amount": Decimal("1200.50"),
                "project_id": ctx["project_a"].id,
                "has_travel_itinerary": True,
                "has_travel_approval": True,
            },
            ctx["user_a"],
        )
        assert item.claim_no.startswith("SEC-")
        assert item.amount == Decimal("1200.50")
        assert item.tenant_id == ctx["user_a"].tenant_id
        assert item.project_id == ctx["project_a"].id


class TestEntertainmentPerPerson:
    def test_per_person_redline_requires_exception(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "ENTERTAINMENT",
                "expense_date": date.today(),
                "amount": Decimal("3000.00"),
                "attendee_count": 2,
                "customer_id": ctx["customer_a"].id,
            },
            ctx["user_a"],
        )
        # 人均 1500 > 500
        with pytest.raises(HTTPException) as exc:
            svc.submit_claim(item.id, {}, ctx["user_a"])
        assert exc.value.status_code == 400
        detail = exc.value.detail
        assert detail["message"]
        codes = [r["rule_code"] for r in detail["redlines"]]
        assert RULE_ENTERTAIN_PER_PERSON in codes

        escalated = svc.submit_claim(
            item.id, {"exception_reason": "客户重要高层接待"}, ctx["user_a"]
        )
        assert escalated.status == "ESCALATED"
        assert escalated.has_redline is True
        logs = (
            db.query(SalesExpenseAuditLog)
            .filter(SalesExpenseAuditLog.claim_id == item.id)
            .all()
        )
        assert any(log.action == "SUBMIT_ESCALATED" for log in logs)


class TestDuplicateInvoice:
    def test_duplicate_invoice_blocked(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        first = svc.create_claim(
            {
                "expense_type": "EXHIBITION",
                "expense_date": date.today(),
                "amount": Decimal("800.00"),
                "project_id": ctx["project_a"].id,
                "invoice_no": "INV-SEC-001",
            },
            ctx["user_a"],
        )
        svc.submit_claim(first.id, {}, ctx["user_a"])

        second = svc.create_claim(
            {
                "expense_type": "EXHIBITION",
                "expense_date": date.today(),
                "amount": Decimal("500.00"),
                "project_id": ctx["project_a"].id,
                "invoice_no": "INV-SEC-001",
            },
            ctx["user_a"],
        )
        with pytest.raises(HTTPException) as exc:
            svc.submit_claim(second.id, {}, ctx["user_a"])
        assert exc.value.status_code == 400
        codes = [r["rule_code"] for r in exc.value.detail["redlines"]]
        assert RULE_DUPLICATE_INVOICE in codes


class TestIntermediaryEvidence:
    def test_intermediary_requires_contract_and_delivery(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "INTERMEDIARY",
                "expense_date": date.today(),
                "amount": Decimal("50000.00"),
                "customer_id": ctx["customer_a"].id,
                "has_intermediary_contract": False,
                "has_service_delivery_evidence": False,
            },
            ctx["user_a"],
        )
        with pytest.raises(HTTPException) as exc:
            svc.submit_claim(item.id, {"exception_reason": "特例"}, ctx["user_a"])
        codes = [r["rule_code"] for r in exc.value.detail["redlines"]]
        assert RULE_INTERMEDIARY_EVIDENCE in codes

        item = svc.update_claim(
            item.id,
            {
                "has_intermediary_contract": True,
                "has_service_delivery_evidence": True,
            },
            ctx["user_a"],
        )
        submitted = svc.submit_claim(item.id, {}, ctx["user_a"])
        assert submitted.status == "SUBMITTED"


class TestDecimalPrecision:
    def test_amount_quantized_to_two_decimals(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "AFTERSALES_SUBSIDY",
                "expense_date": date.today(),
                "amount": Decimal("99.999"),
                "project_id": ctx["project_a"].id,
            },
            ctx["user_a"],
        )
        assert item.amount == Decimal("100.00")


class TestTenantIsolation:
    def test_cross_tenant_cannot_see_claim(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "TRAVEL",
                "expense_date": date.today(),
                "amount": Decimal("200.00"),
                "project_id": ctx["project_a"].id,
                "has_travel_itinerary": True,
                "has_travel_approval": True,
            },
            ctx["user_a"],
        )
        rows, total = svc.list_claims(ctx["user_b"])
        assert all(r.id != item.id for r in rows)
        with pytest.raises(HTTPException) as exc:
            svc.get_claim(item.id, ctx["user_b"])
        assert exc.value.status_code == 404

    def test_export_csv_tenant_scoped(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        svc.create_claim(
            {
                "expense_type": "TRAVEL",
                "expense_date": date.today(),
                "amount": Decimal("200.00"),
                "project_id": ctx["project_a"].id,
                "has_travel_itinerary": True,
                "has_travel_approval": True,
            },
            ctx["user_a"],
        )
        csv_a = svc.export_ipo_csv(ctx["user_a"])
        csv_b = svc.export_ipo_csv(ctx["user_b"])
        assert "SEC-" in csv_a
        assert "SEC-" not in csv_b.split("\n", 1)[-1] or csv_b.count("\n") <= 1


class TestApprovalAndSummary:
    def test_approval_writes_immutable_audit(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        item = svc.create_claim(
            {
                "expense_type": "TRAVEL",
                "expense_date": date.today(),
                "amount": Decimal("300.00"),
                "project_id": ctx["project_a"].id,
                "has_travel_itinerary": True,
                "has_travel_approval": True,
            },
            ctx["user_a"],
        )
        svc.submit_claim(item.id, {}, ctx["user_a"])
        approved = svc.approve_claim(
            item.id, {"approved": True, "approval_remark": "OK"}, ctx["approver_a"]
        )
        assert approved.status == "APPROVED"
        logs = (
            db.query(SalesExpenseAuditLog)
            .filter(SalesExpenseAuditLog.claim_id == item.id)
            .order_by(SalesExpenseAuditLog.id.asc())
            .all()
        )
        assert any(log.action == "APPROVE" for log in logs)
        # 审计日志数量只增不改
        count_before = len(logs)
        svc.get_claim(item.id, ctx["user_a"])
        count_after = (
            db.query(SalesExpenseAuditLog)
            .filter(SalesExpenseAuditLog.claim_id == item.id)
            .count()
        )
        assert count_after == count_before

    def test_summary_and_redline_engine_defaults(self, db, ctx):
        svc = SalesExpenseComplianceService(db)
        created = svc.ensure_default_rules(ctx["user_a"])
        assert created >= 1
        created_again = svc.ensure_default_rules(ctx["user_a"])
        assert created_again == 0

        engine = RedlineEngine(db, ctx["tenant_a"].id)
        hits = engine.evaluate(
            {
                "expense_type": "TRAVEL",
                "expense_date": date.today(),
                "amount": Decimal("100"),
                "project_id": None,
                "customer_id": None,
                "has_travel_itinerary": False,
                "has_travel_approval": False,
            }
        )
        codes = {h.rule_code for h in hits}
        assert "PROJECT_OR_CUSTOMER_REQUIRED" in codes
        assert "TRAVEL_MISSING_EVIDENCE" in codes

        summary = svc.summary(ctx["user_a"], group_by="project")
        assert "total_amount" in summary
        assert "alerts" in summary
