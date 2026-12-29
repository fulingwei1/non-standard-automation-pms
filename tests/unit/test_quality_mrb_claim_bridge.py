# -*- coding: utf-8 -*-
"""quality_mrb_claim_bridge 独立模块单元测试。"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.production.quality_inspection import QualityInspection
from app.models.quality_mrb_claim_bridge import (
    QualityCostEntry,
    QualityIsolationLot,
    QualityNcr,
    SupplierQualityClaim,
)
from app.models.tenant import Tenant
from app.models.user import User
from app.services.quality_mrb_claim_bridge import constants as C
from app.services.quality_mrb_claim_bridge.claim_service import (
    create_supplier_claim,
    export_claims_csv,
)
from app.services.quality_mrb_claim_bridge.gates import (
    assert_batch_issuable,
    is_batch_isolated,
)
from app.services.quality_mrb_claim_bridge.money import money
from app.services.quality_mrb_claim_bridge.mrb_service import submit_mrb_decision
from app.services.quality_mrb_claim_bridge.ncr_service import sync_fail_inspection_to_ncr


def _make_tenant(db, suffix: str) -> Tenant:
    row = Tenant(
        tenant_code=f"qmb_{suffix}",
        tenant_name=f"QMB Tenant {suffix}",
        status="ACTIVE",
    )
    db.add(row)
    db.flush()
    return row


def _user(db, *, tenant_id=None, suffix=None):
    suffix = suffix or uuid4().hex[:8]
    if tenant_id is None:
        tenant_id = _make_tenant(db, suffix).id
    user = User(
        username=f"qa_{suffix}",
        employee_no=f"E{suffix}",
        password_hash="x",
        is_active=True,
        tenant_id=tenant_id,
        real_name="质检员",
    )
    db.add(user)
    db.flush()
    return user


def _inspection(db, user, *, result="FAIL", itype="IQC", batch="BAT-001", qty=10):
    row = QualityInspection(
        tenant_id=user.tenant_id,
        inspection_no=f"QI{uuid4().hex[:10]}",
        inspection_type=itype,
        inspection_date=datetime.now(timezone.utc).replace(tzinfo=None),
        inspector_id=user.id,
        inspection_qty=qty,
        qualified_qty=0,
        defect_qty=qty,
        inspection_result=result,
        batch_no=batch,
        material_id=101,
        defect_type="DIM",
        defect_description="尺寸超差",
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture
def qa_user(db_session):
    admin = db_session.query(User).filter_by(username="admin").first()
    if admin and admin.tenant_id:
        return _user(db_session, tenant_id=admin.tenant_id)
    return _user(db_session)


class TestFailInspectionIsolation:
    def test_fail_creates_ncr_and_locks_lot(self, db_session, qa_user):
        inspection = _inspection(db_session, qa_user)
        result = sync_fail_inspection_to_ncr(
            db_session,
            qa_user,
            inspection.id,
            project_id=7,
            purchase_order_id=88,
            vendor_id=55,
            evidence_links=["https://example.com/a.jpg"],
        )
        assert result["replayed"] is False
        assert result["ncr"]["status"] == C.NCR_MRB_PENDING
        assert result["isolation"]["status"] == C.LOT_ISOLATED
        assert result["isolation"]["locked"] is True
        assert is_batch_isolated(
            db_session, qa_user.tenant_id, batch_no="BAT-001", material_id=101
        )
        with pytest.raises(HTTPException) as exc:
            assert_batch_issuable(
                db_session, qa_user.tenant_id, batch_no="BAT-001", material_id=101
            )
        assert exc.value.status_code == 409

    def test_idempotent_by_inspection_and_request_id(self, db_session, qa_user):
        inspection = _inspection(db_session, qa_user, batch="BAT-IDEM")
        key = str(uuid4())
        first = sync_fail_inspection_to_ncr(
            db_session, qa_user, inspection.id, vendor_id=1, request_id=key
        )
        second = sync_fail_inspection_to_ncr(
            db_session, qa_user, inspection.id, vendor_id=1, request_id=key
        )
        third = sync_fail_inspection_to_ncr(
            db_session, qa_user, inspection.id, vendor_id=1
        )
        assert first["replayed"] is False
        assert second["replayed"] is True
        assert third["replayed"] is True
        assert (
            db_session.query(QualityNcr)
            .filter_by(tenant_id=qa_user.tenant_id, source_inspection_id=inspection.id)
            .count()
            == 1
        )


class TestMrbDispositions:
    def _ncr(self, db, user, batch="BAT-MRB"):
        inspection = _inspection(db, user, batch=batch)
        return sync_fail_inspection_to_ncr(
            db,
            user,
            inspection.id,
            project_id=9,
            purchase_order_id=77,
            vendor_id=33,
        )

    def test_return_replace_creates_return_and_urgent_purchase(self, db_session, qa_user):
        seeded = self._ncr(db_session, qa_user, batch="BAT-RET")
        ncr_id = seeded["ncr"]["id"]
        result = submit_mrb_decision(
            db_session, qa_user, ncr_id, C.DISP_RETURN, request_id=str(uuid4())
        )
        types = {d["doc_type"] for d in result["downstream_docs"]}
        assert C.DOC_RETURN in types
        assert C.DOC_URGENT in types
        lot = db_session.query(QualityIsolationLot).filter_by(ncr_id=ncr_id).one()
        assert lot.status == C.LOT_CONSUMED

    def test_rework_posts_coq_with_decimal_precision(self, db_session, qa_user):
        seeded = self._ncr(db_session, qa_user, batch="BAT-RWK")
        ncr_id = seeded["ncr"]["id"]
        result = submit_mrb_decision(
            db_session,
            qa_user,
            ncr_id,
            C.DISP_REWORK,
            rework_hours="2.5",
            labor_rate="80.125",
            material_cost="10.005",
        )
        amounts = [money(c["amount"]) for c in result["cost_entries"]]
        # 2.5 * 80.125 = 200.3125 -> 200.31; material 10.01
        assert money("200.31") in amounts
        assert money("10.01") in amounts
        total = sum(amounts, money(0))
        assert total == money("210.32")
        assert (
            db_session.query(QualityCostEntry)
            .filter_by(tenant_id=qa_user.tenant_id, ncr_id=ncr_id)
            .count()
            >= 2
        )

    def test_concession_requires_risk_and_sign(self, db_session, qa_user):
        seeded = self._ncr(db_session, qa_user, batch="BAT-CON")
        with pytest.raises(HTTPException) as exc:
            submit_mrb_decision(
                db_session, qa_user, seeded["ncr"]["id"], C.DISP_CONCESSION
            )
        assert exc.value.status_code == 422

        result = submit_mrb_decision(
            db_session,
            qa_user,
            seeded["ncr"]["id"],
            C.DISP_CONCESSION,
            risk_assessment="尺寸偏差不影响装配功能",
            approver_id=qa_user.id,
            approver_sign="Eng-Zhang",
        )
        assert result["isolation"]["locked"] is False
        assert result["isolation"]["status"] == C.LOT_RELEASED
        assert not is_batch_isolated(
            db_session, qa_user.tenant_id, batch_no="BAT-CON", material_id=101
        )

    def test_scrap_records_loss(self, db_session, qa_user):
        seeded = self._ncr(db_session, qa_user, batch="BAT-SCP")
        result = submit_mrb_decision(
            db_session,
            qa_user,
            seeded["ncr"]["id"],
            C.DISP_SCRAP,
            scrap_amount="123.456",
        )
        assert result["downstream_docs"][0]["doc_type"] == C.DOC_SCRAP
        assert money(result["cost_entries"][0]["amount"]) == money("123.46")


class TestSupplierClaimAndTenant:
    def test_claim_decimal_and_csv(self, db_session, qa_user):
        inspection = _inspection(db_session, qa_user, batch="BAT-CLM")
        ncr = sync_fail_inspection_to_ncr(
            db_session, qa_user, inspection.id, vendor_id=66, project_id=3
        )
        submit_mrb_decision(
            db_session, qa_user, ncr["ncr"]["id"], C.DISP_RETURN, request_id=str(uuid4())
        )
        claim = create_supplier_claim(
            db_session,
            qa_user,
            ncr["ncr"]["id"],
            C.CLAIM_REWORK,
            "99.999",
            evidence_links=["https://example.com/e.pdf"],
            request_id=str(uuid4()),
        )
        assert money(claim["claim"]["amount"]) == money("100.00")
        csv_text = export_claims_csv(db_session, qa_user)
        assert "100.00" in csv_text
        assert claim["claim"]["claim_no"] in csv_text

    def test_claim_idempotent(self, db_session, qa_user):
        inspection = _inspection(db_session, qa_user, batch="BAT-CLM2")
        ncr = sync_fail_inspection_to_ncr(
            db_session, qa_user, inspection.id, vendor_id=66
        )
        key = str(uuid4())
        a = create_supplier_claim(
            db_session, qa_user, ncr["ncr"]["id"], C.CLAIM_RETURN, "50", request_id=key
        )
        b = create_supplier_claim(
            db_session, qa_user, ncr["ncr"]["id"], C.CLAIM_RETURN, "50", request_id=key
        )
        assert a["replayed"] is False
        assert b["replayed"] is True
        assert (
            db_session.query(SupplierQualityClaim)
            .filter_by(tenant_id=qa_user.tenant_id, ncr_id=ncr["ncr"]["id"])
            .count()
            == 1
        )

    def test_tenant_isolation(self, db_session):
        user_a = _user(db_session, suffix="ta")
        user_b = _user(db_session, suffix="tb")
        assert user_a.tenant_id != user_b.tenant_id
        insp_a = _inspection(db_session, user_a, batch="BAT-T1")
        insp_b = _inspection(db_session, user_b, batch="BAT-T2")
        sync_fail_inspection_to_ncr(db_session, user_a, insp_a.id, vendor_id=1)
        sync_fail_inspection_to_ncr(db_session, user_b, insp_b.id, vendor_id=2)

        assert (
            db_session.query(QualityNcr).filter_by(tenant_id=user_a.tenant_id).count()
            == db_session.query(QualityIsolationLot)
            .filter_by(tenant_id=user_a.tenant_id)
            .count()
            == 1
        )
        assert (
            db_session.query(QualityNcr).filter_by(tenant_id=user_b.tenant_id).count()
            == db_session.query(QualityIsolationLot)
            .filter_by(tenant_id=user_b.tenant_id)
            .count()
            == 1
        )
        assert is_batch_isolated(db_session, user_a.tenant_id, batch_no="BAT-T1")
        assert not is_batch_isolated(db_session, user_a.tenant_id, batch_no="BAT-T2")
        assert is_batch_isolated(db_session, user_b.tenant_id, batch_no="BAT-T2")
