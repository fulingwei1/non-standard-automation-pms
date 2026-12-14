# -*- coding: utf-8 -*-
"""
K2组集成测试 - 销售线索到合同全流程
流程：线索创建 → 线索评估 → 商机创建 → 报价 → 报价审批 → 合同签订

本文件是**纯 ORM 层**测试：自带 module 级内存 SQLite（`db` fixture），不走 API。

生产现状（2026-12-14 核实）：

- 旧的 `QuoteApproval` / `ContractApproval` ORM 模型已在「废表退役」中删除
  （commit `7ab5dc3b9`、`9c110a979`；`PROJECT_NOTES.md:1283-1284` 写明旧
  `/approve`、`/reject` 返回 400，不再消费旧 `ContractApproval` 记录），
  `app/models/sales/quotes.py` 与 `contracts.py` 里都没有这两个模型。
- 审批记录现在由**统一审批引擎**承载：
  - 报价：`QuoteApprovalService.submit_quotes_for_approval()` →
    `ApprovalEngineService.submit(template_code="SALES_QUOTE_APPROVAL",
    entity_type="QUOTE", entity_id=quote_id, ...)`；适配器
    `app/services/approval_engine/adapters/quote.py:118` 提交时写
    `quote.status = "PENDING_APPROVAL"`，`:129` 通过时写 `"APPROVED"`，
    并落一条 `SalesOperationLog`（`QUOTE/SUBMIT`）。
  - 合同：`app/services/contract_approval/service.py:133-138` →
    `template_code="SALES_CONTRACT_APPROVAL"`、`entity_type="CONTRACT"`，
    服务内对状态做大写归一。
  - 记录模型：`ApprovalInstance`（`instance_no` 唯一，`template_id` / `flow_id` /
    `initiator_id` 非空，带 `entity_type` / `entity_id` / `status`）+
    `ApprovalTask`（`instance_id` / `node_id` / `assignee_id` 非空，
    结果记在 `status` / `action` / `comment` / `completed_at`）。
- 状态口径：`ContractStatusEnum` 是大写（`DRAFT` / `REVIEW` / `SIGNED` /
  `ACTIVE` / `COMPLETED` / `CANCELLED`）；`QuoteStatusEnum` 里**没有**
  `PENDING_APPROVAL`（枚举是 `DRAFT` / `SUBMITTED` / `APPROVED` / `REJECTED` /
  `ACCEPTED` / `EXPIRED`），但适配器实际写入的是 `PENDING_APPROVAL` ——
  枚举与实现不一致，本测试按实现口径断言。

因此本文件在 ORM 层复现统一审批引擎的落库形态（模板 / 流程 / 节点种子行 +
实例 + 任务），不再引用已退役的模型；合同状态统一用生产的大写口径。
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

_CT_FLOW_001 = f"CT-FLOW-001-{uuid.uuid4().hex[:8]}"
_LD_FLOW_001 = f"LD-FLOW-001-{uuid.uuid4().hex[:8]}"
_OPP_FLOW_001 = f"OPP-FLOW-001-{uuid.uuid4().hex[:8]}"
_QT_FLOW_001 = f"QT-FLOW-001-{uuid.uuid4().hex[:8]}"


# ============================================================
# SQLite 内存数据库 fixture
# ============================================================
@pytest.fixture(scope="module")
def db():
    """为本模块提供独立的 SQLite 内存数据库"""
    import sys
    from unittest.mock import MagicMock

    if "redis" not in sys.modules:
        sys.modules["redis"] = MagicMock()
        sys.modules["redis.exceptions"] = MagicMock()

    import os

    os.environ.setdefault("SQLITE_DB_PATH", ":memory:")
    os.environ.setdefault("REDIS_URL", "")
    os.environ.setdefault("ENABLE_SCHEDULER", "false")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.models  # noqa: F401 - 注册所有 ORM 元数据
    from app.models.base import Base

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


# ============================================================
# 基础数据 fixtures
# ============================================================
@pytest.fixture(scope="module")
def sales_user(db):
    """创建销售负责人用户"""
    from app.core.security import get_password_hash
    from app.models.organization import Employee
    from app.models.user import User

    emp = Employee(
        employee_code=f"EMP-SALES-001-{uuid.uuid4().hex[:8]}",
        name="张销售",
        department="销售部",
        role="SALES",
        phone="13800000001",
    )
    db.add(emp)
    db.flush()

    user = User(
        employee_id=emp.id,
        username="sales_flow_test",
        password_hash=get_password_hash("test123"),
        real_name="张销售",
        department="销售部",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture(scope="module")
def sales_customer(db):
    """创建测试客户"""
    from app.models.project import Customer

    customer = Customer(
        customer_code=f"CUST-FLOW-001-{uuid.uuid4().hex[:8]}",
        customer_name="智造科技有限公司",
        contact_person="王总",
        contact_phone="13900000001",
        status="ACTIVE",
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


@pytest.fixture(scope="module")
def approval_seeds(db):
    """
    统一审批引擎的最小种子数据：报价与合同各一套 模板 / 流程 / 节点。

    `ApprovalInstance` 的 `template_id` / `flow_id` 与 `ApprovalTask` 的
    `node_id` 都是非空外键，直接建实例前必须先有这三张表的行。
    """
    from app.models.approval import (
        ApprovalFlowDefinition,
        ApprovalNodeDefinition,
        ApprovalTemplate,
    )

    seeds = {}
    for entity_type, template_code, template_name in (
        ("QUOTE", "SALES_QUOTE_APPROVAL", "销售报价审批"),
        ("CONTRACT", "SALES_CONTRACT_APPROVAL", "销售合同审批"),
    ):
        template = ApprovalTemplate(
            template_code=template_code,
            template_name=template_name,
            category="BUSINESS",
            entity_type=entity_type,
            is_published=True,
            is_active=True,
        )
        db.add(template)
        db.flush()

        flow = ApprovalFlowDefinition(
            template_id=template.id,
            flow_name=f"{template_name}流程",
            is_default=True,
            is_active=True,
        )
        db.add(flow)
        db.flush()

        node = ApprovalNodeDefinition(
            flow_id=flow.id,
            node_code=f"{entity_type}_SALES_MANAGER",
            node_name="销售经理审批",
            node_order=1,
            node_type="APPROVAL",
            approval_mode="SINGLE",
            approver_type="FIXED_USER",
            is_active=True,
        )
        db.add(node)
        db.flush()

        seeds[entity_type] = {"template": template, "flow": flow, "node": node}

    db.commit()
    return seeds


def _submit_approval(db, seeds, entity_type, entity_id, initiator, title, seq):
    """
    在 ORM 层复现统一审批引擎「提交」后的落库形态：
    实例 `status=PENDING` + 首个审批任务 `status=PENDING`。
    """
    from app.models.approval import ApprovalInstance, ApprovalTask

    seed = seeds[entity_type]
    instance = ApprovalInstance(
        instance_no=f"AP{date.today().strftime('%Y%m%d')}{seq:04d}",
        template_id=seed["template"].id,
        flow_id=seed["flow"].id,
        entity_type=entity_type,
        entity_id=entity_id,
        initiator_id=initiator.id,
        initiator_name=initiator.real_name,
        title=title,
        status="PENDING",
        urgency="NORMAL",
        submitted_at=datetime.now(),
        current_node_id=seed["node"].id,
        current_node_order=1,
    )
    db.add(instance)
    db.flush()

    task = ApprovalTask(
        instance_id=instance.id,
        node_id=seed["node"].id,
        task_type="APPROVAL",
        task_order=1,
        assignee_id=initiator.id,
        assignee_name=initiator.real_name,
        status="PENDING",
    )
    db.add(task)
    db.commit()
    db.refresh(instance)
    db.refresh(task)
    return instance, task


# ============================================================
# 测试用例
# ============================================================
class TestSalesFlowIntegration:
    """销售线索到合同闭环集成测试"""

    # ─── 1. 线索创建与初始状态验证 ───────────────────────────
    def test_lead_created_with_new_status(self, db, sales_user):
        """创建线索后，状态应为 NEW"""
        from app.models.sales.leads import Lead

        lead = Lead(
            lead_code=_LD_FLOW_001,
            source="REFERRAL",
            customer_name="智造科技有限公司",
            industry="汽车零部件",
            contact_name="王总",
            contact_phone="13900000001",
            demand_summary="需要一条全自动装配线",
            owner_id=sales_user.id,
            status="NEW",
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)

        assert lead.id is not None
        assert lead.status == "NEW"
        assert lead.lead_code == _LD_FLOW_001
        assert lead.demand_summary == "需要一条全自动装配线"

    # ─── 2. 线索评估 → 状态转为 QUALIFIED ───────────────────
    def test_lead_qualified_creates_opportunity(self, db, sales_user, sales_customer):
        """线索评估通过后，状态变为 QUALIFIED，并创建商机"""
        from app.models.sales.leads import Lead, Opportunity

        # 获取已创建的线索
        lead = db.query(Lead).filter(Lead.lead_code == _LD_FLOW_001).first()
        assert lead is not None

        # 评估通过 → 更新状态
        lead.status = "QUALIFIED"
        lead.priority_score = 75
        db.commit()

        # 创建商机
        opp = Opportunity(
            opp_code=_OPP_FLOW_001,
            lead_id=lead.id,
            customer_id=sales_customer.id,
            opp_name="全自动装配线项目",
            project_type="AUTOMATION",
            equipment_type="ASSEMBLY",
            stage="DISCOVERY",
            probability=40,
            est_amount=Decimal("850000.00"),
            expected_close_date=date(2026, 6, 30),
            owner_id=sales_user.id,
        )
        db.add(opp)
        db.commit()
        db.refresh(opp)

        assert lead.status == "QUALIFIED"
        assert opp.id is not None
        assert opp.stage == "DISCOVERY"
        assert opp.lead_id == lead.id

    # ─── 3. 商机推进 → 进入报价阶段 ────────────────────────
    def test_opportunity_stage_advances_to_proposal(self, db, sales_user):
        """商机阶段推进至 PROPOSAL（提案阶段）"""
        from app.models.sales.leads import Opportunity

        opp = db.query(Opportunity).filter(Opportunity.opp_code == _OPP_FLOW_001).first()
        assert opp is not None

        opp.stage = "PROPOSAL"
        opp.probability = 60
        db.commit()
        db.refresh(opp)

        assert opp.stage == "PROPOSAL"
        assert opp.probability == 60

    # ─── 4. 创建报价并添加明细 ──────────────────────────────
    def test_quote_created_with_items(self, db, sales_user, sales_customer):
        """为商机创建报价，并添加报价明细"""
        from app.models.sales.leads import Opportunity
        from app.models.sales.quotes import Quote, QuoteItem, QuoteVersion

        opp = db.query(Opportunity).filter(Opportunity.opp_code == _OPP_FLOW_001).first()

        # 创建报价主表
        quote = Quote(
            quote_code=_QT_FLOW_001,
            opportunity_id=opp.id,
            customer_id=sales_customer.id,
            status="DRAFT",
            valid_until=date(2026, 3, 31),
            owner_id=sales_user.id,
        )
        db.add(quote)
        db.flush()

        # 创建报价版本
        version = QuoteVersion(
            quote_id=quote.id,
            version_no="V1",
            total_price=Decimal("850000.00"),
            cost_total=Decimal("620000.00"),
            gross_margin=Decimal("27.06"),
            lead_time_days=90,
            created_by=sales_user.id,
        )
        db.add(version)
        db.flush()

        # 设置当前版本
        quote.current_version_id = version.id
        db.flush()

        # 添加报价明细
        items = [
            QuoteItem(
                quote_version_id=version.id,
                item_type="EQUIPMENT",
                item_name="主体装配机",
                qty=Decimal("1"),
                unit_price=Decimal("500000.00"),
                cost=Decimal("380000.00"),
                lead_time_days=60,
                unit="台",
            ),
            QuoteItem(
                quote_version_id=version.id,
                item_type="SERVICE",
                item_name="安装调试服务",
                qty=Decimal("1"),
                unit_price=Decimal("80000.00"),
                cost=Decimal("50000.00"),
                lead_time_days=10,
                unit="项",
            ),
            QuoteItem(
                quote_version_id=version.id,
                item_type="SOFTWARE",
                item_name="MES集成软件",
                qty=Decimal("1"),
                unit_price=Decimal("150000.00"),
                cost=Decimal("110000.00"),
                lead_time_days=30,
                unit="套",
            ),
            QuoteItem(
                quote_version_id=version.id,
                item_type="CONSUMABLE",
                item_name="易耗品备件包",
                qty=Decimal("1"),
                unit_price=Decimal("20000.00"),
                cost=Decimal("15000.00"),
                lead_time_days=7,
                unit="套",
            ),
        ]
        db.add_all(items)
        db.commit()
        db.refresh(quote)

        assert quote.id is not None
        assert quote.status == "DRAFT"
        db_items = db.query(QuoteItem).filter(QuoteItem.quote_version_id == version.id).all()
        assert len(db_items) == 4
        total = sum(float(i.unit_price) for i in db_items)
        assert abs(total - 750000.0) < 0.01

    # ─── 5. 报价提交审批 → 状态更新 ────────────────────────
    def test_quote_submitted_for_approval(self, db, sales_user, approval_seeds):
        """
        报价提交审批后，状态变为 PENDING_APPROVAL，并生成统一审批实例与任务。

        审批记录由 `ApprovalInstance` / `ApprovalTask` 承载
        （`entity_type="QUOTE"`、`entity_id=quote.id`），旧的 `QuoteApproval`
        模型已退役。
        """
        from app.models.approval import ApprovalInstance, ApprovalTask
        from app.models.sales.quotes import Quote

        quote = db.query(Quote).filter(Quote.quote_code == _QT_FLOW_001).first()
        assert quote is not None

        # 适配器在提交时写入的状态（approval_engine/adapters/quote.py:118）
        quote.status = "PENDING_APPROVAL"
        db.flush()

        instance, task = _submit_approval(
            db,
            approval_seeds,
            "QUOTE",
            quote.id,
            sales_user,
            title=f"{quote.quote_code} 报价审批",
            seq=1,
        )
        db.refresh(quote)

        assert quote.status == "PENDING_APPROVAL"

        # 实例按 entity_type + entity_id 关联到报价，状态为审批中
        instances = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.entity_type == "QUOTE",
                ApprovalInstance.entity_id == quote.id,
            )
            .all()
        )
        assert len(instances) == 1
        assert instances[0].id == instance.id
        assert instances[0].status == "PENDING"
        assert instances[0].initiator_id == sales_user.id
        assert instances[0].template_id == approval_seeds["QUOTE"]["template"].id
        assert instances[0].submitted_at is not None

        # 首个审批任务待处理
        tasks = db.query(ApprovalTask).filter(ApprovalTask.instance_id == instance.id).all()
        assert len(tasks) == 1
        assert tasks[0].id == task.id
        assert tasks[0].status == "PENDING"
        assert tasks[0].task_type == "APPROVAL"
        assert tasks[0].assignee_id == sales_user.id
        assert tasks[0].action is None

    # ─── 6. 报价审批通过 ─────────────────────────────────────
    def test_quote_approval_approved(self, db, sales_user, approval_seeds):
        """审批人通过报价：任务完成、实例 APPROVED、报价状态 APPROVED"""
        from app.models.approval import ApprovalInstance, ApprovalTask
        from app.models.sales.quotes import Quote

        quote = db.query(Quote).filter(Quote.quote_code == _QT_FLOW_001).first()
        instance = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.entity_type == "QUOTE",
                ApprovalInstance.entity_id == quote.id,
            )
            .first()
        )
        assert instance is not None
        task = db.query(ApprovalTask).filter(ApprovalTask.instance_id == instance.id).first()
        assert task is not None

        # 审批通过：任务记结果、实例收口、报价状态同步（adapters/quote.py:129）
        now = datetime.now()
        task.status = "COMPLETED"
        task.action = "APPROVE"
        task.comment = "报价合理，毛利率符合要求"
        task.completed_at = now
        instance.status = "APPROVED"
        instance.completed_at = now
        instance.final_approver_id = sales_user.id
        instance.final_comment = "报价合理，毛利率符合要求"
        quote.status = "APPROVED"
        db.commit()

        db.refresh(quote)
        db.refresh(instance)
        db.refresh(task)

        assert quote.status == "APPROVED"
        assert instance.status == "APPROVED"
        assert instance.final_approver_id == sales_user.id
        assert task.status == "COMPLETED"
        assert task.action == "APPROVE"
        assert task.comment == "报价合理，毛利率符合要求"
        assert task.completed_at is not None

    # ─── 7. 从报价创建合同 ──────────────────────────────────
    def test_contract_created_from_quote(self, db, sales_user, sales_customer):
        """报价审批通过后，创建销售合同（状态用生产的大写口径）"""
        from app.models.sales import Quote, QuoteVersion
        from app.models.sales.contracts import Contract

        quote = db.query(Quote).filter(Quote.quote_code == _QT_FLOW_001).first()
        version = db.query(QuoteVersion).filter(QuoteVersion.id == quote.current_version_id).first()

        contract = Contract(
            contract_code=_CT_FLOW_001,
            contract_name="全自动装配线采购合同",
            contract_type="sales",
            customer_id=sales_customer.id,
            opportunity_id=quote.opportunity_id,
            quote_id=version.id,
            total_amount=Decimal("850000.00"),
            signing_date=date.today(),
            effective_date=date.today(),
            expiry_date=date(2027, 12, 31),
            payment_terms="3-3-3-1分期付款",
            delivery_terms="合同签订后90天交付",
            status="DRAFT",
            sales_owner_id=sales_user.id,
        )
        db.add(contract)
        db.commit()
        db.refresh(contract)

        assert contract.id is not None
        assert contract.contract_code == _CT_FLOW_001
        assert contract.status == "DRAFT"
        assert float(contract.total_amount) == 850000.00
        assert contract.customer_id == sales_customer.id
        # 合同关联的是报价版本 ID，不是报价主表 ID
        assert contract.quote_id == version.id

    # ─── 8. 合同签署 → 全流程闭环验证 ──────────────────────
    def test_contract_signed_closes_flow(self, db, sales_user, sales_customer, approval_seeds):
        """
        合同签署后全流程闭环：线索→商机→报价→合同均已正确关联。

        合同审批记录同样由统一审批引擎承载（`entity_type="CONTRACT"`）。
        """
        from app.models.approval import ApprovalInstance, ApprovalTask
        from app.models.sales.contracts import Contract
        from app.models.sales.leads import Lead, Opportunity
        from app.models.sales.quotes import Quote

        # 合同通过审批并签署（生产状态枚举是大写 SIGNED）
        contract = db.query(Contract).filter(Contract.contract_code == _CT_FLOW_001).first()
        contract.status = "SIGNED"
        db.flush()

        instance, task = _submit_approval(
            db,
            approval_seeds,
            "CONTRACT",
            contract.id,
            sales_user,
            title=f"{contract.contract_code} 合同审批",
            seq=2,
        )
        now = datetime.now()
        task.status = "COMPLETED"
        task.action = "APPROVE"
        task.comment = "合同条款合理，金额在授权范围内，同意签署"
        task.completed_at = now
        instance.status = "APPROVED"
        instance.completed_at = now
        instance.final_approver_id = sales_user.id
        instance.final_comment = "合同条款合理，金额在授权范围内，同意签署"
        db.commit()

        # ── 全流程闭环校验 ──
        lead = db.query(Lead).filter(Lead.lead_code == _LD_FLOW_001).first()
        opp = db.query(Opportunity).filter(Opportunity.opp_code == _OPP_FLOW_001).first()
        quote = db.query(Quote).filter(Quote.quote_code == _QT_FLOW_001).first()
        contract = db.query(Contract).filter(Contract.contract_code == _CT_FLOW_001).first()

        # 验证链路完整
        assert lead.status == "QUALIFIED"
        assert opp.stage == "PROPOSAL"
        assert opp.lead_id == lead.id
        assert quote.opportunity_id == opp.id
        assert quote.status == "APPROVED"
        assert contract.opportunity_id == opp.id
        assert contract.status == "SIGNED"

        # 验证金额一致性
        assert float(contract.total_amount) == float(opp.est_amount)

        # 验证审批记录：合同一条实例一条任务，均已通过
        contract_instances = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.entity_type == "CONTRACT",
                ApprovalInstance.entity_id == contract.id,
            )
            .all()
        )
        assert len(contract_instances) == 1
        assert contract_instances[0].status == "APPROVED"
        assert contract_instances[0].final_approver_id == sales_user.id

        contract_tasks = (
            db.query(ApprovalTask)
            .filter(ApprovalTask.instance_id == contract_instances[0].id)
            .all()
        )
        assert len(contract_tasks) == 1
        assert contract_tasks[0].status == "COMPLETED"
        assert contract_tasks[0].action == "APPROVE"

        # 报价侧审批记录与合同侧互不串号
        quote_instances = (
            db.query(ApprovalInstance)
            .filter(
                ApprovalInstance.entity_type == "QUOTE",
                ApprovalInstance.entity_id == quote.id,
            )
            .all()
        )
        assert len(quote_instances) == 1
        assert quote_instances[0].id != contract_instances[0].id
