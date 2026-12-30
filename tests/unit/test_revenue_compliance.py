# -*- coding: utf-8 -*-
"""IPO 收入确认合规 — 规则引擎 / 先备货禁确认 / 六单穿行红灯 / 租户隔离。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.services.revenue_compliance.constants import (
    FLAG_AMOUNT_MISMATCH,
    FLAG_CUTOFF_RISK,
    FLAG_MISSING_EVIDENCE,
    FLAG_PARTY_MISMATCH,
    FLAG_TIMELINE_ANOMALY,
    MODE_CUSTOMER_SIGN_OFF,
    MODE_FINAL_ACCEPTANCE,
    MODE_MILESTONE,
    MODE_OVER_TIME,
)
from app.services.revenue_compliance.helpers import (
    amount_exceeds_threshold,
    cutoff_window_for,
    in_any_cutoff_window,
    money,
    parse_milestone_splits,
    require_tenant_id,
    validate_milestone_splits,
)
from app.services.revenue_compliance.rule_engine import RevenueRuleEngine
from app.services.revenue_compliance.stocking_service import (
    PreContractStockingService,
)
from app.services.revenue_compliance.walkthrough_service import WalkthroughService
from app.services.revenue_compliance.export_service import (
    RevenueComplianceExportService,
)


# ---------- helpers ----------


def test_money_and_milestone_validation():
    assert money("1.005") == Decimal("1.01")
    ok, msg = validate_milestone_splits(
        [{"name": "设计", "ratio": 40}, {"name": "交付", "ratio": 60}]
    )
    assert ok and msg == "ok"
    bad, _ = validate_milestone_splits([{"name": "A", "ratio": 30}])
    assert not bad
    assert parse_milestone_splits('[{"name":"A","ratio":100}]')[0]["name"] == "A"


def test_cutoff_window_year_end():
    start, end = cutoff_window_for(date(2025, 12, 31))
    assert start == date(2025, 12, 25)
    assert end == date(2026, 1, 10)
    assert in_any_cutoff_window(date(2025, 12, 28), date(2025, 12, 30))
    assert amount_exceeds_threshold(Decimal("100"), Decimal("103"), Decimal("1"))


def test_require_tenant_id_rejects():
    with pytest.raises(HTTPException):
        require_tenant_id(SimpleNamespace(tenant_id=None))
    assert require_tenant_id(SimpleNamespace(tenant_id=7)) == 7


def _user(tid=1, uid=10):
    return SimpleNamespace(id=uid, tenant_id=tid)


def _contract(**kwargs):
    defaults = dict(
        id=100,
        tenant_id=1,
        contract_code="HT-001",
        status="SIGNED",
        project_id=50,
        customer_id=9,
        total_amount=Decimal("100000"),
        amount_with_tax=Decimal("113000"),
        tax_rate=Decimal("13"),
        signing_date=date(2025, 6, 1),
        received_amount=Decimal("0"),
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


# ---------- 4 种确认模式前置校验 ----------


def test_final_acceptance_requires_signed_contract_and_final():
    db = MagicMock()
    engine = RevenueRuleEngine(db)

    # 无合同
    db.query.return_value.filter.return_value.first.return_value = None
    # pre_contract block query also uses first()
    passed, errors, _ = engine.check_preconditions(
        1, 100, MODE_FINAL_ACCEPTANCE, project_id=50
    )
    assert not passed
    assert any("合同" in e for e in errors)


def _chain_query(first_value=None):
    """可链式 .filter().filter().first() 的查询 mock。"""
    mq = MagicMock()
    chain = MagicMock()
    chain.filter.return_value = chain
    chain.order_by.return_value = chain
    chain.first.return_value = first_value
    chain.all.return_value = []
    mq.filter.return_value = chain
    return mq


def _model_key(model) -> str:
    return getattr(model, "__tablename__", "") or getattr(model, "__name__", str(model))


def test_final_acceptance_pass_when_signed_and_final_ok():
    db = MagicMock()
    engine = RevenueRuleEngine(db)
    contract = _contract()
    final = SimpleNamespace(
        id=1,
        order_no="ACC-1",
        status="PASSED",
        overall_result="PASSED",
        customer_signed_at=datetime(2025, 8, 1),
        is_officially_completed=True,
        acceptance_type="FINAL",
    )
    engine._find_final_acceptance = MagicMock(return_value=final)

    def q(model):
        key = _model_key(model)
        if "pre_contract" in key:
            return _chain_query(None)
        if key == "contracts" or key == "Contract":
            return _chain_query(contract)
        return _chain_query(None)

    db.query.side_effect = q
    passed, errors, detail = engine.check_preconditions(
        1, 100, MODE_FINAL_ACCEPTANCE, project_id=50
    )
    assert passed, errors
    assert detail["contract_signed"] is True


def test_customer_sign_off_requires_shipment():
    db = MagicMock()
    engine = RevenueRuleEngine(db)
    contract = _contract()

    def q(model):
        key = _model_key(model)
        if "pre_contract" in key:
            return _chain_query(None)
        if key == "contracts" or key == "Contract":
            return _chain_query(contract)
        return _chain_query(None)

    db.query.side_effect = q
    engine._find_signed_shipment = MagicMock(return_value=None)
    passed, errors, _ = engine.check_preconditions(
        1, 100, MODE_CUSTOMER_SIGN_OFF, project_id=50
    )
    assert not passed
    assert any("签收" in e for e in errors)

    ship = SimpleNamespace(
        id=1,
        shipment_no="SHP-1",
        status="CUSTOMER_SIGNED",
        ship_date=date(2025, 7, 1),
        signed_at=datetime(2025, 7, 3),
    )
    engine._find_signed_shipment = MagicMock(return_value=ship)
    passed2, errors2, _ = engine.check_preconditions(
        1, 100, MODE_CUSTOMER_SIGN_OFF, project_id=50
    )
    assert passed2, errors2


def test_milestone_and_over_time_preconditions():
    db = MagicMock()
    engine = RevenueRuleEngine(db)
    contract = _contract()

    def q(model):
        key = _model_key(model)
        if "pre_contract" in key:
            return _chain_query(None)
        if key == "contracts" or key == "Contract":
            return _chain_query(contract)
        return _chain_query(None)

    db.query.side_effect = q
    rule = SimpleNamespace(
        milestone_splits_json='[{"name":"设计","ratio":50},{"name":"交付","ratio":50}]'
    )
    passed, errors, _ = engine.check_preconditions(
        1, 100, MODE_MILESTONE, project_id=50, rule=rule
    )
    assert not passed
    assert any("milestone_name" in e for e in errors)

    passed2, errors2, _ = engine.check_preconditions(
        1,
        100,
        MODE_MILESTONE,
        project_id=50,
        milestone_name="设计",
        rule=rule,
    )
    assert passed2, errors2

    passed3, errors3, _ = engine.check_preconditions(
        1, 100, MODE_OVER_TIME, project_id=50
    )
    assert not passed3
    passed4, errors4, _ = engine.check_preconditions(
        1, 100, MODE_OVER_TIME, project_id=50, progress_pct=Decimal("40")
    )
    assert passed4, errors4


# ---------- 先备货禁确认与补签闭环 ----------


def test_pre_contract_blocks_revenue_and_link_clears():
    db = MagicMock()
    svc = PreContractStockingService(db)
    user = _user(uid=1)
    approver = 2

    with patch(
        "app.services.revenue_compliance.stocking_service.generate_sequential_no",
        return_value="PCS-260101-001",
    ):
        row_holder = {}

        def add(obj):
            row_holder["row"] = obj
            obj.id = 1

        db.add.side_effect = add
        db.commit = MagicMock()
        db.refresh = MagicMock()

        created = svc.create_special_approval(
            user,
            special_reason="客户催货",
            estimated_amount=Decimal("50000"),
            approver_id=approver,
            expected_contract_date=date.today() + timedelta(days=30),
            project_id=50,
        )
        assert created.revenue_blocked is True
        assert created.applicant_id == 1
        assert created.approver_id == 2

    # 申请人不可作审批人
    with pytest.raises(HTTPException):
        svc.create_special_approval(
            user,
            special_reason="x",
            estimated_amount=Decimal("1"),
            approver_id=user.id,
            expected_contract_date=date.today() + timedelta(days=1),
        )

    # 补签闭环
    stocking = SimpleNamespace(
        id=1,
        tenant_id=1,
        project_id=50,
        first_action_date=date(2025, 5, 1),
        status="APPROVED",
        revenue_blocked=True,
        is_overdue=True,
        contract_id=None,
        actual_contract_date=None,
        days_to_contract=None,
    )
    contract = _contract(signing_date=date(2025, 6, 15))

    def q(model):
        mq = MagicMock()
        if "PreContract" in str(model):
            mq.filter.return_value.first.return_value = stocking
        elif "Contract" in str(model):
            mq.filter.return_value.first.return_value = contract
        else:
            mq.filter.return_value.first.return_value = None
        return mq

    db.query.side_effect = q
    linked = svc.link_contract(_user(), 1, 100)
    assert linked.status == "CONTRACTED"
    assert linked.revenue_blocked is False
    assert linked.days_to_contract == 45


def test_rule_engine_blocks_when_pre_contract_open():
    db = MagicMock()
    engine = RevenueRuleEngine(db)
    block = SimpleNamespace(stocking_no="PCS-1")
    contract = _contract(status="DRAFT")

    def q(model):
        key = _model_key(model)
        if "pre_contract" in key:
            return _chain_query(block)
        if key == "contracts" or key == "Contract":
            return _chain_query(contract)
        return _chain_query(None)

    db.query.side_effect = q
    engine._find_final_acceptance = MagicMock(return_value=None)
    passed, errors, detail = engine.check_preconditions(
        1, 100, MODE_FINAL_ACCEPTANCE, project_id=50
    )
    assert not passed
    assert any("禁止收入确认" in e for e in errors)
    assert detail.get("pre_contract_block") == "PCS-1"


# ---------- 六单穿行 5 类红灯 ----------


def test_walkthrough_five_red_flag_types():
    db = MagicMock()
    svc = WalkthroughService(db)
    contract = _contract(
        status="SIGNED",
        signing_date=date(2025, 8, 1),  # 晚于发货 → 先货后签
        amount_with_tax=Decimal("100000"),
        received_amount=Decimal("0"),
    )
    customer = SimpleNamespace(
        id=9, customer_name="甲方科技有限公司", tenant_id=1
    )
    shipment = SimpleNamespace(
        id=1,
        shipment_no="SHP-1",
        ship_date=date(2025, 7, 1),
        signed_at=datetime(2025, 6, 20),  # 早于发货 → 倒签
        status="CUSTOMER_SIGNED",
        signed_by_name="个人",
    )
    # 无验收 / 无发票 / 无回款 → 缺证
    invoice = SimpleNamespace(
        id=1,
        invoice_code="INV-1",
        total_amount=Decimal("80000"),
        amount=Decimal("80000"),
        issue_date=date(2025, 9, 1),
        buyer_name="第三方贸易公司",  # 主体不一致
        contract_id=100,
    )

    def q(model):
        mq = MagicMock()
        name = str(model)
        tab = getattr(model, "__tablename__", "")
        if "Contract" in name and "Pre" not in name:
            mq.filter.return_value.first.return_value = contract
            chain = mq.filter.return_value
            chain.order_by.return_value.limit.return_value.all.return_value = [
                contract
            ]
            chain.order_by.return_value.first.return_value = contract
            return mq
        if "Customer" in name:
            mq.filter.return_value.first.return_value = customer
            return mq
        if "Shipment" in name:
            chain = mq.filter.return_value
            chain.order_by.return_value.first.return_value = shipment
            return mq
        if "Acceptance" in name:
            chain = mq.filter.return_value
            chain.order_by.return_value.first.return_value = None
            return mq
        if "Invoice" in name:
            mq.filter.return_value.all.return_value = [invoice]
            return mq
        if "ProjectPayment" in name or "payment_plan" in tab:
            mq.filter.return_value.all.return_value = []
            return mq
        if "FinanceVoucher" in name or "finance_voucher" in tab:
            chain = mq.filter.return_value
            chain.order_by.return_value.first.return_value = None
            return mq
        if "RevenueRecognition" in name:
            mq.filter.return_value.all.return_value = []
            return mq
        mq.filter.return_value.first.return_value = None
        mq.filter.return_value.all.return_value = []
        return mq

    db.query.side_effect = q

    with patch.object(
        RevenueRuleEngine, "scan_cutoff_risks", return_value=[]
    ):
        chain = svc._build_chain(1, contract, as_of=date(2025, 12, 28))

    flags = {f["flag"] for f in chain["red_flags"]}
    assert FLAG_MISSING_EVIDENCE in flags
    assert FLAG_TIMELINE_ANOMALY in flags
    assert FLAG_AMOUNT_MISMATCH in flags
    assert FLAG_PARTY_MISMATCH in flags
    # 临界期 12/28 落在年末窗口 → 截止性
    assert FLAG_CUTOFF_RISK in flags or any(
        "临界" in (f.get("message") or "") for f in chain["red_flags"]
    )


# ---------- 导出 ----------


def test_export_pack_formats():
    db = MagicMock()
    svc = RevenueComplianceExportService(db)
    user = _user()

    empty_q = MagicMock()
    empty_q.filter.return_value = empty_q
    empty_q.order_by.return_value.all.return_value = []
    empty_q.all.return_value = []
    db.query.return_value = empty_q

    with patch.object(
        WalkthroughService, "list_walkthroughs", return_value=[]
    ), patch.object(RevenueRuleEngine, "scan_cutoff_risks", return_value=[]):
        content, media, name = svc.export(user, fmt="json")
        assert "IPO" in content or "revenue_summary" in content
        assert "json" in media
        content2, media2, _ = svc.export(user, fmt="csv")
        assert "收入确认" in content2 or "record_no" in content2
        content3, media3, _ = svc.export(user, fmt="markdown")
        assert "六单穿行" in content3
        assert "markdown" in media3


# ---------- 跨租户隔离 ----------


def test_tenant_isolation_rejects_cross_tenant_contract():
    db = MagicMock()
    engine = RevenueRuleEngine(db)
    # 合同查询按 tenant_id 过滤后为空
    def q(model):
        mq = MagicMock()
        filt = MagicMock()
        filt.filter.return_value = filt
        filt.first.return_value = None
        mq.filter.return_value = filt
        return mq

    db.query.side_effect = q
    with pytest.raises(HTTPException) as ei:
        engine.create_recognition(
            _user(tid=2),
            contract_id=100,
            recognized_amount=Decimal("1000"),
        )
    assert ei.value.status_code == 404


def test_stocking_get_respects_tenant():
    db = MagicMock()
    svc = PreContractStockingService(db)
    db.query.return_value.filter.return_value.first.return_value = None
    with pytest.raises(HTTPException) as ei:
        svc._get(99, 1)
    assert ei.value.status_code == 404
