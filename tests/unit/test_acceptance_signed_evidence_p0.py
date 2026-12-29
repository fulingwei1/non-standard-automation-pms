# -*- coding: utf-8 -*-
"""P0：验收签署证据校验、终验正式完成硬门槛与补传闭环。"""

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException


@pytest.mark.unit
class TestAcceptanceSignedEvidenceValidation:
    def test_validate_rejects_empty_and_future_date(self):
        from app.services.acceptance_signed_evidence import validate_evidence_fields

        with pytest.raises(HTTPException) as empty_exc:
            validate_evidence_fields(
                evidence_type="",
                seal_type="CUSTOMER_OFFICIAL",
                customer_signed_at=date.today(),
            )
        assert empty_exc.value.status_code == 400

        future = date.today() + timedelta(days=2)
        with pytest.raises(HTTPException) as future_exc:
            validate_evidence_fields(
                evidence_type="FINAL_REPORT",
                seal_type="CUSTOMER_OFFICIAL",
                customer_signed_at=future,
            )
        assert "未来" in future_exc.value.detail

    def test_validate_accepts_valid_fields(self):
        from app.services.acceptance_signed_evidence import validate_evidence_fields

        evidence, seal, signed_at = validate_evidence_fields(
            evidence_type="final_report",
            seal_type="authorized_signature",
            customer_signed_at=date.today().isoformat(),
        )
        assert evidence == "FINAL_REPORT"
        assert seal == "AUTHORIZED_SIGNATURE"
        assert isinstance(signed_at, datetime)


@pytest.mark.unit
class TestFinalApprovalEvidenceGate:
    def test_final_approved_without_evidence_becomes_pending(self):
        from app.services.approval_engine.adapters.acceptance import (
            AcceptanceOrderApprovalAdapter,
        )

        order = SimpleNamespace(
            acceptance_type="FINAL",
            overall_result="PASSED",
            status="PENDING_APPROVAL",
            customer_signed_file_path=None,
            evidence_type=None,
            seal_type=None,
            customer_signed_at=None,
            pending_signed_document=False,
            is_officially_completed=False,
            officially_completed_at=None,
        )
        adapter = AcceptanceOrderApprovalAdapter(MagicMock())
        adapter.get_entity = MagicMock(return_value=order)
        adapter.on_approved(1, MagicMock())

        assert order.is_officially_completed is False
        assert order.pending_signed_document is True
        assert order.officially_completed_at is None
        assert order.status == "COMPLETED"

    def test_final_approved_with_evidence_uses_customer_signed_at(self):
        from app.services.approval_engine.adapters.acceptance import (
            AcceptanceOrderApprovalAdapter,
        )

        signed_at = datetime(2026, 12, 20, 10, 0, 0)
        order = SimpleNamespace(
            acceptance_type="FINAL",
            overall_result="PASSED",
            status="PENDING_APPROVAL",
            customer_signed_file_path="acceptance_signed_documents/a.pdf",
            evidence_type="FINAL_REPORT",
            seal_type="CUSTOMER_OFFICIAL",
            customer_signed_at=signed_at,
            pending_signed_document=True,
            is_officially_completed=False,
            officially_completed_at=None,
        )
        adapter = AcceptanceOrderApprovalAdapter(MagicMock())
        adapter.get_entity = MagicMock(return_value=order)
        adapter.on_approved(1, MagicMock())

        assert order.is_officially_completed is True
        assert order.pending_signed_document is False
        assert order.officially_completed_at == signed_at
        assert order.status == "COMPLETED"

    def test_complete_with_evidence_writes_audit_and_effective_date(self):
        from app.services.acceptance_signed_evidence import (
            apply_signed_evidence,
            mark_officially_completed,
            record_evidence_audit,
        )

        order = SimpleNamespace(
            id=9,
            tenant_id=1,
            acceptance_type="FINAL",
            overall_result="PASSED",
            status="COMPLETED",
            customer_signed_file_path=None,
            evidence_type=None,
            seal_type=None,
            customer_signed_at=None,
            pending_signed_document=True,
            is_officially_completed=False,
            officially_completed_at=None,
        )
        db = MagicMock()
        apply_signed_evidence(
            order,
            evidence_type="RECEIPT",
            seal_type="ACCEPTANCE_SPECIAL",
            customer_signed_at="2026-12-18",
            file_path="acceptance_signed_documents/b.pdf",
        )
        mark_officially_completed(order)
        record_evidence_audit(
            db,
            order,
            operator_id=3,
            action="COMPLETE_WITH_SIGNED_EVIDENCE",
            detail="unit-test",
        )

        assert order.is_officially_completed is True
        assert order.officially_completed_at == order.customer_signed_at
        assert order.customer_signed_at.date() == date(2026, 12, 18)
        db.add.assert_called()
