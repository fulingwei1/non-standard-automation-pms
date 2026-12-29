# -*- coding: utf-8 -*-
"""车间装配联调 + 装箱发运签收闭环测试。"""

import uuid
from decimal import Decimal

import pytest

from app.models.acceptance import AcceptanceOrder
from app.models.acceptance_loss_prevention import AcceptanceLossTenantConfig
from app.models.project import Project
from app.models.project.financial import ProjectPaymentPlan
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.schemas.assembly_shipping import (
    AssemblyAdvanceRequest,
    AssemblyTaskCreate,
    BlockerCreate,
    BlockerResolve,
    FinanceOverrideRequest,
    PackingItemCreate,
    ShipmentCreate,
    ShipmentShipRequest,
    ShipmentSignRequest,
)
from app.services.assembly_shipping import (
    AssemblyCommissioningService,
    ShipmentOrderService,
)


def _tenant(db, suffix: str) -> Tenant:
    tenant = Tenant(
        tenant_code=f"asm_{suffix}",
        tenant_name=f"Asm Tenant {suffix}",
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
        stage="S5",
        status="ST16",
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
    return _project(db_session, tenant_a.id, f"PJ-ASM-A-{uuid.uuid4().hex[:6]}")


@pytest.fixture
def project_b(db_session, tenants):
    _, tenant_b = tenants
    return _project(db_session, tenant_b.id, f"PJ-ASM-B-{uuid.uuid4().hex[:6]}")


class TestAssemblyCommissioningFlow:
    def test_five_stage_advance_and_blocker(self, db_session, tenants, project_a):
        tenant_a, _ = tenants
        svc = AssemblyCommissioningService(db_session, tenant_a.id)

        task = svc.create_task(
            AssemblyTaskCreate(
                project_id=project_a.id,
                station_name="工位A-机械",
                owner_name="张工",
            ),
            created_by=1,
        )
        assert task.task_no.startswith("ASM-")
        assert task.stage == "KIT_READY"
        assert task.status == "ACTIVE"

        stages = [
            "MECHANICAL_ASSEMBLY",
            "ELECTRICAL_WIRING",
            "IN_HOUSE_COMMISSIONING",
            "FAT_READY",
        ]
        for expected in stages:
            if expected == "ELECTRICAL_WIRING":
                blocker = svc.report_blocker(
                    task.id,
                    BlockerCreate(
                        blocker_type="MATERIAL_SHORTAGE",
                        title="气缸缺料",
                        station_name="工位A-机械",
                        linked_ref="ISSUE-100",
                    ),
                    reported_by=1,
                )
                assert blocker.status == "OPEN"
                task = svc.get_task(task.id)
                assert task.status == "BLOCKED"
                with pytest.raises(ValueError, match="阻塞"):
                    svc.advance_stage(task.id, AssemblyAdvanceRequest())

                svc.resolve_blocker(
                    blocker.id,
                    BlockerResolve(resolution_note="到料已解除", linked_ref="ISSUE-100"),
                    resolved_by=1,
                )
                task = svc.get_task(task.id)
                assert task.status == "ACTIVE"

            task = svc.advance_stage(task.id, AssemblyAdvanceRequest())
            assert task.stage == expected

        assert task.status == "COMPLETED"
        assert task.progress_pct == 100

        summary = svc.summary(project_id=project_a.id)
        assert summary["fat_ready_count"] == 1
        assert summary["completion_rate"] == 1.0

    def test_tenant_isolation_on_tasks(self, db_session, tenants, project_a, project_b):
        tenant_a, tenant_b = tenants
        svc_a = AssemblyCommissioningService(db_session, tenant_a.id)
        svc_b = AssemblyCommissioningService(db_session, tenant_b.id)

        task = svc_a.create_task(
            AssemblyTaskCreate(project_id=project_a.id, station_name="A1"),
            created_by=1,
        )
        rows_b, total_b = svc_b.list_tasks()
        assert total_b == 0
        assert all(r.id != task.id for r in rows_b)

        with pytest.raises(ValueError):
            svc_b.get_task(task.id)

        with pytest.raises(ValueError):
            svc_b.create_task(
                AssemblyTaskCreate(project_id=project_a.id),
                created_by=1,
            )


class TestShipmentDualGateAndSignoff:
    def _enable_fat_hard_gate(self, db, tenant_id: int):
        cfg = AcceptanceLossTenantConfig(
            tenant_id=tenant_id,
            fat_hard_gate_enabled=True,
        )
        db.add(cfg)
        db.commit()

    def _add_payment_arrears(self, db, tenant_id: int, project_id: int):
        db.add(
            ProjectPaymentPlan(
                tenant_id=tenant_id,
                project_id=project_id,
                payment_no=1,
                payment_name="预付款",
                payment_type="ADVANCE",
                planned_amount=Decimal("100000.00"),
                actual_amount=Decimal("100000.00"),
                status="COMPLETED",
            )
        )
        db.add(
            ProjectPaymentPlan(
                tenant_id=tenant_id,
                project_id=project_id,
                payment_no=2,
                payment_name="发货款",
                payment_type="DELIVERY",
                planned_amount=Decimal("200000.00"),
                actual_amount=Decimal("0.00"),
                status="PENDING",
            )
        )
        db.commit()

    def test_finance_gate_blocks_and_override_then_signoff(
        self, db_session, tenants, project_a
    ):
        tenant_a, _ = tenants
        # 无 FAT 硬门禁时技术门禁兼容放行；财务欠款应拦截
        self._add_payment_arrears(db_session, tenant_a.id, project_a.id)
        svc = ShipmentOrderService(db_session, tenant_a.id)

        shipment = svc.create_shipment(
            ShipmentCreate(
                project_id=project_a.id,
                packing_items=[
                    PackingItemCreate(
                        category="MAIN_EQUIPMENT",
                        item_name="整机",
                        box_no="B01",
                        quantity=Decimal("1"),
                        checked_by_name="李库管",
                    ),
                    PackingItemCreate(
                        category="TECH_DOCS",
                        item_name="说明书",
                        box_no="D01",
                        quantity=Decimal("1"),
                    ),
                ],
            ),
            created_by=1,
        )
        assert shipment.shipment_no.startswith("SHP-")
        assert shipment.status == "DRAFT"
        assert shipment.finance_gate_passed is False
        assert float(shipment.finance_arrears_amount) == 200000.0

        with pytest.raises(ValueError, match="欠款|款项|门禁"):
            svc.pass_gate(shipment.id)

        shipment = svc.approve_finance_override(
            shipment.id,
            FinanceOverrideRequest(reason="客户承诺到货后补齐发货款"),
            approver_id=99,
        )
        assert shipment.finance_override_active is True
        assert shipment.finance_override_by == 99

        shipment = svc.pass_gate(shipment.id)
        assert shipment.status == "GATE_PASSED"
        assert shipment.finance_gate_passed is True

        shipment = svc.mark_packed(shipment.id)
        assert shipment.status == "PACKED"

        packing = svc.export_packing_list(shipment.id, fmt="csv")
        assert "MAIN_EQUIPMENT" in packing["content"]
        assert packing["item_count"] == 2

        shipment = svc.ship(
            shipment.id,
            ShipmentShipRequest(
                carrier_name="顺丰",
                tracking_no="SF1234567890",
            ),
        )
        assert shipment.status == "SHIPPED"
        assert shipment.tracking_no == "SF1234567890"

        shipment = svc.mark_arrived(shipment.id)
        assert shipment.status == "ARRIVED"

        shipment = svc.customer_sign(
            shipment.id,
            ShipmentSignRequest(
                signed_by_name="王客户",
                damage_note="",
                create_field_task=False,
            ),
            actor_id=1,
        )
        assert shipment.status == "CUSTOMER_SIGNED"
        assert shipment.field_ready is True
        assert shipment.signed_by_name == "王客户"

        kpi = svc.kpi_summary(project_id=project_a.id)
        assert kpi["signed"] == 1
        assert kpi["field_ready"] == 1

    def test_tech_gate_blocks_when_fat_hard_gate_fails(
        self, db_session, tenants, project_a
    ):
        tenant_a, _ = tenants
        self._enable_fat_hard_gate(db_session, tenant_a.id)
        order = AcceptanceOrder(
            tenant_id=tenant_a.id,
            order_no=f"FAT-{uuid.uuid4().hex[:6]}",
            project_id=project_a.id,
            acceptance_type="FAT",
            status="IN_PROGRESS",
            overall_result="FAILED",
            created_by=1,
        )
        db_session.add(order)
        db_session.commit()

        svc = ShipmentOrderService(db_session, tenant_a.id)
        shipment = svc.create_shipment(
            ShipmentCreate(project_id=project_a.id),
            created_by=1,
        )
        # 财务无计划兼容放行，技术应拦截
        assert shipment.tech_gate_passed is False
        with pytest.raises(ValueError, match="FAT|门禁|特批"):
            svc.pass_gate(shipment.id)

    def test_tenant_isolation_on_shipments(
        self, db_session, tenants, project_a, project_b
    ):
        tenant_a, tenant_b = tenants
        svc_a = ShipmentOrderService(db_session, tenant_a.id)
        svc_b = ShipmentOrderService(db_session, tenant_b.id)

        shipment = svc_a.create_shipment(
            ShipmentCreate(project_id=project_a.id),
            created_by=1,
        )
        rows_b, total_b = svc_b.list_shipments()
        assert total_b == 0
        assert all(r.id != shipment.id for r in rows_b)

        with pytest.raises(ValueError):
            svc_b.get_shipment(shipment.id)

        with pytest.raises(ValueError):
            svc_b.create_shipment(
                ShipmentCreate(project_id=project_a.id),
                created_by=1,
            )
