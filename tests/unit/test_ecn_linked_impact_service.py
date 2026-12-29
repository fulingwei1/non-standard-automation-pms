# -*- coding: utf-8 -*-
"""ECN 成本/交期/呆滞料联动影响评估 — 单元测试"""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest

from app.modules.ecn.services.linked_impact_calc import (
    DISPOSITION_CUSTOMER,
    DISPOSITION_RETURN,
    DISPOSITION_SCRAP,
    DISPOSITION_TRANSFER,
    calculate_margin_impact_pct,
    calculate_material_cost_deltas,
    evaluate_escalation,
    suggest_disposition,
)
from app.services.ecn.ecn_linked_impact_service import EcnLinkedImpactService


class TestLinkedImpactPureCalc:
    def test_cost_deltas_add_delete_replace_modify(self):
        materials = [
            SimpleNamespace(
                change_type="ADD", material_id=1, new_quantity=2, old_quantity=0, cost_impact=0
            ),
            SimpleNamespace(
                change_type="DELETE", material_id=2, new_quantity=0, old_quantity=3, cost_impact=0
            ),
            SimpleNamespace(
                change_type="REPLACE", material_id=3, new_quantity=1, old_quantity=1, cost_impact=0
            ),
            SimpleNamespace(
                change_type="MODIFY", material_id=4, new_quantity=5, old_quantity=2, cost_impact=0
            ),
        ]
        prices = {
            1: Decimal("100"),
            2: Decimal("50"),
            3: Decimal("200"),
            4: Decimal("10"),
        }
        result = calculate_material_cost_deltas(materials, prices)
        assert result["added"] == Decimal("100") * 2 + Decimal("200") * 1 + Decimal("10") * 3
        assert result["deducted"] == Decimal("50") * 3 + Decimal("200") * 1

    def test_margin_impact_pct(self):
        pct = calculate_margin_impact_pct(
            Decimal("10000"), Decimal("100000"), Decimal("0")
        )
        assert pct == Decimal("-10.0000")

    def test_suggest_disposition_priority(self):
        assert (
            suggest_disposition(
                claimable_to_customer=True,
                in_transit_qty=Decimal("1"),
                ordered_qty=Decimal("0"),
                is_standard_part=False,
            )
            == DISPOSITION_CUSTOMER
        )
        assert (
            suggest_disposition(
                claimable_to_customer=False,
                in_transit_qty=Decimal("1"),
                ordered_qty=Decimal("0"),
                is_standard_part=False,
            )
            == DISPOSITION_RETURN
        )
        assert (
            suggest_disposition(
                claimable_to_customer=False,
                in_transit_qty=Decimal("0"),
                ordered_qty=Decimal("0"),
                is_standard_part=True,
            )
            == DISPOSITION_TRANSFER
        )
        assert (
            suggest_disposition(
                claimable_to_customer=False,
                in_transit_qty=Decimal("0"),
                ordered_qty=Decimal("0"),
                is_standard_part=False,
            )
            == DISPOSITION_SCRAP
        )

    def test_evaluate_escalation_cost_and_schedule(self):
        need, reasons = evaluate_escalation(
            net_cost_change=Decimal("15000"),
            schedule_impact_days=10,
            cost_threshold=Decimal("10000"),
            schedule_threshold_days=7,
            claimable_to_customer=True,
            has_signed_visa=False,
        )
        assert need is True
        assert len(reasons) == 3

    def test_evaluate_escalation_no_trigger(self):
        need, reasons = evaluate_escalation(
            net_cost_change=Decimal("100"),
            schedule_impact_days=1,
            cost_threshold=Decimal("10000"),
            schedule_threshold_days=7,
            claimable_to_customer=False,
            has_signed_visa=False,
        )
        assert need is False
        assert reasons == []


