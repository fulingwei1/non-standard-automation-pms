# -*- coding: utf-8 -*-
"""
关联方管控服务单元测试

覆盖：关联方认定、公允性偏差门禁、回避表决、资金占用红线阻断、
母子公司往来对账、多租户隔离。
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models.related_party_control import FundOccupationAlert
from app.models.tenant import Tenant
from app.services.related_party_control_service import RelatedPartyControlService


@pytest.fixture
def tenant_a(db_session):
    t = Tenant(tenant_code="RPC-A", tenant_name="租户A", status="ACTIVE")
    db_session.add(t)
    db_session.commit()
    db_session.refresh(t)
    return t


@pytest.fixture
def tenant_b(db_session):
    t = Tenant(tenant_code="RPC-B", tenant_name="租户B", status="ACTIVE")
    db_session.add(t)
    db_session.commit()
    db_session.refresh(t)
    return t


@pytest.fixture
def svc_a(db_session, tenant_a):
    return RelatedPartyControlService(db_session, tenant_id=tenant_a.id, actor_id=1)


@pytest.fixture
def svc_b(db_session, tenant_b):
    return RelatedPartyControlService(db_session, tenant_id=tenant_b.id, actor_id=2)


def _party_payload(**overrides):
    data = {
        "party_name": "金凯博电子有限公司",
        "unified_social_credit_code": "91440300MA5XXXX001",
        "relation_type": "母子公司",
        "recognition_date": date(2025, 1, 1),
        "status": "ACTIVE",
        "penetration_note": "母公司持股 100%",
        "is_controlling_shareholder": False,
    }
    data.update(overrides)
    return data


class TestRelatedPartyRecognition:
    def test_create_and_review(self, svc_a, db_session):
        party = svc_a.create_related_party(_party_payload())
        assert party.id is not None
        assert party.tenant_id == svc_a.tenant_id

        review = svc_a.create_review(
            {
                "related_party_id": party.id,
                "review_year": 2025,
                "review_period": "Q1",
                "review_date": date(2025, 3, 31),
                "review_result": "CONFIRMED",
                "findings": "无新增关联方",
            }
        )
        assert review.related_party_id == party.id

        logs, total = svc_a.list_audit_logs(party.id, 0, 10)
        assert total >= 1
        assert logs[0].action == "CREATE"

    def test_invalid_relation_type(self, svc_a):
        with pytest.raises(HTTPException) as exc:
            svc_a.create_related_party(_party_payload(relation_type="无效类型"))
        assert exc.value.status_code == 400


class TestFairnessGate:
    def test_variance_triggers_graded_approval(self, svc_a):
        party = svc_a.create_related_party(_party_payload())
        txn = svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联采购",
                "contract_no": "CT-001",
                "amount_tax_incl": Decimal("113000"),
                "amount_tax_excl": Decimal("100000"),
                "pricing_basis": "市场公开价",
                "comparable_avg_price": Decimal("80000"),  # +25% 偏差
                "transaction_date": date(2025, 6, 1),
            }
        )
        assert txn.requires_graded_approval is True
        assert txn.approval_level == "CFO"
        assert txn.status == "PENDING_APPROVAL"
        assert abs(Decimal(str(txn.price_variance_pct))) > Decimal("10")

    def test_cannot_approve_without_recusal_record(self, svc_a):
        party = svc_a.create_related_party(_party_payload())
        txn = svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联销售",
                "amount_tax_incl": Decimal("6000000"),
                "amount_tax_excl": Decimal("6000000"),
                "pricing_basis": "第三方可比价",
                "comparable_avg_price": Decimal("6000000"),
                "transaction_date": date(2025, 6, 1),
            }
        )
        assert txn.requires_graded_approval is True
        assert txn.approval_level == "BOARD"
        with pytest.raises(HTTPException) as exc:
            svc_a.approve_transaction(txn.id, approval_passed=True, recused_approvers=None)
        assert "回避表决" in exc.value.detail

    def test_approve_with_recusal_then_settle(self, svc_a):
        party = svc_a.create_related_party(_party_payload())
        txn = svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联采购",
                "amount_tax_incl": Decimal("120000"),
                "amount_tax_excl": Decimal("100000"),
                "pricing_basis": "成本加成率",
                "comparable_avg_price": Decimal("80000"),
                "transaction_date": date(2025, 6, 1),
            }
        )
        with pytest.raises(HTTPException):
            svc_a.settle_transaction(txn.id)

        approved = svc_a.approve_transaction(
            txn.id,
            approval_passed=True,
            recused_approvers=[{"user_id": 9, "reason": "关联董事回避"}],
        )
        assert approved.status == "APPROVED"
        assert approved.approval_passed is True
        assert "关联董事回避" in (approved.recused_approvers or "")

        settled = svc_a.settle_transaction(txn.id)
        assert settled.status == "SETTLED"
        assert settled.settled is True

    def test_mark_approved_blocked_without_gate(self, svc_a):
        party = svc_a.create_related_party(_party_payload())
        txn = svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联租赁",
                "amount_tax_incl": Decimal("150000"),
                "amount_tax_excl": Decimal("150000"),
                "pricing_basis": "市场公开价",
                "comparable_avg_price": Decimal("100000"),
                "transaction_date": date(2025, 6, 1),
            }
        )
        with pytest.raises(HTTPException) as exc:
            svc_a.mark_approved_without_gate(txn.id)
        assert "不得标记为 APPROVED" in exc.value.detail


class TestFundOccupationRedLine:
    def test_block_non_operating_create(self, svc_a, db_session):
        party = svc_a.create_related_party(
            _party_payload(
                party_name="控股股东甲",
                relation_type="控股股东",
                is_controlling_shareholder=True,
                unified_social_credit_code="91440300MA5CTRL001",
            )
        )
        with pytest.raises(HTTPException) as exc:
            svc_a.create_fund_ledger(
                {
                    "from_entity": "母公司",
                    "to_entity": "控股股东甲",
                    "business_nature": "资金拆借",
                    "amount": Decimal("500000"),
                    "start_date": date(2025, 1, 1),
                    "related_party_id": party.id,
                    "is_non_operating": False,
                }
            )
        assert exc.value.status_code == 400
        assert "红线" in exc.value.detail

        alerts = (
            db_session.query(FundOccupationAlert)
            .filter(FundOccupationAlert.tenant_id == svc_a.tenant_id)
            .all()
        )
        assert len(alerts) >= 1
        assert alerts[0].blocked is True
        assert alerts[0].alert_type == "FUND_OCCUPATION_CREATE_BLOCK"

    def test_block_explicit_non_operating_flag(self, svc_a):
        with pytest.raises(HTTPException) as exc:
            svc_a.create_fund_ledger(
                {
                    "from_entity": "母公司",
                    "to_entity": "金凯博电子",
                    "business_nature": "代收代付",
                    "amount": Decimal("10000"),
                    "start_date": date(2025, 1, 1),
                    "is_non_operating": True,
                }
            )
        assert "资金占用红线" in exc.value.detail

    def test_operating_internal_purchase_allowed(self, svc_a):
        ledger = svc_a.create_fund_ledger(
            {
                "from_entity": "母公司",
                "to_entity": "金凯博自动化",
                "business_nature": "内部采购",
                "amount": Decimal("200000"),
                "start_date": date(2025, 2, 1),
                "end_date": date.today() + timedelta(days=30),
            }
        )
        assert ledger.status == "OPEN"
        assert Decimal(str(ledger.balance)) == Decimal("200000")

        settled = svc_a.settle_fund_ledger(ledger.id, Decimal("50000"), note="首期清偿")
        assert settled.status == "PARTIAL"
        assert Decimal(str(settled.balance)) == Decimal("150000")

    def test_overdue_marks_red(self, svc_a, db_session):
        ledger = svc_a.create_fund_ledger(
            {
                "from_entity": "费思泰克",
                "to_entity": "新金玖",
                "business_nature": "费用分摊",
                "amount": Decimal("80000"),
                "start_date": date(2024, 1, 1),
                "end_date": date.today() - timedelta(days=1),
            }
        )
        assert ledger.status == "OVERDUE"
        count = svc_a.refresh_overdue_flags()
        assert count >= 0
        alerts, total = svc_a.list_alerts(0, 20)
        assert total >= 1
        assert any(a.alert_type == "OVERDUE_BALANCE" for a in alerts)


class TestTenantIsolation:
    def test_parties_isolated(self, svc_a, svc_b):
        pa = svc_a.create_related_party(
            _party_payload(party_name="租户A关联方", unified_social_credit_code="A001")
        )
        pb = svc_b.create_related_party(
            _party_payload(party_name="租户B关联方", unified_social_credit_code="B001")
        )
        items_a, total_a = svc_a.list_related_parties(None, None, 0, 50)
        items_b, total_b = svc_b.list_related_parties(None, None, 0, 50)
        assert total_a == 1
        assert total_b == 1
        assert items_a[0].id == pa.id
        assert items_b[0].id == pb.id

        with pytest.raises(HTTPException) as exc:
            svc_a.get_related_party(pb.id)
        assert exc.value.status_code == 404

    def test_transactions_and_ledgers_isolated(self, svc_a, svc_b):
        pa = svc_a.create_related_party(
            _party_payload(party_name="A方", unified_social_credit_code="ISOA")
        )
        svc_a.create_transaction(
            {
                "related_party_id": pa.id,
                "transaction_type": "关联销售",
                "amount_tax_incl": Decimal("1000"),
                "amount_tax_excl": Decimal("1000"),
                "pricing_basis": "市场公开价",
                "transaction_date": date(2025, 1, 1),
            }
        )
        svc_a.create_fund_ledger(
            {
                "from_entity": "母公司",
                "to_entity": "金凯博电子",
                "business_nature": "内部销售",
                "amount": Decimal("3000"),
                "start_date": date(2025, 1, 1),
            }
        )
        tx_b, tb = svc_b.list_transactions(None, None, 0, 50)
        ld_b, lb = svc_b.list_fund_ledgers(None, None, 0, 50)
        assert tb == 0
        assert lb == 0
        assert tx_b == []
        assert ld_b == []


class TestExportsAndDisclosure:
    def test_exports_json_csv(self, svc_a):
        party = svc_a.create_related_party(
            _party_payload(unified_social_credit_code="EXP001")
        )
        svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联采购",
                "amount_tax_incl": Decimal("1100"),
                "amount_tax_excl": Decimal("1000"),
                "pricing_basis": "市场公开价",
                "comparable_avg_price": Decimal("1000"),
                "transaction_date": date(2025, 5, 1),
            }
        )
        content, name = svc_a.export_related_parties("json")
        assert "金凯博" in content
        assert name.endswith(".json")
        csv_content, csv_name = svc_a.export_fairness_table("csv")
        assert "price_variance_pct" in csv_content
        assert csv_name.endswith(".csv")
        fund_json, _ = svc_a.export_fund_ledgers("json")
        assert fund_json.startswith("[")

    def test_disclosure_summary(self, svc_a):
        party = svc_a.create_related_party(
            _party_payload(unified_social_credit_code="DIS001")
        )
        txn = svc_a.create_transaction(
            {
                "related_party_id": party.id,
                "transaction_type": "关联销售",
                "amount_tax_incl": Decimal("10000"),
                "amount_tax_excl": Decimal("10000"),
                "pricing_basis": "市场公开价",
                "transaction_date": date(2025, 5, 1),
            }
        )
        svc_a.approve_transaction(txn.id, True, recused_approvers=[])
        summary = svc_a.disclosure_summary(
            total_sales=Decimal("100000"), total_purchase=Decimal("100000")
        )
        assert any(i["related_party_name"] == party.party_name for i in summary)
        type_row = next(i for i in summary if i.get("transaction_type") == "关联销售")
        assert type_row["ratio_pct"] == Decimal("10.00")
