# -*- coding: utf-8 -*-
"""凭证外部证据勾稽：5 类红灯纯规则单测。"""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.voucher_evidence import ResolveMatchRequest
from app.services.voucher_evidence.constants import (
    EVIDENCE_ACCEPTANCE_CERT,
    EVIDENCE_BANK_RECEIPT,
    EVIDENCE_INVOICE,
    FLAG_AMOUNT_MISMATCH,
    FLAG_COUNTERPARTY_MISMATCH,
    FLAG_DATE_ANOMALY,
    FLAG_DUPLICATE_EVIDENCE,
    FLAG_MISSING_EVIDENCE,
    VOUCHER_COST_PAYMENT,
    VOUCHER_RECEIPT,
    VOUCHER_REVENUE,
)
from app.services.voucher_evidence.rules import (
    EvidenceSnapshot,
    VoucherSnapshot,
    evaluate_voucher_evidence,
    find_duplicate_evidence_ids,
)


def _voucher(**kwargs):
    base = dict(
        voucher_no="V001",
        voucher_type=VOUCHER_RECEIPT,
        voucher_date=date(2026, 6, 15),
        voucher_amount=Decimal("1000.00"),
        voucher_counterparty="Acme Corp",
        period="2026-06",
    )
    base.update(kwargs)
    return VoucherSnapshot(**base)


def _evidence(**kwargs):
    base = dict(
        evidence_id=1,
        evidence_type=EVIDENCE_BANK_RECEIPT,
        external_ref_no="BR001",
        counterparty_name="Acme Corp",
        amount=Decimal("1000.00"),
        evidence_date=date(2026, 6, 10),
    )
    base.update(kwargs)
    return EvidenceSnapshot(**base)


class TestVoucherEvidenceRules:
    def test_green_when_aligned(self):
        outcome = evaluate_voucher_evidence(_voucher(), [_evidence()])
        assert outcome.green is True
        assert outcome.primary_red_flag is None

    def test_missing_evidence(self):
        outcome = evaluate_voucher_evidence(_voucher(), [])
        assert outcome.green is False
        assert outcome.primary_red_flag == FLAG_MISSING_EVIDENCE
        assert any(f.flag_type == FLAG_MISSING_EVIDENCE for f in outcome.red_flags)

    def test_amount_mismatch(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_amount=Decimal("1000.00")),
            [_evidence(amount=Decimal("900.00"))],
        )
        assert outcome.green is False
        assert any(f.flag_type == FLAG_AMOUNT_MISMATCH for f in outcome.red_flags)

    def test_date_anomaly_inverted(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_date=date(2026, 6, 1)),
            [_evidence(evidence_date=date(2026, 6, 10))],
        )
        assert outcome.green is False
        assert any(f.flag_type == FLAG_DATE_ANOMALY for f in outcome.red_flags)

    def test_date_anomaly_cross_quarter(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_date=date(2026, 6, 30), voucher_amount=Decimal("100")),
            [
                _evidence(
                    amount=Decimal("100"),
                    evidence_date=date(2026, 7, 2),
                )
            ],
        )
        # voucher_date < evidence_date → DATE_ANOMALY (倒挂优先)
        assert any(f.flag_type == FLAG_DATE_ANOMALY for f in outcome.red_flags)

    def test_counterparty_mismatch_third_party_receipt(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_counterparty="Acme Corp"),
            [_evidence(counterparty_name="Third Party Pay")],
        )
        assert outcome.green is False
        assert any(
            f.flag_type == FLAG_COUNTERPARTY_MISMATCH for f in outcome.red_flags
        )

    def test_duplicate_evidence(self):
        outcome = evaluate_voucher_evidence(
            _voucher(),
            [_evidence(evidence_id=88)],
            duplicate_evidence_ids={88},
        )
        assert any(f.flag_type == FLAG_DUPLICATE_EVIDENCE for f in outcome.red_flags)

    def test_revenue_requires_acceptance_or_logistics(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_type=VOUCHER_REVENUE),
            [_evidence(evidence_type=EVIDENCE_BANK_RECEIPT)],
        )
        assert any(f.flag_type == FLAG_MISSING_EVIDENCE for f in outcome.red_flags)

        ok = evaluate_voucher_evidence(
            _voucher(voucher_type=VOUCHER_REVENUE),
            [
                _evidence(
                    evidence_type=EVIDENCE_ACCEPTANCE_CERT,
                    external_ref_no="ACC1",
                )
            ],
        )
        assert not any(f.flag_type == FLAG_MISSING_EVIDENCE for f in ok.red_flags)

    def test_cost_payment_accepts_invoice(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_type=VOUCHER_COST_PAYMENT),
            [
                _evidence(
                    evidence_type=EVIDENCE_INVOICE,
                    external_ref_no="INV1",
                )
            ],
        )
        assert not any(f.flag_type == FLAG_MISSING_EVIDENCE for f in outcome.red_flags)

    def test_find_duplicate_evidence_ids(self):
        dups = find_duplicate_evidence_ids(
            [
                (1, VOUCHER_RECEIPT, 10),
                (1, VOUCHER_RECEIPT, 11),
                (2, VOUCHER_RECEIPT, 12),
            ]
        )
        assert dups == {1}

    def test_amount_within_tolerance_pass(self):
        outcome = evaluate_voucher_evidence(
            _voucher(voucher_amount=Decimal("1000.00")),
            [_evidence(amount=Decimal("1000.01"))],
            amount_tolerance=Decimal("0.01"),
        )
        assert not any(f.flag_type == FLAG_AMOUNT_MISMATCH for f in outcome.red_flags)

    def test_resolve_match_request_forbids_extra(self):
        with pytest.raises(ValidationError):
            ResolveMatchRequest(action="MANUAL_CLEAR", unexpected_field=1)
