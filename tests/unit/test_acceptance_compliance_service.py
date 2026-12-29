# -*- coding: utf-8 -*-
"""验收合规：时间链倒签、跨期预警、哈希验真、带条件尾款、多租户隔离。"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.common.date_range import get_last_month_range
from app.core.middleware.tenant_middleware import (
    set_current_tenant_id,
    set_current_user_is_superuser,
)
from app.models.acceptance_compliance import (
    AcceptanceComplianceAuditLog,
    AcceptanceComplianceEvidence,
    ConditionalAcceptanceRelease,
)
from app.models.tenant import Tenant, TenantPlan, TenantStatus
from app.services.acceptance_compliance_helpers import (
    CUTOFF_RISK_WARNING,
    compute_sha256,
    detect_cutoff_risk,
    validate_timeline,
)
from app.services.acceptance_compliance_service import AcceptanceComplianceService


@pytest.fixture(autouse=True)
def _reset_tenant_context():
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)
    yield
    set_current_tenant_id(None)
    set_current_user_is_superuser(None)


def _make_tenant(db, suffix):
    tenant = Tenant(
        tenant_code=f"ace_{suffix}",
        tenant_name=f"ace tenant {suffix}",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.FREE.value,
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def _user(tenant_id, user_id=1):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=False)


class TestTimelineValidation:
    def test_valid_chain(self):
        ok, errors = validate_timeline(
            date(2026, 1, 1),
            date(2026, 1, 5),
            date(2026, 1, 10),
            sat_completed_at=date(2026, 1, 8),
        )
        assert ok is True
        assert errors == []

    def test_backdate_logistics_before_ship(self):
        ok, errors = validate_timeline(
            date(2026, 1, 10), date(2026, 1, 5), date(2026, 1, 12)
        )
        assert ok is False
        assert any("物流签收" in e for e in errors)

    def test_backdate_accept_before_sat(self):
        ok, errors = validate_timeline(
            date(2026, 1, 1),
            date(2026, 1, 5),
            date(2026, 1, 6),
            sat_completed_at=date(2026, 1, 8),
        )
        assert ok is False
        assert any("SAT" in e for e in errors)


class TestCutoffRisk:
    def test_prior_month_delayed_upload(self):
        today = date(2026, 3, 15)
        last_start, _ = get_last_month_range(today)
        accepted = last_start + timedelta(days=2)
        uploaded = datetime(2026, 3, 15, 12, 0, 0)
        flag, delay = detect_cutoff_risk(accepted, uploaded, delay_threshold_days=7)
        assert flag == CUTOFF_RISK_WARNING
        assert delay is not None and delay > 7

    def test_same_month_no_cutoff(self):
        accepted = date(2026, 3, 1)
        uploaded = datetime(2026, 3, 20, 12, 0, 0)
        flag, _ = detect_cutoff_risk(accepted, uploaded, delay_threshold_days=7)
        assert flag is None


class TestEvidenceService:
    def test_backdate_blocked_and_audit(self, db):
        tenant = _make_tenant(db, uuid.uuid4().hex[:8])
        user = _user(tenant.id)
        svc = AcceptanceComplianceService(db)
        with pytest.raises(HTTPException) as exc:
            svc.create_or_update_evidence(
                user,
                acceptance_order_id=1001,
                shipped_at=date(2026, 2, 10),
                logistics_signed_at=date(2026, 2, 5),
                customer_accepted_at=date(2026, 2, 12),
            )
        assert exc.value.status_code == 400
        assert exc.value.detail["code"] == "TIMELINE_BACKDATE_BLOCKED"
        logs = (
            db.query(AcceptanceComplianceAuditLog)
            .filter_by(tenant_id=tenant.id, event_type="TIMELINE_BACKDATE_BLOCKED")
            .all()
        )
        assert len(logs) == 1
        assert logs[0].severity == "CRITICAL"

    def test_cutoff_requires_finance_note(self, db):
        tenant = _make_tenant(db, uuid.uuid4().hex[:8])
        user = _user(tenant.id)
        svc = AcceptanceComplianceService(db)
        today = date.today()
        last_start, _ = get_last_month_range(today)
        accepted = last_start + timedelta(days=1)
        uploaded = datetime.combine(today, datetime.min.time()) + timedelta(hours=10)
        with pytest.raises(HTTPException) as exc:
            svc.create_or_update_evidence(
                user,
                acceptance_order_id=1002,
                shipped_at=accepted - timedelta(days=10),
                logistics_signed_at=accepted - timedelta(days=5),
                customer_accepted_at=accepted,
                uploaded_at=uploaded,
            )
        assert exc.value.detail["code"] == CUTOFF_RISK_WARNING

        row = svc.create_or_update_evidence(
            user,
            acceptance_order_id=1002,
            shipped_at=accepted - timedelta(days=10),
            logistics_signed_at=accepted - timedelta(days=5),
            customer_accepted_at=accepted,
            uploaded_at=uploaded,
            finance_review_note="跨期收入确认已复核，客户盖章件齐备",
        )
        assert row.risk_flag == CUTOFF_RISK_WARNING
        assert row.finance_review_note

    def test_sha256_and_verify(self, db, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "app.services.acceptance_compliance_helpers.settings.UPLOAD_DIR",
            str(tmp_path),
        )
        tenant = _make_tenant(db, uuid.uuid4().hex[:8])
        user = _user(tenant.id)
        svc = AcceptanceComplianceService(db)
        content = b"%PDF-1.4 stamped acceptance"
        expected = compute_sha256(content)
        row = svc.create_or_update_evidence(
            user,
            acceptance_order_id=2001,
            shipped_at=date(2026, 3, 1),
            logistics_signed_at=date(2026, 3, 3),
            customer_accepted_at=date(2026, 3, 5),
            file_bytes=content,
            original_filename="sat.pdf",
            uploaded_at=datetime(2026, 3, 6, 9, 0, 0),
        )
        assert row.document_sha256 == expected
        assert row.file_size_bytes == len(content)

        ok = svc.verify_document_hash(user, row.id, expected_sha256=expected)
        assert ok["matched"] is True

        bad = svc.verify_document_hash(
            user, row.id, file_bytes=b"tampered content"
        )
        assert bad["matched"] is False
        critical = (
            db.query(AcceptanceComplianceAuditLog)
            .filter_by(tenant_id=tenant.id, event_type="HASH_VERIFY", severity="CRITICAL")
            .count()
        )
        assert critical >= 1


class TestConditionalRelease:
    def test_block_release_when_open_items(self, db):
        tenant = _make_tenant(db, uuid.uuid4().hex[:8])
        user = _user(tenant.id)
        svc = AcceptanceComplianceService(db)
        release = svc.create_conditional_release(
            user,
            acceptance_order_id=3001,
            acceptance_mode="CONDITIONAL",
            withheld_amount=Decimal("50000.00"),
            withheld_ratio=Decimal("0.1000"),
            items=[
                {
                    "title": "现场线缆标识整改",
                    "is_blocking": True,
                    "status": "OPEN",
                    "owner_name": "张三",
                }
            ],
        )
        assert release.release_status == "WITHHELD"
        with pytest.raises(HTTPException) as exc:
            svc.update_release_status(user, release.id, "READY_FOR_RELEASE")
        assert exc.value.detail["code"] == "OPEN_BLOCKING_ITEMS"

        item = release.items[0]
        svc.update_item_status(user, item.id, status_value="CLOSED")
        refreshed = svc.get_conditional_release(user, release.id)
        assert refreshed.release_status == "READY_FOR_RELEASE"
        assert refreshed.unlocked_at is not None
        auto = (
            db.query(AcceptanceComplianceAuditLog)
            .filter_by(tenant_id=tenant.id, event_type="AUTO_UNLOCK_RELEASE")
            .count()
        )
        assert auto == 1

    def test_unconditional_ready(self, db):
        tenant = _make_tenant(db, uuid.uuid4().hex[:8])
        user = _user(tenant.id)
        svc = AcceptanceComplianceService(db)
        release = svc.create_conditional_release(
            user,
            acceptance_order_id=3002,
            acceptance_mode="UNCONDITIONAL",
            withheld_amount=Decimal("0"),
        )
        assert release.release_status == "READY_FOR_RELEASE"


class TestTenantIsolation:
    def test_evidence_isolated_across_tenants(self, db):
        suffix = uuid.uuid4().hex[:8]
        tenant_a = _make_tenant(db, f"a{suffix}")
        tenant_b = _make_tenant(db, f"b{suffix}")
        svc = AcceptanceComplianceService(db)
        row_a = svc.create_or_update_evidence(
            _user(tenant_a.id, 11),
            acceptance_order_id=4001,
            shipped_at=date(2026, 3, 1),
            logistics_signed_at=date(2026, 3, 2),
            customer_accepted_at=date(2026, 3, 3),
            uploaded_at=datetime(2026, 3, 4),
        )
        row_b = svc.create_or_update_evidence(
            _user(tenant_b.id, 22),
            acceptance_order_id=4001,
            shipped_at=date(2026, 3, 1),
            logistics_signed_at=date(2026, 3, 2),
            customer_accepted_at=date(2026, 3, 3),
            uploaded_at=datetime(2026, 3, 4),
        )
        assert row_a.tenant_id == tenant_a.id
        assert row_b.tenant_id == tenant_b.id

        with pytest.raises(HTTPException):
            svc.get_evidence(_user(tenant_a.id, 11), row_b.id)

        visible = (
            db.query(AcceptanceComplianceEvidence)
            .filter_by(tenant_id=tenant_a.id)
            .all()
        )
        assert [r.id for r in visible] == [row_a.id]

    def test_conditional_isolated(self, db):
        suffix = uuid.uuid4().hex[:8]
        tenant_a = _make_tenant(db, f"ca{suffix}")
        tenant_b = _make_tenant(db, f"cb{suffix}")
        svc = AcceptanceComplianceService(db)
        rel_a = svc.create_conditional_release(
            _user(tenant_a.id),
            acceptance_order_id=5001,
            acceptance_mode="CONDITIONAL",
            withheld_amount=Decimal("1000"),
            items=[{"title": "A项", "is_blocking": True}],
        )
        svc.create_conditional_release(
            _user(tenant_b.id),
            acceptance_order_id=5001,
            acceptance_mode="CONDITIONAL",
            withheld_amount=Decimal("2000"),
            items=[{"title": "B项", "is_blocking": True}],
        )
        with pytest.raises(HTTPException):
            svc.get_conditional_release(_user(tenant_b.id), rel_a.id)
        rows = (
            db.query(ConditionalAcceptanceRelease)
            .filter_by(tenant_id=tenant_a.id)
            .all()
        )
        assert len(rows) == 1
        assert rows[0].withheld_amount == Decimal("1000.00") or float(
            rows[0].withheld_amount
        ) == 1000.0
