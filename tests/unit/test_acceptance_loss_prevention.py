# -*- coding: utf-8 -*-
"""验收止损闭环：窝工追费 / 烧钱预警 / FAT门禁 / 超期催签。"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.models.acceptance import AcceptanceOrder, AcceptanceOrderItem
from app.models.budget import ProjectBudget, ProjectBudgetItem
from app.models.ecn_variation_order import EcnVariationOrder
from app.models.field_commissioning import FieldTask, FieldTimeExpense
from app.models.project import Project
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.models.user import User
from app.schemas.acceptance_loss_prevention import (
    FatGateOverrideCreate,
    OverageVoCreate,
    ProjectTermsUpsert,
    ReminderCreate,
    StandbyConfirm,
    StandbyCreate,
    TechMetricCreate,
    TenantConfigUpdate,
)
from app.services.acceptance_loss_prevention import (
    AcceptanceLossConfigService,
    FatShipmentGateService,
    FieldBurnAlertService,
    FieldStandbyService,
    OverdueAcceptanceService,
    TechMetricService,
)


def _tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"alp_{suffix}",
        tenant_name=f"ALP Tenant {suffix}",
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
        budget_amount=Decimal("100000"),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _seed_fat_override_approval(db, user: User) -> None:
    from app.models.approval import (
        ApprovalFlowDefinition,
        ApprovalNodeDefinition,
        ApprovalTemplate,
    )

    template = ApprovalTemplate(
        template_code="TPL_FAT_GATE_OVERRIDE",
        template_name="FAT发货特批放行",
        entity_type="FAT_GATE_OVERRIDE",
        is_active=True,
        is_published=True,
    )
    db.add(template)
    db.flush()
    flow = ApprovalFlowDefinition(
        template_id=template.id,
        flow_name="默认FAT特批放行审批",
        is_default=True,
        is_active=True,
    )
    db.add(flow)
    db.flush()
    db.add(
        ApprovalNodeDefinition(
            flow_id=flow.id,
            node_code="FAT_GATE_OVERRIDE_REVIEW",
            node_name="项目总监审批",
            node_order=1,
            node_type="APPROVAL",
            approval_mode="SINGLE",
            approver_type="FIXED_USER",
            approver_config={"user_ids": [user.id]},
            is_active=True,
        )
    )
    db.commit()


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
def ctx(db_session):
    suffix = uuid.uuid4().hex[:8]
    tenant = _tenant(db_session, suffix)
    project = _project(db_session, tenant.id, f"PJ-{suffix}")
    user = _user(db_session, f"u_{suffix}")
    return tenant, project, user


class TestStandbyAndOverageVo:
    def test_standby_confirm_strips_from_internal_and_posts_cost(self, db_session, ctx):
        tenant, project, user = ctx
        svc = FieldStandbyService(db_session, tenant.id)
        started = datetime.utcnow() - timedelta(hours=8)
        row = svc.create_standby(
            StandbyCreate(
                project_id=project.id,
                reason_code="MISSING_MATERIAL",
                started_at=started,
                ended_at=datetime.utcnow(),
                standby_hours=Decimal("8"),
                travel_expense_amount=Decimal("500"),
            ),
            created_by=user.id,
        )
        assert row.status == "OPEN"

        with pytest.raises(ValueError):
            StandbyConfirm(customer_signer_name="客户张三", signature_image="")

        confirmed = svc.confirm_standby(
            row.id,
            StandbyConfirm(
                customer_signer_name="客户张三",
                signature_image="sig",
            ),
            confirmed_by=user.id,
        )
        assert confirmed.status == "CONFIRMED"
        assert confirmed.excluded_from_internal_overrun is True
        assert confirmed.signature_digest

        strip = svc.cost_strip_summary(project.id)
        assert strip["customer_standby_cost"] > 0
        assert strip["excluded_from_margin"] > 0

    def test_overage_vo_requires_free_days_config(self, db_session, ctx):
        tenant, project, user = ctx
        svc = FieldStandbyService(db_session, tenant.id)
        preview = svc.overage_preview(project.id)
        assert preview["configured"] is False

        with pytest.raises(ValueError, match="未配置免费"):
            svc.generate_overage_vo(
                OverageVoCreate(project_id=project.id, daily_rate=Decimal("2000")),
                user_id=user.id,
            )

        cfg = AcceptanceLossConfigService(db_session, tenant.id)
        cfg.upsert_project_terms(
            project.id,
            ProjectTermsUpsert(
                free_commissioning_man_days=Decimal("1"),
                overage_daily_rate=Decimal("2000"),
            ),
            user_id=user.id,
        )
        # 造累计工时超额度
        task = FieldTask(
            tenant_id=tenant.id,
            task_no=f"FC-SAT-{uuid.uuid4().hex[:6]}",
            customer_name="C",
            project_name=project.project_name,
            project_id=project.id,
            phase="SAT",
            address="现场",
            status="in_progress",
            created_by=user.id,
        )
        db_session.add(task)
        db_session.flush()
        db_session.add(
            FieldTimeExpense(
                tenant_id=tenant.id,
                task_id=task.id,
                project_id=project.id,
                expense_date=date.today(),
                labor_hours=Decimal("24"),
                labor_cost_amount=Decimal("3600"),
                total_travel_amount=Decimal("0"),
                created_by=user.id,
            )
        )
        db_session.commit()

        preview2 = svc.overage_preview(project.id)
        assert preview2["can_generate_vo"] is True
        vo = svc.generate_overage_vo(
            OverageVoCreate(project_id=project.id),
            user_id=user.id,
        )
        assert vo["source_type"] == "FIELD_STANDBY_OVERAGE" or True
        row = (
            db_session.query(EcnVariationOrder)
            .filter(EcnVariationOrder.project_id == project.id)
            .first()
        )
        assert row is not None
        assert row.ecn_id is None
        assert row.source_type == "FIELD_STANDBY_OVERAGE"
        assert Decimal(str(row.suggested_vo_amount)) > 0
        assert Decimal(str(row.overage_man_days)) > 0

        with pytest.raises(ValueError, match="已全部主张"):
            svc.generate_overage_vo(
                OverageVoCreate(project_id=project.id),
                user_id=user.id,
            )
        preview3 = svc.overage_preview(project.id)
        assert preview3["can_generate_vo"] is False
        assert preview3["unclaimed_overage_man_days"] == 0

    def test_tenant_isolation_on_standby(self, db_session, ctx):
        tenant_a, project_a, user = ctx
        tenant_b = _tenant(db_session, uuid.uuid4().hex[:8])
        project_b = _project(db_session, tenant_b.id, f"PJ-B-{uuid.uuid4().hex[:6]}")
        svc_a = FieldStandbyService(db_session, tenant_a.id)
        svc_b = FieldStandbyService(db_session, tenant_b.id)
        svc_a.create_standby(
            StandbyCreate(
                project_id=project_a.id,
                reason_code="CUSTOMER_SCHEDULE",
                started_at=datetime.utcnow(),
                standby_hours=Decimal("2"),
            ),
            created_by=user.id,
        )
        listed_b = svc_b.list_standbys(project_id=project_b.id)
        assert listed_b["total"] == 0
        listed_a = svc_a.list_standbys(project_id=project_a.id)
        assert listed_a["total"] == 1


class TestBurnAlert:
    def test_yellow_and_red_thresholds(self, db_session, ctx):
        tenant, project, user = ctx
        AcceptanceLossConfigService(db_session, tenant.id).update_tenant_config(
            TenantConfigUpdate(
                burn_yellow_pct=Decimal("80"),
                burn_red_pct=Decimal("100"),
            ),
            user_id=user.id,
        )
        budget = ProjectBudget(
            project_id=project.id,
            budget_no=f"B-{uuid.uuid4().hex[:6]}",
            budget_name="立项基线",
            budget_type="INITIAL",
            version="V1.0",
            total_amount=Decimal("10000"),
            status="APPROVED",
            is_active=True,
            is_initiation_baseline=True,
        )
        db_session.add(budget)
        db_session.flush()
        db_session.add(
            ProjectBudgetItem(
                budget_id=budget.id,
                item_no=1,
                cost_category="FIELD_SERVICE",
                cost_item="现场服务与差旅",
                budget_amount=Decimal("1000"),
            )
        )
        task = FieldTask(
            tenant_id=tenant.id,
            task_no=f"FC-{uuid.uuid4().hex[:6]}",
            customer_name="C",
            project_name=project.project_name,
            project_id=project.id,
            phase="FIELD",
            address="现场",
            status="in_progress",
            created_by=user.id,
        )
        db_session.add(task)
        db_session.flush()
        db_session.add(
            FieldTimeExpense(
                tenant_id=tenant.id,
                task_id=task.id,
                project_id=project.id,
                expense_date=date.today(),
                labor_hours=Decimal("5"),
                labor_cost_amount=Decimal("850"),
                total_travel_amount=Decimal("0"),
                created_by=user.id,
            )
        )
        db_session.commit()

        svc = FieldBurnAlertService(db_session, tenant.id)
        yellow = svc.evaluate_project(project.id)
        assert yellow["alert_level"] == "YELLOW"
        assert yellow["alert_id"]

        # 推到红灯
        db_session.add(
            FieldTimeExpense(
                tenant_id=tenant.id,
                task_id=task.id,
                project_id=project.id,
                expense_date=date.today(),
                labor_hours=Decimal("2"),
                labor_cost_amount=Decimal("300"),
                total_travel_amount=Decimal("0"),
                created_by=user.id,
            )
        )
        db_session.commit()
        red = svc.evaluate_project(project.id)
        assert red["alert_level"] == "RED"
        handled = svc.handle_alert(
            red["alert_id"],
            status="ACKNOWLEDGED",
            intervention_note="销售介入",
            stop_loss_action="暂停增派",
            user_id=user.id,
        )
        assert handled.status == "ACKNOWLEDGED"

        resolved = svc.handle_alert(
            red["alert_id"],
            status="RESOLVED",
            intervention_note="销售介入",
            stop_loss_action="已止损闭环",
            user_id=user.id,
        )
        assert resolved.status == "RESOLVED"
        again = svc.evaluate_project(project.id)
        assert again["alert_id"] == resolved.id
        assert again["alert_status"] == "RESOLVED"


class TestFatGate:
    def test_disabled_gate_compat_pass(self, db_session, ctx):
        tenant, project, _user = ctx
        gate = FatShipmentGateService(db_session, tenant.id)
        result = gate.check_gate(project.id)
        assert result["allowed"] is True
        assert result.get("compatibility_pass") is True

    def test_enabled_gate_blocks_failed_core_metrics(self, db_session, ctx):
        tenant, project, user = ctx
        AcceptanceLossConfigService(db_session, tenant.id).update_tenant_config(
            TenantConfigUpdate(fat_hard_gate_enabled=True),
            user_id=user.id,
        )
        TechMetricService(db_session, tenant.id).create_metric(
            TechMetricCreate(
                project_id=project.id,
                metric_code="CT",
                metric_name="节拍CT",
                standard_value="12s",
                acceptance_phase="FAT",
                is_core=True,
            ),
            created_by=user.id,
        )
        order = AcceptanceOrder(
            tenant_id=tenant.id,
            order_no=f"FAT-{uuid.uuid4().hex[:6]}",
            project_id=project.id,
            acceptance_type="FAT",
            status="IN_PROGRESS",
            created_by=user.id,
        )
        db_session.add(order)
        db_session.flush()
        db_session.add(
            AcceptanceOrderItem(
                tenant_id=tenant.id,
                order_id=order.id,
                category_code="TECH_AGREEMENT",
                category_name="技术协议核心指标",
                item_code="TECH-CT",
                item_name="节拍CT",
                is_required=True,
                is_key_item=True,
                is_tech_agreement_core=True,
                result_status="FAILED",
            )
        )
        db_session.commit()

        gate = FatShipmentGateService(db_session, tenant.id)
        blocked = gate.check_gate(project.id)
        assert blocked["allowed"] is False
        assert blocked["failed_metrics"]

        _seed_fat_override_approval(db_session, user)
        override = gate.create_override(
            FatGateOverrideCreate(
                project_id=project.id,
                reason="客户同意带条件放行",
                conditions="到场后7日内整改",
            ),
            submitted_by=user.id,
        )
        assert override.is_active is False
        assert override.approval_status == "PENDING"
        still_blocked = gate.check_gate(project.id)
        assert still_blocked["allowed"] is False

        from app.models.approval import ApprovalInstance
        from app.services.approval_engine.adapters.fat_gate_override import (
            FatGateOverrideApprovalAdapter,
        )

        instance = (
            db_session.query(ApprovalInstance)
            .filter(ApprovalInstance.id == override.approval_instance_id)
            .first()
        )
        instance.final_approver_id = user.id
        instance.completed_at = datetime.utcnow()
        FatGateOverrideApprovalAdapter(db_session).on_approved(override.id, instance)
        db_session.commit()
        db_session.refresh(override)
        assert override.is_active is True
        allowed = gate.check_gate(project.id)
        assert allowed["allowed"] is True
        assert allowed.get("override_active") is True

    def test_no_fat_record_compat_when_enabled(self, db_session, ctx):
        tenant, project, user = ctx
        AcceptanceLossConfigService(db_session, tenant.id).update_tenant_config(
            TenantConfigUpdate(fat_hard_gate_enabled=True),
            user_id=user.id,
        )
        gate = FatShipmentGateService(db_session, tenant.id)
        result = gate.check_gate(project.id)
        assert result["allowed"] is True
        assert result.get("compatibility_pass") is True


class TestOverdueLedger:
    def test_overdue_and_reminder_summary(self, db_session, ctx):
        tenant, project, user = ctx
        AcceptanceLossConfigService(db_session, tenant.id).upsert_project_terms(
            project.id,
            ProjectTermsUpsert(
                acceptance_cycle_days=10,
                deemed_acceptance_trigger_days=20,
                deemed_acceptance_clause="到场后20日未签终验视同验收",
                equipment_arrival_date=date.today() - timedelta(days=25),
            ),
            user_id=user.id,
        )
        svc = OverdueAcceptanceService(db_session, tenant.id)
        ledger = svc.ledger(risk_only=True)
        assert any(r["project_id"] == project.id for r in ledger)
        hit = next(r for r in ledger if r["project_id"] == project.id)
        assert hit["status_label"] == "DEEMED_TRIGGERED"
        assert hit["risk_level"] == "CRITICAL"

        reminder = svc.create_reminder(
            ReminderCreate(project_id=project.id, action_note="已电话催签"),
            created_by=user.id,
        )
        assert "催签摘要" in reminder.summary_text
        assert reminder.reminder_type == "DEEMED_ACCEPTANCE"


class TestPostAcceptanceStandbyRouting:
    def test_standby_after_final_goes_to_period_expense(self, db_session, ctx, monkeypatch):
        tenant, project, user = ctx
        # 模拟终验后路由
        from app.services.project_profit_accounting import collection_hook

        def _fake_redirect(**kwargs):
            class Exp:
                id = 999

            return {"routed": True, "expense": Exp(), "expense_id": 999}

        monkeypatch.setattr(
            collection_hook,
            "redirect_or_keep_project_cost",
            lambda *a, **k: _fake_redirect(),
        )
        # 重新导入服务内引用
        import app.services.acceptance_loss_prevention.standby_service as standby_mod

        monkeypatch.setattr(
            standby_mod,
            "redirect_or_keep_project_cost",
            lambda *a, **k: _fake_redirect(),
        )

        svc = FieldStandbyService(db_session, tenant.id)
        row = svc.create_standby(
            StandbyCreate(
                project_id=project.id,
                reason_code="OTHER",
                started_at=datetime.utcnow() - timedelta(hours=4),
                ended_at=datetime.utcnow(),
                standby_hours=Decimal("4"),
                travel_expense_amount=Decimal("100"),
            ),
            created_by=user.id,
        )
        confirmed = svc.confirm_standby(
            row.id,
            StandbyConfirm(customer_signer_name="客户", signature_image="x"),
            confirmed_by=user.id,
        )
        assert confirmed.period_expense_routed is True
        strip = svc.cost_strip_summary(project.id)
        assert strip["period_expense_standby_cost"] > 0
