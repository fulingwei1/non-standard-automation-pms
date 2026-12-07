# -*- coding: utf-8 -*-
"""
场景1：销售线索 → 商机 → 报价 → 合同 → 回款 完整流程

测试完整的销售业务闭环，验证各阶段状态流转和数据传递。

按当前模型重写（原用例假设的字段大多已不存在）：

- Lead：没有 contact_person / probability / estimated_amount / product_interest /
  qualified_date / created_by；对应字段是 contact_name / priority_score / demand_summary / owner_id。
  状态取 LeadStatusEnum（NEW/CONTACTED/QUALIFIED/CONVERTED/INVALID/LOST），没有 QUALIFYING。
- Quote：必填 opportunity_id 与 customer_id，金额在 QuoteVersion 上（total_price / total_amount
  是委托到 current_version 的属性），没有 created_by / version / parent_id / approved_by；
  状态取 QuoteStatusEnum（DRAFT/SUBMITTED/APPROVED/REJECTED/ACCEPTED/EXPIRED）。
- Contract：必填 contract_name / contract_type，日期是 signing_date（signed_date 只是别名），
  没有 contract_date / created_by / signed_by；quote_id 指向 quote_versions.id。
- Invoice：必填 contract_id，没有 customer_id / created_by；invoice_date 是 issue_date 的别名，
  invoice_type 取 InvoiceTypeEnum（VAT/SPECIAL/COMMERCIAL），不再用预付/发货/验收阶段名。

所有对象只 flush()、不 commit()：db_session 只回滚未提交的更改，commit() 过的数据会留到
会话结束并撞唯一键（customers.customer_code 等）。
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.models.project import Customer
from app.models.sales.contracts import Contract
from app.models.sales.invoices import Invoice
from app.models.sales.leads import Lead, Opportunity
from app.models.sales.quotes import Quote, QuoteVersion


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def _customer(db: Session) -> Customer:
    customer = Customer(
        customer_code=f"CUST-SALES-{_suffix()}",
        customer_name="测试销售客户",
        contact_person="张经理",
        contact_phone="13800138000",
        status="ACTIVE",
    )
    db.add(customer)
    db.flush()
    return customer


def _lead(db: Session, **extra) -> Lead:
    lead = Lead(
        lead_code=f"LEAD-{_suffix()}",
        customer_name="测试销售客户",
        contact_name="张经理",
        contact_phone="13800138000",
        owner_id=1,
        **extra,
    )
    db.add(lead)
    db.flush()
    return lead


def _opportunity(db: Session, *, customer: Customer, lead: Lead = None, **extra) -> Opportunity:
    opportunity = Opportunity(
        opp_code=f"OPP-{_suffix()}",
        customer_id=customer.id,
        lead_id=lead.id if lead else None,
        opp_name="自动化生产线项目",
        owner_id=1,
        **extra,
    )
    db.add(opportunity)
    db.flush()
    return opportunity


def _quote(
    db: Session,
    *,
    customer: Customer,
    opportunity: Opportunity,
    total_price: Decimal,
    status: str = "DRAFT",
    version_no: str = "1",
    **extra,
) -> tuple[Quote, QuoteVersion]:
    """创建报价 + 首个版本，并把 current_version 指向它。"""
    quote = Quote(
        quote_code=f"QT-{_suffix()}",
        opportunity_id=opportunity.id,
        customer_id=customer.id,
        status=status,
        owner_id=1,
        **extra,
    )
    db.add(quote)
    db.flush()

    version = QuoteVersion(
        quote_id=quote.id,
        version_no=version_no,
        status=status,
        total_price=total_price,
        created_by=1,
    )
    db.add(version)
    db.flush()

    quote.current_version = version
    db.flush()
    return quote, version


def _contract(
    db: Session,
    *,
    customer: Customer,
    total_amount: Decimal,
    status: str = "DRAFT",
    quote_version: QuoteVersion = None,
    **extra,
) -> Contract:
    contract = Contract(
        contract_code=f"CT-{_suffix()}",
        contract_name="自动化生产线销售合同",
        contract_type="sales",
        customer_id=customer.id,
        quote_id=quote_version.id if quote_version else None,
        total_amount=total_amount,
        status=status,
        sales_owner_id=1,
        **extra,
    )
    db.add(contract)
    db.flush()
    return contract


def _invoice(db: Session, *, contract: Contract, **extra) -> Invoice:
    invoice = Invoice(
        invoice_code=f"INV-{_suffix()}",
        contract_id=contract.id,
        **extra,
    )
    db.add(invoice)
    db.flush()
    return invoice


class TestLeadToPaymentFlow:
    """销售完整流程测试"""

    @pytest.fixture
    def sales_customer(self, db_session: Session):
        """创建测试客户"""
        return _customer(db_session)

    def test_01_create_lead_from_inquiry(self, db_session: Session):
        """测试1：从客户咨询创建销售线索"""
        lead = _lead(
            db_session,
            source="WEB",
            status="NEW",
            demand_summary="自动化生产线",
            priority_score=30,
        )
        db_session.flush()

        assert lead.id is not None
        assert lead.status == "NEW"
        assert lead.priority_score == 30
        assert lead.contact_name == "张经理"

    def test_02_qualify_lead_and_convert_to_opportunity(self, db_session: Session):
        """测试2：线索资格审查并转化为商机"""
        customer = _customer(db_session)
        lead = _lead(db_session, source="REFERRAL", status="NEW")
        db_session.flush()

        # 资格审查通过
        lead.status = "QUALIFIED"
        db_session.flush()

        # 转化为商机（成交概率与预估金额记在商机上）
        opportunity = _opportunity(
            db_session,
            customer=customer,
            lead=lead,
            stage="QUALIFICATION",
            probability=60,
            est_amount=Decimal("500000.00"),
        )
        db_session.flush()

        assert lead.status == "QUALIFIED"
        assert opportunity.lead_id == lead.id
        assert opportunity.probability == 60

    def test_03_create_quote_from_opportunity(
        self, db_session: Session, sales_customer: Customer
    ):
        """测试3：从商机创建报价单"""
        opportunity = _opportunity(db_session, customer=sales_customer)
        quote, version = _quote(
            db_session,
            customer=sales_customer,
            opportunity=opportunity,
            total_price=Decimal("520000.00"),
            status="DRAFT",
            valid_until=date.today() + timedelta(days=30),
        )
        db_session.flush()

        assert quote.id is not None
        assert quote.status == "DRAFT"
        assert quote.opportunity_id == opportunity.id
        assert version.total_price == Decimal("520000.00")
        assert quote.total_amount == Decimal("520000.00")

    def test_04_submit_and_approve_quote(self, db_session: Session, sales_customer: Customer):
        """测试4：提交报价并审批"""
        opportunity = _opportunity(db_session, customer=sales_customer)
        quote, version = _quote(
            db_session,
            customer=sales_customer,
            opportunity=opportunity,
            total_price=Decimal("480000.00"),
            status="DRAFT",
            valid_until=date.today(),
        )
        db_session.flush()

        # 提交审批
        quote.status = "SUBMITTED"
        version.status = "SUBMITTED"
        db_session.flush()

        # 审批通过（审批人记在版本上）
        quote.status = "APPROVED"
        version.status = "APPROVED"
        version.approved_by = 1
        version.approved_at = datetime.now()
        db_session.flush()

        assert quote.status == "APPROVED"
        assert version.approved_by is not None
        assert version.approved_at is not None

    def test_05_convert_quote_to_contract(self, db_session: Session, sales_customer: Customer):
        """测试5：报价转合同"""
        opportunity = _opportunity(db_session, customer=sales_customer)
        # 先创建已批准的报价
        quote, version = _quote(
            db_session,
            customer=sales_customer,
            opportunity=opportunity,
            total_price=Decimal("500000.00"),
            status="APPROVED",
        )
        db_session.flush()

        # 创建合同（quote_id 指向报价版本）
        contract = _contract(
            db_session,
            customer=sales_customer,
            quote_version=version,
            total_amount=Decimal("500000.00"),
            status="DRAFT",
            payment_terms="预付30%，发货前30%，验收后40%",
        )
        db_session.flush()

        # 报价状态更新为已接受
        quote.status = "ACCEPTED"
        db_session.flush()

        assert contract.id is not None
        assert contract.quote_id == version.id
        assert quote.status == "ACCEPTED"

    def test_06_sign_contract(self, db_session: Session, sales_customer: Customer):
        """测试6：合同签署"""
        contract = _contract(
            db_session,
            customer=sales_customer,
            total_amount=Decimal("450000.00"),
            status="DRAFT",
        )
        db_session.flush()

        # 签署合同
        contract.status = "SIGNED"
        contract.signing_date = date.today()
        db_session.flush()

        assert contract.status == "SIGNED"
        assert contract.signing_date is not None

    def test_07_create_invoice_from_contract(self, db_session: Session, sales_customer: Customer):
        """测试7：从合同创建发票"""
        # 创建已签署的合同
        contract = _contract(
            db_session,
            customer=sales_customer,
            total_amount=Decimal("600000.00"),
            status="SIGNED",
            signing_date=date.today(),
        )
        db_session.flush()

        # 创建发票（预付款30%）
        invoice = _invoice(
            db_session,
            contract=contract,
            invoice_type="VAT",
            amount=Decimal("180000.00"),  # 30%预付
            tax_rate=Decimal("0.13"),
            tax_amount=Decimal("23400.00"),
            total_amount=Decimal("203400.00"),
            status="ISSUED",
            issue_date=date.today(),
        )
        db_session.flush()

        assert invoice.id is not None
        assert invoice.invoice_type == "VAT"
        assert invoice.amount == Decimal("180000.00")
        assert invoice.contract_id == contract.id

    def test_08_record_payment_receipt(self, db_session: Session, sales_customer: Customer):
        """测试8：登记回款"""
        contract = _contract(
            db_session,
            customer=sales_customer,
            total_amount=Decimal("600000.00"),
            status="SIGNED",
        )
        # 创建发票
        invoice = _invoice(
            db_session,
            contract=contract,
            invoice_type="VAT",
            total_amount=Decimal("203400.00"),
            status="ISSUED",
            issue_date=date.today(),
        )
        db_session.flush()

        # 登记回款
        invoice.paid_amount = Decimal("203400.00")
        invoice.paid_date = date.today()
        invoice.status = "PAID"
        db_session.flush()

        assert invoice.status == "PAID"
        assert invoice.paid_amount == invoice.total_amount

    def test_09_complete_payment_flow(self, db_session: Session, sales_customer: Customer):
        """测试9：完整回款流程（预付+发货款+尾款）"""
        # 创建合同
        contract = _contract(
            db_session,
            customer=sales_customer,
            total_amount=Decimal("1000000.00"),
            status="SIGNED",
        )
        db_session.flush()

        # 三张发票按金额区分阶段（阶段名当前不在 invoice_type 上）
        inv1 = _invoice(
            db_session,
            contract=contract,
            invoice_type="VAT",
            amount=Decimal("300000.00"),  # 预付款30%
            total_amount=Decimal("339000.00"),
            status="PAID",
            paid_amount=Decimal("339000.00"),
        )
        inv2 = _invoice(
            db_session,
            contract=contract,
            invoice_type="VAT",
            amount=Decimal("300000.00"),  # 发货款30%
            total_amount=Decimal("339000.00"),
            status="PAID",
            paid_amount=Decimal("339000.00"),
        )
        inv3 = _invoice(
            db_session,
            contract=contract,
            invoice_type="VAT",
            amount=Decimal("400000.00"),  # 验收款40%
            total_amount=Decimal("452000.00"),
            status="PAID",
            paid_amount=Decimal("452000.00"),
        )
        db_session.flush()

        # 验证总回款
        total_paid = inv1.paid_amount + inv2.paid_amount + inv3.paid_amount
        expected_total = Decimal("1000000.00") * Decimal("1.13")
        assert total_paid == expected_total
        assert len({inv1.invoice_code, inv2.invoice_code, inv3.invoice_code}) == 3

    def test_10_verify_sales_funnel_conversion_rate(
        self, db_session: Session, sales_customer: Customer
    ):
        """测试10：验证销售漏斗转化率"""
        # 创建5个线索
        leads = [_lead(db_session, status="NEW") for _ in range(5)]
        db_session.flush()

        # 2个转化为商机（40%转化率）
        leads[0].status = "QUALIFIED"
        leads[1].status = "QUALIFIED"

        # 1个转化为报价（20%转化率）
        opportunity = _opportunity(db_session, customer=sales_customer)
        quote, _version = _quote(
            db_session,
            customer=sales_customer,
            opportunity=opportunity,
            total_price=Decimal("300000.00"),
            status="APPROVED",
            valid_until=date.today(),
        )

        # 1个转化为合同（20%转化率）
        contract = _contract(
            db_session,
            customer=sales_customer,
            total_amount=Decimal("300000.00"),
            status="SIGNED",
            quote_version=_version,
        )
        db_session.flush()

        # 验证转化率
        qualified_count = sum(1 for lead in leads if lead.status == "QUALIFIED")
        assert qualified_count == 2  # 40% conversion rate
        assert quote.status == "APPROVED"
        assert contract.status == "SIGNED"

    def test_11_handle_quote_rejection_and_revision(
        self, db_session: Session, sales_customer: Customer
    ):
        """测试11：处理报价被拒和修订（修订走 QuoteVersion）"""
        opportunity = _opportunity(db_session, customer=sales_customer)

        # 创建初始报价（v1 被拒）
        quote, quote_v1 = _quote(
            db_session,
            customer=sales_customer,
            opportunity=opportunity,
            total_price=Decimal("550000.00"),
            status="REJECTED",
            version_no="1",
        )
        db_session.flush()

        # 创建修订版报价
        quote_v2 = QuoteVersion(
            quote_id=quote.id,
            version_no="2",
            status="APPROVED",
            total_price=Decimal("480000.00"),  # 降价
            created_by=1,
        )
        db_session.add(quote_v2)
        db_session.flush()

        quote.current_version = quote_v2
        quote.status = "APPROVED"
        db_session.flush()

        assert quote_v1.status == "REJECTED"
        assert quote_v2.version_no == "2"
        assert quote.total_amount == Decimal("480000.00")
        assert quote.total_amount < quote_v1.total_price

    def test_12_track_sales_cycle_time(self, db_session: Session, sales_customer: Customer):
        """测试12：跟踪销售周期时间"""
        # 记录各阶段时间戳
        lead_created = datetime.now() - timedelta(days=60)
        opportunity_created = datetime.now() - timedelta(days=45)
        quote_created = datetime.now() - timedelta(days=30)
        contract_signed = datetime.now() - timedelta(days=15)
        payment_received = datetime.now()

        # 计算各阶段耗时
        lead_to_opportunity = (opportunity_created - lead_created).days
        opportunity_to_quote = (quote_created - opportunity_created).days
        quote_to_contract = (contract_signed - quote_created).days
        contract_to_payment = (payment_received - contract_signed).days
        total_cycle = (payment_received - lead_created).days

        # 验证周期时间合理性
        assert lead_to_opportunity == 15  # 线索到商机
        assert opportunity_to_quote == 15  # 商机到报价
        assert quote_to_contract == 15  # 报价到合同
        assert contract_to_payment == 15  # 合同到回款
        assert total_cycle == 60  # 总周期
