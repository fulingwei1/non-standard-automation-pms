"""三单匹配纯规则单测：通过、超量/超价、无入库、容差。"""

from decimal import Decimal

import pytest

from app.services.ap_three_way_match.rules import (
    LineSnapshot,
    aging_bucket,
    can_allocate,
    evaluate_three_way_match,
)


def _line(**kwargs):
    base = dict(
        material_code="M1",
        po_qty=Decimal("10"),
        receipt_qty=Decimal("10"),
        invoice_qty=Decimal("10"),
        po_unit_price=Decimal("100"),
        invoice_unit_price=Decimal("100"),
    )
    base.update(kwargs)
    return LineSnapshot(**base)


class TestThreeWayMatchRules:
    def test_match_pass(self):
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1130"),
            invoice_amount=Decimal("1130"),
            lines=[_line()],
            tolerance_pct=Decimal("1"),
        )
        assert result.blocked is False
        assert result.reasons == []

    def test_qty_over_blocked(self):
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1130"),
            invoice_amount=Decimal("1243"),
            lines=[_line(invoice_qty=Decimal("11"), invoice_unit_price=Decimal("100"))],
            tolerance_pct=Decimal("1"),
            qty_tolerance=Decimal("0"),
        )
        assert result.blocked is True
        assert any("开票数量超过合格入库" in r for r in result.reasons)

    def test_price_over_tolerance_blocked(self):
        # 单价 100 -> 102 = 2% > 1%
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1130"),
            invoice_amount=Decimal("1152.6"),
            lines=[_line(invoice_unit_price=Decimal("102"))],
            tolerance_pct=Decimal("1"),
        )
        assert result.blocked is True
        assert any("单价超容差" in r for r in result.reasons)

    def test_amount_within_tolerance_pass(self):
        # 0.5% 金额差异在 1% 容差内，且无行级超量
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1000"),
            invoice_amount=Decimal("1005"),
            lines=[_line(invoice_unit_price=Decimal("100.5"))],
            tolerance_pct=Decimal("1"),
        )
        assert result.blocked is False

    def test_no_receipt_blocked(self):
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1130"),
            invoice_amount=Decimal("1130"),
            lines=[_line(receipt_qty=Decimal("0"))],
            block_without_receipt=True,
        )
        assert result.blocked is True
        assert any("无入库" in r for r in result.reasons)

    def test_prepayment_special_allows_no_receipt(self):
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=1,
            po_amount=Decimal("1130"),
            invoice_amount=Decimal("1130"),
            lines=[_line(receipt_qty=Decimal("0"), invoice_qty=Decimal("0"))],
            block_without_receipt=True,
            is_prepayment=True,
            prepayment_special_approved=True,
        )
        assert result.blocked is False

    def test_supplier_mismatch(self):
        result = evaluate_three_way_match(
            po_supplier_id=1,
            invoice_supplier_id=2,
            po_amount=Decimal("100"),
            invoice_amount=Decimal("100"),
            lines=[_line()],
        )
        assert result.blocked is True
        assert any("供应商" in r for r in result.reasons)

    def test_aging_buckets(self):
        assert aging_bucket(0) == "0-30"
        assert aging_bucket(30) == "0-30"
        assert aging_bucket(31) == "31-90"
        assert aging_bucket(90) == "31-90"
        assert aging_bucket(91) == "91-180"
        assert aging_bucket(181) == "181-365"
        assert aging_bucket(400) == "365+"

    def test_can_allocate_prevents_overpay(self):
        assert can_allocate(Decimal("100"), Decimal("100")) is True
        assert can_allocate(Decimal("100"), Decimal("100.01")) is False
        assert can_allocate(Decimal("0"), Decimal("1")) is False


@pytest.mark.unit
def test_qty_variance_zero_tolerance_hard_block():
    result = evaluate_three_way_match(
        po_supplier_id=1,
        invoice_supplier_id=1,
        po_amount=Decimal("100"),
        invoice_amount=Decimal("100"),
        lines=[_line(receipt_qty=Decimal("9"), invoice_qty=Decimal("10"))],
        qty_tolerance=Decimal("0"),
        tolerance_pct=Decimal("5"),
    )
    assert result.blocked is True
