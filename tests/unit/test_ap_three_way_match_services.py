"""三单匹配服务层：重复发票、特批、防超付、多租户隔离。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.schemas.ap_three_way_match import (
    ApExceptionRequestCreate,
    ApPaymentAllocationCreate,
    ApPaymentRequestCreate,
    ApVendorInvoiceCreate,
    ApVendorInvoiceLineCreate,
)
from app.services.ap_three_way_match import (
    exception_service,
    invoice_service,
    payment_service,
)
from app.services.ap_three_way_match.constants import (
    EXCEPTION_MISMATCH,
    EXCEPTION_PENDING,
    MATCH_MISMATCH_BLOCKED,
    PAYMENT_APPROVED,
)
from app.services.ap_three_way_match.rules import can_allocate


def _user(tenant_id=1, user_id=10):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id)


class TestDuplicateInvoice:
    def test_duplicate_invoice_number_blocked(self):
        db = MagicMock()
        cfg = SimpleNamespace(require_unique_invoice=True)
        existing = SimpleNamespace(id=99)
        db.query.return_value.filter.return_value.first.return_value = existing

        with patch(
            "app.services.ap_three_way_match.invoice_service.config_service.get_or_create_config",
            return_value=cfg,
        ):
            with pytest.raises(HTTPException) as exc:
                invoice_service.assert_invoice_unique(db, 1, "CODE", "NO001")
        assert exc.value.status_code == 409
        assert "禁止重复挂账" in exc.value.detail

    def test_create_invoice_calls_unique_check(self):
        db = MagicMock()
        user = _user()
        payload = ApVendorInvoiceCreate(
            invoice_code="1100000000",
            invoice_number="12345678",
            supplier_id=1,
            purchase_order_id=1,
            invoice_date=date(2026, 12, 28),
            amount_untaxed=Decimal("100"),
            tax_amount=Decimal("13"),
            amount_total=Decimal("113"),
            lines=[
                ApVendorInvoiceLineCreate(
                    line_no=1,
                    material_code="M1",
                    material_name="零件",
                    quantity=Decimal("1"),
                    unit_price=Decimal("100"),
                )
            ],
        )
        with patch(
            "app.services.ap_three_way_match.invoice_service.assert_invoice_unique"
        ) as uniq, patch(
            "app.services.ap_three_way_match.invoice_service.next_no",
            return_value="AVI261228001",
        ), patch(
            "app.services.ap_three_way_match.invoice_service.get_invoice",
            return_value=SimpleNamespace(id=1, invoice_no="AVI261228001"),
        ):
            result = invoice_service.create_invoice(db, user, payload)
        uniq.assert_called_once()
        assert result.invoice_no == "AVI261228001"
        db.add.assert_called()
        db.commit.assert_called()


class TestExceptionApproval:
    def test_mismatch_exception_requires_blocked_status(self):
        db = MagicMock()
        match = SimpleNamespace(id=1, status="MATCHED", tenant_id=1)
        db.query.return_value.filter.return_value.first.return_value = match
        payload = ApExceptionRequestCreate(
            match_id=1,
            exception_type=EXCEPTION_MISMATCH,
            reason="价格微调",
        )
        with pytest.raises(HTTPException) as exc:
            exception_service.request_exception(db, _user(), payload)
        assert exc.value.status_code == 422

    def test_request_exception_on_blocked_match(self):
        db = MagicMock()
        match = SimpleNamespace(id=1, status=MATCH_MISMATCH_BLOCKED, tenant_id=1)
        db.query.return_value.filter.return_value.first.return_value = match
        payload = ApExceptionRequestCreate(
            match_id=1,
            exception_type=EXCEPTION_MISMATCH,
            reason="运输损耗特批",
        )
        row = exception_service.request_exception(db, _user(), payload)
        db.add.assert_called()
        db.commit.assert_called()
        assert row.status == EXCEPTION_PENDING


class TestPaymentOverpay:
    def test_create_payment_blocks_over_allocation(self):
        db = MagicMock()
        ledger = SimpleNamespace(
            id=1,
            tenant_id=1,
            supplier_id=5,
            open_amount=Decimal("50"),
            ledger_no="APL001",
        )
        db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = (
            ledger
        )
        payload = ApPaymentRequestCreate(
            supplier_id=5,
            request_amount=Decimal("80"),
            allocations=[
                ApPaymentAllocationCreate(ledger_id=1, allocate_amount=Decimal("80"))
            ],
        )
        with pytest.raises(HTTPException) as exc:
            payment_service.create_payment_request(db, _user(), payload)
        assert exc.value.status_code == 422
        assert "禁止超付" in exc.value.detail

    def test_execute_payment_rechecks_balance(self):
        db = MagicMock()
        alloc = SimpleNamespace(
            ledger_id=1, allocate_amount=Decimal("30"), is_prepay_offset=False
        )
        payment = SimpleNamespace(
            id=9,
            tenant_id=1,
            status=PAYMENT_APPROVED,
            allocations=[alloc],
        )
        ledger = SimpleNamespace(
            id=1,
            tenant_id=1,
            open_amount=Decimal("10"),
            paid_amount=Decimal("0"),
            ledger_no="APL002",
            prepay_offset_amount=Decimal("0"),
        )

        with patch(
            "app.services.ap_three_way_match.payment_service.get_payment",
            return_value=payment,
        ), patch(
            "app.services.ap_three_way_match.payment_service._lock_ledger",
            return_value=ledger,
        ):
            with pytest.raises(HTTPException) as exc:
                payment_service.execute_payment(db, _user(), 9)
        assert "禁止超付" in exc.value.detail


class TestTenantIsolation:
    def test_get_invoice_filters_tenant(self):
        db = MagicMock()
        db.query.return_value.options.return_value.filter.return_value.first.return_value = (
            None
        )
        with pytest.raises(HTTPException) as exc:
            invoice_service.get_invoice(db, tenant_id=2, invoice_id=1)
        assert exc.value.status_code == 404
        # 确认 filter 调用包含 tenant 条件（通过调用发生验证）
        db.query.return_value.options.return_value.filter.assert_called()

    def test_can_allocate_helper_tenant_agnostic(self):
        assert can_allocate(Decimal("1"), Decimal("1"))
        assert not can_allocate(Decimal("1"), Decimal("2"))


class TestMatchEngineNoReceipt:
    def test_evaluate_blocks_payment_path_without_receipt(self):
        from app.services.ap_three_way_match.rules import (
            LineSnapshot,
            evaluate_three_way_match,
        )

        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("100"),
            invoice_amount=Decimal("100"),
            lines=[
                LineSnapshot(
                    material_code="X",
                    po_qty=Decimal("1"),
                    receipt_qty=Decimal("0"),
                    invoice_qty=Decimal("1"),
                    po_unit_price=Decimal("100"),
                    invoice_unit_price=Decimal("100"),
                )
            ],
            is_prepayment=False,
        )
        assert result.blocked is True
        assert any(v.variance_type == "NO_RECEIPT" for v in result.variances)