class TestEcnLinkedImpactServiceAssess:
    @pytest.fixture
    def db(self):
        return MagicMock()

    @pytest.fixture
    def service(self, db):
        return EcnLinkedImpactService(db)

    def test_get_ecn_missing_raises(self, service, db):
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="不存在"):
            service._get_ecn(999)

    def test_assess_calculates_and_persists(self, service, db):
        ecn = SimpleNamespace(
            id=1,
            project_id=10,
            source_type="CUSTOMER",
            schedule_impact_days=5,
            cost_impact=0,
            status="DRAFT",
        )
        project = SimpleNamespace(contract_amount=Decimal("200000"), budget_amount=Decimal("180000"))
        affected = SimpleNamespace(
            id=1,
            material_id=101,
            material_code="M001",
            material_name="轴承",
            change_type="ADD",
            old_quantity=0,
            new_quantity=2,
            cost_impact=0,
            is_obsolete_risk=False,
            obsolete_quantity=None,
            obsolete_cost=None,
            obsolete_risk_level=None,
            obsolete_analysis=None,
        )
        material = SimpleNamespace(
            id=101,
            last_price=Decimal("500"),
            standard_price=Decimal("400"),
            material_code="M001",
            material_name="轴承",
            current_stock=0,
            is_standard=False,
            material_type="CUSTOM",
        )

        def query_side_effect(model):
            q = MagicMock()
            name = getattr(model, "__name__", str(model))
            if name == "Ecn":
                q.filter.return_value.first.return_value = ecn
            elif name == "Project":
                q.filter.return_value.first.return_value = project
            elif name == "EcnAffectedMaterial":
                q.filter.return_value.all.return_value = [affected]
            elif name == "Material":
                q.filter.return_value.all.return_value = [material]
                q.filter.return_value.first.return_value = material
            elif name == "EcnCustomerVisa":
                q.filter.return_value.first.return_value = None
                q.filter.return_value.order_by.return_value.all.return_value = []
            elif name == "EcnLinkedImpactAssessment":
                row = MagicMock()
                row.id = 88
                q.filter.return_value.order_by.return_value.first.return_value = row
            else:
                q.filter.return_value.first.return_value = None
                q.filter.return_value.all.return_value = []
            return q

        db.query.side_effect = query_side_effect
        db.get_bind.return_value = Mock()

        with patch(
            "app.services.ecn.ecn_linked_impact_service.EcnLinkedImpactAssessment"
        ) as AssessmentCls, patch(
            "app.services.ecn.ecn_linked_impact_service.build_obsolete_items",
            return_value=([], Decimal("0")),
        ), patch(
            "app.services.ecn.ecn_linked_impact_service.build_milestone_impacts",
            return_value=([], False),
        ), patch(
            "app.services.ecn.ecn_linked_impact_service.visa_ops.has_signed_visa",
            return_value=False,
        ), patch(
            "app.services.ecn.ecn_linked_impact_service._ensure_tables",
        ):
            instance = MagicMock()
            instance.id = 88
            AssessmentCls.return_value = instance

            result = service.assess(
                1,
                user_id=7,
                change_origin="CUSTOMER_REQUIREMENT",
                rework_hours=10,
                rework_hourly_rate=150,
                schedule_impact_days=3,
                cost_threshold=50000,
                schedule_threshold_days=7,
                persist=True,
            )

        assert result["ecn_id"] == 1
        assert result["assessment_id"] == 88
        assert result["cost"]["added_material_cost"] == 1000.0
        assert result["cost"]["rework_cost"] == 1500.0
        assert result["cost"]["net_cost_change"] == 2500.0
        assert result["claimable_to_customer"] is True
        # 可追款但尚未签证 → 仍标记升级审批（成本未超阈值）
        assert result["requires_escalation"] is True
        assert any("签证" in r for r in result["escalation_reasons"])
        db.add.assert_called()
        db.commit.assert_called()

    def test_assess_requires_escalation_when_over_threshold(self, service, db):
        ecn = SimpleNamespace(
            id=2,
            project_id=None,
            source_type="INTERNAL",
            schedule_impact_days=0,
            cost_impact=0,
            status="DRAFT",
        )
        affected = SimpleNamespace(
            id=1,
            material_id=1,
            material_code="X",
            material_name="Y",
            change_type="ADD",
            old_quantity=0,
            new_quantity=1,
            cost_impact=Decimal("20000"),
            is_obsolete_risk=False,
            obsolete_quantity=None,
            obsolete_cost=None,
            obsolete_risk_level=None,
            obsolete_analysis=None,
        )

        def query_side_effect(model):
            q = MagicMock()
            name = getattr(model, "__name__", str(model))
            if name == "Ecn":
                q.filter.return_value.first.return_value = ecn
            elif name == "EcnAffectedMaterial":
                q.filter.return_value.all.return_value = [affected]
            elif name == "Material":
                q.filter.return_value.all.return_value = []
            else:
                q.filter.return_value.first.return_value = None
                q.filter.return_value.all.return_value = []
            return q

        db.query.side_effect = query_side_effect

        with patch(
            "app.services.ecn.ecn_linked_impact_service.build_obsolete_items",
            return_value=([], Decimal("0")),
        ), patch(
            "app.services.ecn.ecn_linked_impact_service.build_milestone_impacts",
            return_value=([], False),
        ), patch(
            "app.services.ecn.ecn_linked_impact_service.visa_ops.has_signed_visa",
            return_value=False,
        ), patch(
            "app.services.ecn.ecn_linked_impact_service._ensure_tables",
        ):
            result = service.assess(2, persist=False, cost_threshold=10000)

        assert result["requires_escalation"] is True
        assert result["status"] == "ESCALATED"
        assert any("净成本" in r for r in result["escalation_reasons"])

    def test_sync_milestones_rejects_unapproved(self, service, db):
        ecn = SimpleNamespace(id=1, status="DRAFT", project_id=1)
        db.query.return_value.filter.return_value.first.return_value = ecn
        with patch("app.services.ecn.ecn_linked_impact_service._ensure_tables"):
            with pytest.raises(ValueError, match="审批通过"):
                service.sync_milestones(1)

    def test_sync_milestones_updates_dates(self, service, db):
        ecn = SimpleNamespace(id=1, status="APPROVED", project_id=9)
        future = date.today() + timedelta(days=10)
        assessment = SimpleNamespace(
            id=3,
            affected_milestones=[
                {
                    "milestone_id": 55,
                    "new_date": (future + timedelta(days=5)).isoformat(),
                    "milestone_name": "FAT",
                }
            ],
            milestones_synced=False,
            milestone_sync_detail=None,
            status="ASSESSED",
        )
        milestone = SimpleNamespace(
            id=55, planned_date=future, milestone_name="FAT", project_id=9
        )

        def query_side_effect(model):
            q = MagicMock()
            name = getattr(model, "__name__", str(model))
            if name == "Ecn":
                q.filter.return_value.first.return_value = ecn
            elif name == "EcnLinkedImpactAssessment":
                q.filter.return_value.order_by.return_value.first.return_value = assessment
                q.filter.return_value.filter.return_value.order_by.return_value.first.return_value = (
                    assessment
                )
            elif name == "ProjectMilestone":
                q.filter.return_value.first.return_value = milestone
            else:
                q.filter.return_value.first.return_value = None
            return q

        db.query.side_effect = query_side_effect
        with patch("app.services.ecn.ecn_linked_impact_service._ensure_tables"):
            result = service.sync_milestones(1, user_id=1, apply=True)

        assert result["updated_count"] == 1
        assert assessment.milestones_synced is True
        assert assessment.status == "SYNCED"
        db.commit.assert_called()


class TestTenantIsolationHook:
    """多租户：模型含 tenant_id，依赖框架自动过滤；此处确认评估表字段存在。"""

    def test_assessment_model_has_tenant_id(self):
        from app.models.ecn.linked_impact import EcnCustomerVisa, EcnLinkedImpactAssessment

        assert hasattr(EcnLinkedImpactAssessment, "tenant_id")
        assert hasattr(EcnCustomerVisa, "tenant_id")
        assert EcnLinkedImpactAssessment.__tablename__ == "ecn_linked_impact_assessments"
        assert EcnCustomerVisa.__tablename__ == "ecn_customer_visas"
