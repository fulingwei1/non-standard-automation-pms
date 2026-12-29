# -*- coding: utf-8 -*-
"""F05: ECN 交期影响、责任归属、客户追加费用 VO 闭环。"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.ecn.core import Ecn
from app.models.ecn.linked_impact import EcnLinkedImpactAssessment
from app.models.project import Project
from app.models.sales.contracts import Contract
from app.modules.ecn.services.ecn_linked_impact_service import EcnLinkedImpactService
from app.modules.ecn.services.variation_order_service import VariationOrderService


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _seed_project(db_session, suffix: str) -> Project:
    project = Project(
        project_code=f"PJ-VO-{suffix}",
        project_name="VO闭环测试项目",
        stage="S5",
        status="ST04",
        health="H1",
        contract_amount=Decimal("100000.00"),
        budget_amount=Decimal("70000.00"),
        planned_end_date=date.today() + timedelta(days=30),
    )
    db_session.add(project)
    db_session.flush()
    return project


def _seed_ecn(db_session, project: Project, suffix: str) -> Ecn:
    ecn = Ecn(
        ecn_no=f"ECN-VO-{suffix}",
        ecn_title="客户改需求追加费用",
        project_id=project.id,
        status="APPROVED",
        source_type="CUSTOMER",
        cost_impact=Decimal("0"),
        schedule_impact_days=0,
    )
    db_session.add(ecn)
    db_session.commit()
    db_session.refresh(ecn)
    return ecn


def test_assess_includes_delivery_and_responsibility(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix)
    ecn = _seed_ecn(db_session, project, suffix)

    result = EcnLinkedImpactService(db_session).assess(
        ecn.id,
        user_id=test_admin.id,
        change_origin="CUSTOMER_REQUIREMENT",
        responsibility_party="CUSTOMER_REQUEST",
        rework_hours=10,
        schedule_impact_days=5,
        persist=True,
    )
    assert result["responsibility_party"] == "CUSTOMER_REQUEST"
    assert result["schedule"]["schedule_impact_days"] == 5
    assert result["schedule"]["estimated_new_delivery_date"] is not None
    assert result["schedule"]["contract_delay_warning"] in (True, False)
    assert result["cost"]["rework_cost"] == 1500.0


def test_create_vo_and_customer_sign_writes_contract(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix)
    ecn = _seed_ecn(db_session, project, suffix)

    # 手动写入评估快照（成本增额 > 0，客户责任）
    assessment = EcnLinkedImpactAssessment(
        ecn_id=ecn.id,
        project_id=project.id,
        change_origin="CUSTOMER_REQUIREMENT",
        responsibility_party="CUSTOMER_REQUEST",
        claimable_to_customer=True,
        added_material_cost=Decimal("3000.00"),
        deducted_material_cost=Decimal("0"),
        rework_cost=Decimal("1500.00"),
        obsolete_cost=Decimal("500.00"),
        net_cost_change=Decimal("5000.00"),
        schedule_impact_days=7,
        critical_path_affected=True,
        status="ASSESSED",
        full_report={
            "schedule": {
                "estimated_new_delivery_date": (date.today() + timedelta(days=37)).isoformat(),
                "contract_delay_warning": True,
                "critical_path_days": 7,
            }
        },
    )
    db_session.add(assessment)
    db_session.flush()

    from app.models.project.customer import Customer

    customer = Customer(
        customer_code=f"CUST-VO-{suffix}",
        customer_name="VO测试客户",
    )
    db_session.add(customer)
    db_session.flush()
    contract = Contract(
        contract_code=f"CT-VO-{suffix}",
        contract_name="VO测试合同",
        contract_type="sales",
        customer_id=customer.id,
        project_id=project.id,
        total_amount=Decimal("100000.00"),
        status="SIGNED",
    )
    db_session.add(contract)
    db_session.commit()

    svc = VariationOrderService(db_session)
    vo = svc.create_vo_from_assessment(ecn.id, user_id=test_admin.id)
    assert vo["status"] == "DRAFT"
    assert vo["suggested_vo_amount"] == 5000.0
    assert vo["responsibility"] == "CUSTOMER_REQUEST"
    assert vo["schedule_delay_days"] == 7

    vo = svc.transition_vo(vo["id"], to_status="INTERNAL_REVIEW", user_id=test_admin.id)
    assert vo["status"] == "INTERNAL_REVIEW"
    vo = svc.transition_vo(vo["id"], to_status="PENDING_CUSTOMER", user_id=test_admin.id)
    assert vo["status"] == "PENDING_CUSTOMER"
    vo = svc.transition_vo(vo["id"], to_status="CUSTOMER_SIGNED", user_id=test_admin.id)
    assert vo["status"] == "CUSTOMER_SIGNED"
    assert vo["contract_amount_after"] == 105000.0
    assert vo["margin_baseline_after"] is not None

    db_session.refresh(project)
    assert float(project.contract_amount) == 105000.0

    logs = svc.list_audit_logs(vo["id"])
    assert len(logs) >= 4
    assert logs[0]["action"] == "CREATE"
    assert any(l["to_status"] == "CUSTOMER_SIGNED" for l in logs)


def test_vo_rejects_non_customer_responsibility(db_session, test_admin):
    suffix = _suffix()
    project = _seed_project(db_session, suffix)
    ecn = _seed_ecn(db_session, project, suffix)
    db_session.add(
        EcnLinkedImpactAssessment(
            ecn_id=ecn.id,
            project_id=project.id,
            change_origin="DESIGN_OPTIMIZATION",
            responsibility_party="DESIGN_ERROR",
            claimable_to_customer=False,
            net_cost_change=Decimal("8000.00"),
            added_material_cost=Decimal("8000.00"),
            status="ASSESSED",
        )
    )
    db_session.commit()

    with pytest.raises(ValueError, match="客户原因"):
        VariationOrderService(db_session).create_vo_from_assessment(
            ecn.id, user_id=test_admin.id
        )
