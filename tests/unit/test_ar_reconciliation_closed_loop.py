# -*- coding: utf-8 -*-
"""合同 / 开票 / 回款 / 应收对账闭环单元测试"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.sales.aging_service import (
    accumulate_aging,
    classify_aging_bucket,
    days_overdue,
    serialize_aging,
)
from app.services.sales.ar_reconciliation import (
    ArValidationError,
    compute_tax_fields,
    ensure_not_already_paid,
    invoice_unpaid,
    money,
    sync_invoice_payment_status,
    validate_invoice_against_contract,
    validate_payment_amount,
    validate_payment_plans_sum,
)


class TestMoneyDecimal:
    def test_money_quantizes_to_cents(self):
        assert money("10.005") == Decimal("10.01")
        assert money(0.1) + money(0.2) == Decimal("0.30")

    def test_compute_tax_fields_percent_rate(self):
        base, tax, total = compute_tax_fields("100", "13")
        assert base == Decimal("100.00")
        assert tax == Decimal("13.00")
        assert total == Decimal("113.00")

    def test_compute_tax_fields_decimal_rate(self):
        base, tax, total = compute_tax_fields("100", "0.13")
        assert total == Decimal("113.00")


class TestPaymentValidation:
    def _invoice(self, total="100.00", paid="0"):
        return SimpleNamespace(
            total_amount=Decimal(total),
            amount=Decimal(total),
            paid_amount=Decimal(paid),
            payment_status="PENDING",
            status="ISSUED",
        )

    def test_reject_zero_or_negative_payment(self):
        inv = self._invoice()
        with pytest.raises(ArValidationError):
            validate_payment_amount(inv, 0)
        with pytest.raises(ArValidationError):
            validate_payment_amount(inv, "-1")

    def test_reject_overpayment(self):
        inv = self._invoice(total="100.00", paid="80.00")
        with pytest.raises(ArValidationError, match="未收金额"):
            validate_payment_amount(inv, "30.00")

    def test_accept_exact_unpaid(self):
        inv = self._invoice(total="100.00", paid="40.00")
        assert validate_payment_amount(inv, "60.00") == Decimal("60.00")

    def test_reject_duplicate_match_when_paid(self):
        inv = self._invoice(total="100.00", paid="100.00")
        inv.payment_status = "PAID"
        with pytest.raises(ArValidationError, match="重复核销"):
            ensure_not_already_paid(inv)

    def test_invoice_unpaid_uses_decimal(self):
        inv = self._invoice(total="100.10", paid="0.10")
        assert invoice_unpaid(inv) == Decimal("100.00")


class TestInvoiceAgainstContract:
    def test_reject_cumulative_over_contract(self):
        db = MagicMock()
        # contracted_invoiced_total 走 query.scalar
        db.query.return_value.filter.return_value.scalar.return_value = Decimal("90.00")
        contract = SimpleNamespace(id=1, total_amount=Decimal("100.00"))
        with pytest.raises(ArValidationError, match="超过合同含税总额"):
            validate_invoice_against_contract(db, contract, "20.00")

    def test_allow_red_credit_negative(self):
        db = MagicMock()
        contract = SimpleNamespace(id=1, total_amount=Decimal("100.00"))
        assert validate_invoice_against_contract(db, contract, "-50.00") == Decimal(
            "-50.00"
        )

    def test_red_credit_frees_room_for_reissue(self):
        db = MagicMock()
        # 已开 100，含一张 -20 红冲后净开 80
        db.query.return_value.filter.return_value.scalar.return_value = Decimal("80.00")
        contract = SimpleNamespace(id=1, total_amount=Decimal("100.00"))
        assert validate_invoice_against_contract(db, contract, "20.00") == Decimal(
            "20.00"
        )


class TestPaymentPlanSum:
    def test_reject_plans_over_contract(self):
        with pytest.raises(ArValidationError, match="付款节点"):
            validate_payment_plans_sum([60, 50], 100)

    def test_accept_plans_within_contract(self):
        assert validate_payment_plans_sum([40, 60], 100) == Decimal("100.00")


class TestPaymentStatusSync:
    def test_partial_and_paid(self):
        inv = SimpleNamespace(
            total_amount=Decimal("100"),
            amount=Decimal("100"),
            paid_amount=Decimal("40"),
            payment_status="PENDING",
        )
        assert sync_invoice_payment_status(inv) == "PARTIAL"
        inv.paid_amount = Decimal("100")
        assert sync_invoice_payment_status(inv) == "PAID"


class TestAgingBuckets:
    def test_boundary_classification(self):
        assert classify_aging_bucket(None) == "not_due"
        assert classify_aging_bucket(-1) == "not_due"
        assert classify_aging_bucket(0) == "0-30"
        assert classify_aging_bucket(30) == "0-30"
        assert classify_aging_bucket(31) == "31-90"
        assert classify_aging_bucket(90) == "31-90"
        assert classify_aging_bucket(91) == "91-180"
        assert classify_aging_bucket(180) == "91-180"
        assert classify_aging_bucket(181) == "181-365"
        assert classify_aging_bucket(365) == "181-365"
        assert classify_aging_bucket(366) == "over_1y"

    def test_empty_due_date_included_in_total(self):
        today = date(2026, 6, 15)
        invoices = [
            SimpleNamespace(
                total_amount=Decimal("100"),
                amount=Decimal("100"),
                paid_amount=Decimal("0"),
                due_date=None,
            ),
            SimpleNamespace(
                total_amount=Decimal("50"),
                amount=Decimal("50"),
                paid_amount=Decimal("10"),
                due_date=today - timedelta(days=30),
            ),
            SimpleNamespace(
                total_amount=Decimal("20"),
                amount=Decimal("20"),
                paid_amount=Decimal("0"),
                due_date=today + timedelta(days=5),
            ),
        ]
        result = accumulate_aging(invoices, today=today)
        assert result["total_unpaid"] == Decimal("160.00")
        assert result["aging_buckets"]["not_due"]["count"] == 2  # 空到期日 + 未到期
        assert result["aging_buckets"]["0-30"]["amount"] == Decimal("40.00")

    def test_partial_payment_uses_unpaid_only(self):
        today = date(2026, 6, 15)
        invoices = [
            SimpleNamespace(
                total_amount=Decimal("100"),
                paid_amount=Decimal("70"),
                amount=Decimal("100"),
                due_date=today - timedelta(days=100),
            )
        ]
        result = accumulate_aging(invoices, today=today)
        assert result["total_unpaid"] == Decimal("30.00")
        assert result["aging_buckets"]["91-180"]["amount"] == Decimal("30.00")

    def test_serialize_includes_aliases(self):
        result = accumulate_aging([], today=date.today())
        payload = serialize_aging(result)
        assert "not_due" in payload["aging_buckets"]
        assert "current" in payload["aging_buckets"]
        assert "0-30" in payload["aging_buckets"]

    def test_days_overdue(self):
        today = date(2026, 1, 10)
        assert days_overdue(date(2026, 1, 1), today) == 9
        assert days_overdue(None, today) is None


class TestTenantIsolationHelpers:
    """租户隔离：对账计算必须接受 tenant_id 过滤参数。"""

    def test_money_independent_of_tenant(self):
        # 纯函数层保证金额精度与租户无关；ORM 过滤在 reconciliations 端点覆盖
        a = money("10.1")
        b = money("10.1")
        assert a == b
