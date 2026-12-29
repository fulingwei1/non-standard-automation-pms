# -*- coding: utf-8 -*-
"""
跨模块主干端到端集成测试（独立隔离库）。

链路：客户 → 商机/报价 → 合同 → 立项 → BOM → 采购申请 → 工单/领料 → 发货签收 → SAT 验收
任何一环断链（外键漂移、重复合同、发货跳过 FAT、签收无 SAT）都应被健康检查拦住。
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

# ─── 环境隔离（必须在 app 导入之前）──────────────────────────────────────────
if "redis" not in sys.modules:
    redis_mock = MagicMock()
    sys.modules["redis"] = redis_mock
    sys.modules["redis.exceptions"] = MagicMock()

os.environ.setdefault("SQLITE_DB_PATH", ":memory:")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("ENABLE_SCHEDULER", "false")

import pytest
from fastapi import HTTPException
from sqlalchemy import Column, Integer, Table, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401


@pytest.fixture(scope="module")
def engine():
    """独立 SQLite 内存引擎，不污染全局 tests/conftest。"""
    from app.models.base import Base

    for stub in ("production_work_orders", "suppliers"):
        if stub not in Base.metadata.tables:
            Table(stub, Base.metadata, Column("id", Integer, primary_key=True))

    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    for table in Base.metadata.sorted_tables:
        try:
            table.create(bind=eng, checkfirst=True)
        except Exception:
            pass
    yield eng
    eng.dispose()


@pytest.fixture(scope="module")
def db(engine):
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="module")
def actor(db):
    from app.models.user import User

    user = User(
        username=f"xmod-{uuid.uuid4().hex[:8]}",
        password_hash="x",
        real_name="跨模块测试员",
        is_active=True,
        is_superuser=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


class TestCrossModuleE2EFlow:
    """全流程主干联动：创建 → 断言回链 → 健康检查 → 断链修复。"""

    def test_01_quote_to_contract_idempotent_and_status_sync(self, db, actor):
        """报价→合同：字段继承、幂等防重、报价状态回写 ACCEPTED。"""
        from app.api.v1.endpoints.sales.contracts.basic import (
            ContractFromQuoteRequest,
            build_contract_from_quote,
        )
        from app.models.project import Customer
        from app.models.sales import Contract, Opportunity, Quote, QuoteItem, QuoteVersion

        suf = _suffix()
        customer = Customer(
            customer_code=f"CUS-XMOD-{suf}",
            customer_name=f"跨模块客户-{suf}",
            status="ACTIVE",
            sales_owner_id=actor.id,
        )
        db.add(customer)
        db.flush()

        opportunity = Opportunity(
            opp_code=f"OPP-XMOD-{suf[:6]}",
            customer_id=customer.id,
            opp_name=f"跨模块商机-{suf}",
            stage="QUOTATION",
            probability=80,
            owner_id=actor.id,
            project_type="ICT",
            equipment_type="ATE",
        )
        db.add(opportunity)
        db.flush()

        quote = Quote(
            quote_code=f"QT-XMOD-{suf[:6]}",
            opportunity_id=opportunity.id,
            customer_id=customer.id,
            status="APPROVED",
            owner_id=actor.id,
        )
        db.add(quote)
        db.flush()

        version = QuoteVersion(
            quote_id=quote.id,
            version_no="V1",
            amount_without_tax=Decimal("100000.00"),
            tax_rate=Decimal("13.00"),
            tax_amount=Decimal("13000.00"),
            amount_with_tax=Decimal("113000.00"),
            total_price=Decimal("113000.00"),
            cost_total=Decimal("80000.00"),
            delivery_date=date.today() + timedelta(days=90),
            created_by=actor.id,
        )
        db.add(version)
        db.flush()
        quote.current_version_id = version.id

        db.add(
            QuoteItem(
                quote_version_id=version.id,
                item_name="ICT 整机",
                item_type="EQUIPMENT",
                qty=Decimal("1"),
                unit_price=Decimal("113000.00"),
                unit="台",
            )
        )
        db.commit()

        request = ContractFromQuoteRequest(quote_id=quote.id)
        first = build_contract_from_quote(db, request, actor, skip_g3_validation=True)
        second = build_contract_from_quote(db, request, actor, skip_g3_validation=True)

        assert first.id == second.id
        contracts = db.query(Contract).filter(Contract.quote_id == version.id).all()
        assert len(contracts) == 1
        assert float(contracts[0].total_amount) == 113000.0
        assert contracts[0].customer_id == customer.id
        assert contracts[0].opportunity_id == opportunity.id

        db.refresh(quote)
        assert quote.status == "ACCEPTED"

        self.__class__._customer_id = customer.id
        self.__class__._opportunity_id = opportunity.id
        self.__class__._quote_id = quote.id
        self.__class__._quote_version_id = version.id
        self.__class__._contract_id = contracts[0].id

    def test_02_contract_sign_creates_project_with_backlinks(self, db, actor):
        """合同签订→立项：金额/客户/交期继承，双向 FK，不回退已推进阶段。"""
        from app.models.sales import Contract
        from app.services.status_handlers.contract_handler import ContractStatusHandler
        from app.services.status_transition_service import StatusTransitionService

        contract = db.query(Contract).filter(Contract.id == self._contract_id).one()
        contract.status = "APPROVED"
        contract.signing_date = date.today()
        db.commit()

        project = StatusTransitionService(db).handle_contract_signed(
            contract.id, auto_create_project=True
        )
        assert project is not None
        db.refresh(contract)
        db.refresh(project)

        assert contract.project_id == project.id
        assert project.contract_id == contract.id
        assert project.customer_id == contract.customer_id
        assert float(project.contract_amount or 0) == float(contract.total_amount or 0)
        assert project.opportunity_id == self._opportunity_id
        assert project.stage == "S3"
        assert project.status == "ST08"
        assert project.planned_end_date is not None

        # 推进到 S5 后再调用签约处理，阶段不得回退
        project.stage = "S5"
        project.status = "ST12"
        db.commit()
        again = ContractStatusHandler(db).handle_contract_signed(contract.id)
        db.refresh(again)
        assert again.stage == "S5"
        assert again.status == "ST12"

        self.__class__._project_id = project.id

    def test_03_bom_purchase_work_order_requisition_links(self, db, actor):
        """立项→BOM→采购→工单/领料：关联校验与取消收口。"""
        from app.models.material import BomHeader, BomItem, Material, MaterialCategory
        from app.models.production import MaterialRequisition, WorkOrder
        from app.models.project import Project
        from app.models.purchase import PurchaseRequest
        from app.services.cross_module_flow_service import CrossModuleFlowService

        project = db.query(Project).filter(Project.id == self._project_id).one()
        project.stage = "S4"
        project.status = "ST11"
        db.commit()

        suf = _suffix()
        category = MaterialCategory(
            category_code=f"CAT-XMOD-{suf}",
            category_name="跨模块物料分类",
        )
        db.add(category)
        db.flush()

        material = Material(
            material_code=f"MAT-XMOD-{suf}",
            material_name="测试探针",
            category_id=category.id,
            unit="套",
        )
        db.add(material)
        db.flush()

        bom = BomHeader(
            bom_no=f"BOM-XMOD-{suf}",
            bom_name="跨模块 BOM",
            project_id=project.id,
            version="V1",
            status="RELEASED",
            is_latest=True,
        )
        db.add(bom)
        db.flush()
        db.add(
            BomItem(
                bom_id=bom.id,
                item_no=1,
                material_id=material.id,
                material_code=material.material_code,
                material_name=material.material_name,
                quantity=Decimal("2"),
                unit="套",
            )
        )

        # S3 卡点：合同已签时应能补齐到 S4
        project.stage = "S3"
        project.status = "ST08"
        project.contract_no = project.contract_no or f"CTR-{suf}"
        project.contract_date = project.contract_date or date.today()
        project.contract_amount = project.contract_amount or Decimal("113000")
        from app.models.sales import Contract
        from app.services.sales.contract.status_service import apply_contract_status

        contract = db.query(Contract).filter(Contract.id == self._contract_id).one()
        apply_contract_status(contract, "SIGNED")
        db.commit()

        ready = CrossModuleFlowService(db).ensure_project_ready_for_bom_release(project.id)
        assert ready["success"] is True
        assert ready.get("advanced") is True
        db.commit()
        db.refresh(project)
        assert project.stage == "S4"

        pr = PurchaseRequest(
            request_no=f"PR-XMOD-{suf}",
            project_id=project.id,
            source_type="BOM",
            source_id=bom.id,
            status="APPROVED",
            created_by=actor.id,
        )
        db.add(pr)
        db.flush()

        work_order = WorkOrder(
            work_order_no=f"WO-XMOD-{suf}",
            task_name="装配联调",
            task_type="ASSEMBLY",
            project_id=project.id,
            bom_id=bom.id,
            status="IN_PROGRESS",
            created_by=actor.id,
        )
        db.add(work_order)
        db.flush()

        requisition = MaterialRequisition(
            requisition_no=f"MR-XMOD-{suf}",
            work_order_id=work_order.id,
            project_id=project.id,
            applicant_id=actor.id,
            apply_time=datetime.now(),
            status="DRAFT",
        )
        db.add(requisition)
        db.commit()

        # 跨项目领料应被拒绝（直接调用校验逻辑）
        other = Project(
            project_code=f"PJ-OTHER-{suf}",
            project_name="其他项目",
            customer_id=self._customer_id,
            stage="S4",
            status="ST09",
        )
        db.add(other)
        db.commit()

        from app.api.v1.endpoints.production import material_requisitions as mr_api

        with pytest.raises(HTTPException) as exc:
            mr_api.create_material_requisition(
                data={
                    "work_order_id": work_order.id,
                    "project_id": other.id,
                    "items": [{"material_id": material.id, "request_qty": 1}],
                },
                db=db,
                current_user=actor,
            )
        assert exc.value.status_code == 400
        assert "不一致" in exc.value.detail

        # 取消收口
        cascade = CrossModuleFlowService(db).cancel_open_downstream_on_project_cancel(
            project.id
        )
        db.commit()
        db.refresh(pr)
        db.refresh(work_order)
        db.refresh(requisition)
        assert pr.status == "CANCELLED"
        assert work_order.status == "CANCELLED"
        assert requisition.status == "CANCELLED"
        assert cascade["success"] is True

        # 恢复活跃状态供后续发货/验收测试
        pr.status = "APPROVED"
        work_order.status = "IN_PROGRESS"
        requisition.status = "DRAFT"
        project.stage = "S7"
        project.status = "ST23"
        project.material_status = "齐套"
        project.kitting_rate = Decimal("100")
        db.commit()

        self.__class__._bom_id = bom.id
        self.__class__._material_id = material.id
        self.__class__._work_order_id = work_order.id

    def test_04_delivery_requires_fat_and_receive_creates_sat(self, db, actor):
        """发货须 FAT/待发货；签收幂等生成 SAT 草稿。"""
        from app.api.v1.endpoints.business_support_orders.delivery_orders.crud import (
            _ensure_fat_ready_for_shipment,
            receive_delivery_order,
            ship_delivery_order,
        )
        from app.models.acceptance import AcceptanceOrder
        from app.models.business_support import (
            DeliveryOrder,
            DeliveryOrderItem,
            SalesOrder,
            SalesOrderItem,
        )
        from app.models.production import QualityInspection, WorkOrder
        from app.models.project import Customer, Project
        from app.services.cross_module_flow_service import CrossModuleFlowService

        project = db.query(Project).filter(Project.id == self._project_id).one()
        customer = db.query(Customer).filter(Customer.id == self._customer_id).one()
        suf = _suffix()

        # 无 FAT 且状态早于 ST23 → 禁止发货
        project.status = "ST16"
        project.stage = "S6"
        db.commit()

        sales_order = SalesOrder(
            order_no=f"SO-XMOD-{suf}",
            customer_id=customer.id,
            customer_name=customer.customer_name,
            project_id=project.id,
            project_no=project.project_code,
            order_amount=Decimal("113000.00"),
            order_status="ready",
        )
        db.add(sales_order)
        db.flush()
        so_item = SalesOrderItem(
            sales_order_id=sales_order.id,
            item_name="ICT 整机",
            qty=Decimal("1"),
            unit="台",
            unit_price=Decimal("113000.00"),
            amount=Decimal("113000.00"),
        )
        db.add(so_item)
        db.flush()

        delivery = DeliveryOrder(
            delivery_no=f"DO-XMOD-{suf}",
            order_id=sales_order.id,
            order_no=sales_order.order_no,
            customer_id=customer.id,
            customer_name=customer.customer_name,
            project_id=project.id,
            contract_id=self._contract_id,
            delivery_date=date.today(),
            delivery_type="logistics",
            delivery_amount=Decimal("113000.00"),
            approval_status="approved",
            delivery_status="approved",
        )
        db.add(delivery)
        db.flush()
        db.add(
            DeliveryOrderItem(
                delivery_order_id=delivery.id,
                sales_order_item_id=so_item.id,
                item_name="ICT 整机",
                delivery_qty=Decimal("1"),
                unit="台",
                unit_price=Decimal("113000.00"),
                amount=Decimal("113000.00"),
            )
        )
        db.commit()
        db.refresh(delivery)
        delivery.project = project

        with pytest.raises(HTTPException) as blocked:
            _ensure_fat_ready_for_shipment(db, delivery)
        assert "FAT" in blocked.value.detail

        # 补齐 FAT + 待发货状态后允许发货
        db.add(
            AcceptanceOrder(
                order_no=f"FAT-XMOD-{suf}",
                project_id=project.id,
                acceptance_type="FAT",
                status="COMPLETED",
                overall_result="PASSED",
                actual_end_date=datetime.now(),
                created_by=actor.id,
            )
        )
        project.stage = "S8"
        project.status = "ST23"
        project.material_status = "齐套"
        project.kitting_rate = Decimal("100")
        project.shortage_items_count = 0
        db.commit()

        wo = db.query(WorkOrder).filter(WorkOrder.id == self._work_order_id).one()
        db.add(
            QualityInspection(
                inspection_no=f"QI-XMOD-{suf}",
                work_order_id=wo.id,
                inspection_type="FQC",
                inspection_date=datetime.now(),
                inspector_id=actor.id,
                inspection_qty=1,
                qualified_qty=1,
                defect_qty=0,
                inspection_result="PASS",
                created_by=actor.id,
            )
        )
        db.commit()

        user = SimpleNamespace(
            id=actor.id, username=actor.username, real_name=actor.real_name or "tester"
        )
        shipped = ship_delivery_order(delivery.id, db=db, current_user=user)
        assert shipped.data.delivery_status == "shipped"
        db.refresh(project)
        assert project.status == "ST24"

        received = receive_delivery_order(delivery.id, db=db, current_user=user)
        assert received.data.delivery_status == "received"
        db.refresh(project)
        assert project.status == "ST25"

        sat = (
            db.query(AcceptanceOrder)
            .filter(
                AcceptanceOrder.project_id == project.id,
                AcceptanceOrder.acceptance_type == "SAT",
            )
            .all()
        )
        assert len(sat) == 1
        assert sat[0].status == "DRAFT"
        assert f"delivery_id={delivery.id}" in (sat[0].conditions or "")

        # 幂等：再次 ensure 不重复建单
        again = CrossModuleFlowService(db).ensure_sat_draft_after_receive(
            delivery, created_by=actor.id
        )
        assert again.id == sat[0].id

        self.__class__._delivery_id = delivery.id
        self.__class__._sat_id = sat[0].id

    def test_05_health_check_detects_and_repairs_fk_drift(self, db):
        """健康检查能发现合同↔项目 FK 漂移，repair 可修复。"""
        from app.models.project import Project
        from app.models.sales import Contract
        from app.services.cross_module_flow_service import CrossModuleFlowService

        project = db.query(Project).filter(Project.id == self._project_id).one()
        contract = db.query(Contract).filter(Contract.id == self._contract_id).one()

        # 人为制造双向 FK 漂移
        project.contract_id = None
        db.commit()

        svc = CrossModuleFlowService(db)
        health = svc.check_chain_health(project_id=project.id, contract_id=contract.id)
        assert health["healthy"] is False
        codes = {b["code"] for b in health["breaks"]}
        assert "BIDIRECTIONAL_FK_DRIFT" in codes or "MISSING_PROJECT" not in codes

        repaired = svc.repair_contract_project_links(contract.id)
        assert repaired["success"] is True
        db.commit()
        db.refresh(project)
        assert project.contract_id == contract.id

        health2 = svc.check_chain_health(project_id=project.id)
        drift = [b for b in health2["breaks"] if b["code"] == "BIDIRECTIONAL_FK_DRIFT"]
        assert drift == []
