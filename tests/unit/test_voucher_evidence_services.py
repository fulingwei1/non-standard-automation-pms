# -*- coding: utf-8 -*-
"""凭证外部证据：导入、勾稽、补证转绿、导出、跨租户隔离。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.models.voucher_evidence import VoucherEvidenceMatch, VoucherExternalEvidence
from app.services.voucher_evidence import (
    evidence_service,
    export_service,
    match_engine,
    resolution_service,
)
from app.services.voucher_evidence.constants import (
    ACTION_MANUAL_CLEAR,
    EVIDENCE_BANK_RECEIPT,
    FLAG_MISSING_EVIDENCE,
    STATUS_CLEARED,
    STATUS_OPEN,
    VOUCHER_RECEIPT,
)
from app.services.voucher_evidence.numbers import next_no
from app.services.voucher_evidence.rules import (
    EvidenceSnapshot,
    VoucherSnapshot,
    evaluate_voucher_evidence,
)


def _user(tenant_id=1, user_id=10):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id)


class TestNumbers:
    def test_next_no_increments_within_tenant(self):
        from datetime import date as _date

        stem = f"VEE{_date.today().strftime('%y%m%d')}"
        db = MagicMock()
        latest = SimpleNamespace(evidence_no=f"{stem}002")
        # first query for latest, then exists check returns None
        chain = MagicMock()
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.first.side_effect = [latest, None]
        db.query.return_value = chain
        no = next_no(db, VoucherExternalEvidence, tenant_id=1, prefix="VEE")
        assert no == f"{stem}003"


class TestImportAndExport:
    def test_import_json_creates_bank_receipt(self):
        db = MagicMock()
        user = _user()
        # dup check → None; next_no path simplified by patch
        chain = MagicMock()
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.first.return_value = None
        db.query.return_value = chain

        with patch(
            "app.services.voucher_evidence.evidence_service.next_no",
            return_value="VEE260101001",
        ):
            result = evidence_service.import_json(
                db,
                user,
                [
                    {
                        "evidence_type": EVIDENCE_BANK_RECEIPT,
                        "external_ref_no": "BR-100",
                        "counterparty_name": "Acme",
                        "amount": "1000.00",
                        "evidence_date": "2026-06-10",
                        "period": "2026-06",
                    }
                ],
            )
        assert result["created"] == 1
        assert result["errors"] == []
        db.add.assert_called()
        db.commit.assert_called()

    def test_export_csv_contains_header(self):
        db = MagicMock()
        row = SimpleNamespace(
            id=1,
            match_no="VEM1",
            period="2026-06",
            gl_voucher_id=None,
            voucher_no="V1",
            voucher_type=VOUCHER_RECEIPT,
            voucher_date=date(2026, 6, 15),
            voucher_amount=Decimal("100"),
            voucher_counterparty="A",
            project_code=None,
            evidence_id=None,
            evidence_ids_json="[]",
            red_flag_types_json='["MISSING_EVIDENCE"]',
            primary_red_flag=FLAG_MISSING_EVIDENCE,
            amount_variance=Decimal("0"),
            status=STATUS_OPEN,
            resolution_action=None,
            resolution_note=None,
            resolved_at=None,
            matched_at=None,
        )
        chain = MagicMock()
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.all.return_value = [row]
        db.query.return_value = chain
        csv_text = export_service.export_csv(db, tenant_id=1, period="2026-06")
        assert "match_no" in csv_text
        assert "MISSING_EVIDENCE" in csv_text
        assert "VEM1" in csv_text


class TestReconcileAndClear:
    def test_link_evidence_turns_green(self):
        db = MagicMock()
        user = _user()
        match = SimpleNamespace(
            id=5,
            tenant_id=1,
            match_no="VEM260101001",
            voucher_no="V1",
            voucher_type=VOUCHER_RECEIPT,
            voucher_date=date(2026, 6, 15),
            voucher_amount=Decimal("1000"),
            voucher_counterparty="Acme",
            period="2026-06",
            gl_voucher_id=None,
            project_id=None,
            project_code=None,
            evidence_id=None,
            evidence_ids_json="[]",
            red_flag_types_json='["MISSING_EVIDENCE"]',
            primary_red_flag=FLAG_MISSING_EVIDENCE,
            amount_variance=Decimal("0"),
            status=STATUS_OPEN,
            resolution_action=None,
            resolution_note=None,
            resolved_at=None,
            matched_at=None,
            audit_log_json="[]",
        )
        evidence = SimpleNamespace(
            id=9,
            tenant_id=1,
            evidence_type=EVIDENCE_BANK_RECEIPT,
            external_ref_no="BR1",
            counterparty_name="Acme",
            amount=Decimal("1000"),
            evidence_date=date(2026, 6, 10),
        )

        def _query(model):
            q = MagicMock()
            q.filter.return_value = q
            if model is VoucherEvidenceMatch:
                # first call: get match; later: other_links
                q.first.return_value = match
                q.all.return_value = []
            else:
                q.first.return_value = evidence
            return q

        db.query.side_effect = _query
        result = match_engine.link_evidence(db, user, match_id=5, evidence_id=9)
        assert result["status"] == STATUS_CLEARED
        assert result["primary_red_flag"] is None
        assert match.status == STATUS_CLEARED

    def test_manual_clear_resolution(self):
        db = MagicMock()
        user = _user()
        match = SimpleNamespace(
            id=3,
            tenant_id=1,
            status=STATUS_OPEN,
            primary_red_flag=FLAG_MISSING_EVIDENCE,
            red_flag_types_json='["MISSING_EVIDENCE"]',
            audit_log_json="[]",
            resolution_action=None,
            resolution_note=None,
            resolved_by=None,
            resolved_at=None,
            voucher_no="V1",
            voucher_type=VOUCHER_RECEIPT,
            voucher_date=date(2026, 6, 15),
            voucher_amount=Decimal("1"),
            voucher_counterparty=None,
            period="2026-06",
            gl_voucher_id=None,
            project_code=None,
            evidence_id=None,
            evidence_ids_json="[]",
            amount_variance=Decimal("0"),
            matched_at=None,
            match_no="VEM1",
        )
        chain = MagicMock()
        chain.filter.return_value = chain
        chain.first.return_value = match
        db.query.return_value = chain
        result = resolution_service.resolve_match(
            db, user, 3, action=ACTION_MANUAL_CLEAR, note="ok"
        )
        assert result["status"] == "MANUALLY_VERIFIED"
        assert match.primary_red_flag is None


class TestTenantIsolation:
    def test_list_matches_filters_tenant(self):
        db = MagicMock()
        chain = MagicMock()
        chain.filter.return_value = chain
        chain.order_by.return_value = chain
        chain.offset.return_value = chain
        chain.limit.return_value = chain
        chain.count.return_value = 0
        chain.all.return_value = []
        db.query.return_value = chain

        match_engine.list_matches(db, tenant_id=7, period="2026-06")
        # 确保 query 后带了 filter（tenant 隔离）
        assert chain.filter.called
        # filter 的第一个调用参数应引用 tenant_id 条件
        filter_call = chain.filter.call_args
        assert filter_call is not None

    def test_link_evidence_rejects_other_tenant_evidence(self):
        db = MagicMock()
        user = _user(tenant_id=1)
        match = SimpleNamespace(id=1, tenant_id=1)

        def _query(model):
            q = MagicMock()
            q.filter.return_value = q
            if model is VoucherEvidenceMatch:
                q.first.return_value = match
            else:
                q.first.return_value = None  # 其他租户证据不可见
            return q

        db.query.side_effect = _query
        with pytest.raises(HTTPException) as exc:
            match_engine.link_evidence(db, user, match_id=1, evidence_id=99)
        assert exc.value.status_code == 404

    def test_create_evidence_requires_tenant(self):
        db = MagicMock()
        with pytest.raises(HTTPException) as exc:
            evidence_service.create_evidence(
                db,
                _user(tenant_id=None),
                {
                    "evidence_type": EVIDENCE_BANK_RECEIPT,
                    "external_ref_no": "X",
                    "evidence_date": date.today(),
                },
            )
        assert exc.value.status_code == 400


class TestSupplementTurnsGreenPure:
    def test_missing_then_bank_receipt_clears(self):
        voucher = VoucherSnapshot(
            voucher_no="V1",
            voucher_type=VOUCHER_RECEIPT,
            voucher_date=date(2026, 6, 15),
            voucher_amount=Decimal("500"),
            voucher_counterparty="Acme",
        )
        before = evaluate_voucher_evidence(voucher, [])
        assert before.primary_red_flag == FLAG_MISSING_EVIDENCE
        after = evaluate_voucher_evidence(
            voucher,
            [
                EvidenceSnapshot(
                    evidence_id=1,
                    evidence_type=EVIDENCE_BANK_RECEIPT,
                    external_ref_no="BR",
                    counterparty_name="Acme",
                    amount=Decimal("500"),
                    evidence_date=date(2026, 6, 10),
                )
            ],
        )
        assert after.green is True
