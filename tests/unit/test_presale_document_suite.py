# -*- coding: utf-8 -*-
"""售前五件套：技术协议 / 商务合同草稿 / 红线 / 失步 / 导出 / 租户隔离。"""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.modules.presale.services.document_suite import content_builder, hashing, redline_service
from app.modules.presale.services.document_suite.contract_draft_service import (
    generate_contract_draft,
)
from app.modules.presale.services.document_suite.export_service import (
    _agreement_to_docx,
    _agreement_to_pdf,
    _contract_to_docx,
    _contract_to_pdf,
)
from app.modules.presale.services.document_suite.technical_agreement_service import (
    finalize_technical_agreement,
    generate_technical_agreement,
    update_technical_agreement_content,
)
from app.modules.presale.services.document_suite.version_chain import (
    mark_downstream_out_of_sync,
)


def _user(tenant_id=1, user_id=9):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=False, is_active=True)


def _redline_config(**kwargs):
    base = dict(
        id=1,
        tenant_id=1,
        min_advance_ratio=Decimal("30"),
        min_pre_ship_collected_ratio=Decimal("70"),
        max_warranty_retention_ratio=Decimal("10"),
        max_warranty_months=12,
        min_gross_margin=Decimal("15"),
        max_penalty_ratio=Decimal("20"),
        is_active=True,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


@pytest.mark.unit
class TestHashingAndContent:
    def test_stable_hash_is_deterministic(self):
        a = hashing.stable_hash({"b": 1, "a": 2})
        b = hashing.stable_hash({"a": 2, "b": 1})
        assert a == b
        assert len(a) == 64

    def test_build_technical_agreement_content(self):
        content = content_builder.build_technical_agreement_content(
            customer_name="ACME",
            opportunity_name="EOL线",
            plan={
                "overview": "整线方案",
                "process_route": "上料-测试-下料",
                "stations": [{"name": "ICT", "modules": [{"name": "探针模组"}]}],
                "key_specs": {"ct": 12, "yield": 99, "oee": 88, "cpk": 1.67},
            },
            requirements=[{"ct_seconds": 12, "acceptance_criteria": "连续试产达标"}],
        )
        assert content["equipment_specs"]["overview"] == "整线方案"
        assert content["stations"][0]["name"] == "ICT"
        assert content["acceptance_metrics"]["cycle_time_sec"] == 12
        assert content["acceptance_metrics"]["yield_pct"] == 99
        assert content["warranty_boundary"]["post_final_acceptance_billable"] is True
        assert any("COGS" in x for x in content["exclusions"])

    def test_build_contract_draft_content(self):
        content = content_builder.build_contract_draft_content(
            opportunity_name="EOL线",
            quote_code="Q001",
            total_amount=Decimal("100000"),
            tax_rate=Decimal("13"),
            technical_agreement_id=3,
            technical_agreement_version=2,
            payment_plan=content_builder.default_payment_plan(),
        )
        assert content["subject"]["technical_agreement_ref"]["id"] == 3
        assert content["pricing"]["total_amount_with_tax"] == 100000.0
        assert len(content["payment_milestones"]) == 4


@pytest.mark.unit
class TestRedlineDeviations:
    def test_detects_advance_margin_penalty_and_warranty(self):
        plan = [
            {"type": "ADVANCE", "ratio": 10},
            {"type": "DELIVERY", "ratio": 40},
            {"type": "ACCEPTANCE", "ratio": 40},
            {"type": "WARRANTY", "ratio": 15},
        ]
        deviations = redline_service.evaluate_redline_deviations(
            payment_plan=plan,
            warranty_months=24,
            gross_margin=8,
            penalty_ratio=30,
            config=_redline_config(),
        )
        codes = {d["code"] for d in deviations}
        assert "ADVANCE_BELOW_MIN" in codes
        assert "PRE_SHIP_COLLECTED_BELOW_MIN" in codes
        assert "WARRANTY_RETENTION_ABOVE_MAX" in codes
        assert "WARRANTY_MONTHS_ABOVE_MAX" in codes
        assert "GROSS_MARGIN_BELOW_REDLINE" in codes
        assert "PENALTY_ABOVE_MAX" in codes
        assert all(d["needs_special_approval"] for d in deviations)

    def test_clean_plan_has_no_deviations(self):
        plan = content_builder.default_payment_plan()
        deviations = redline_service.evaluate_redline_deviations(
            payment_plan=plan,
            warranty_months=12,
            gross_margin=20,
            penalty_ratio=10,
            config=_redline_config(),
        )
        assert deviations == []


@pytest.mark.unit
class TestExports:
    def test_agreement_docx_and_pdf(self):
        row = SimpleNamespace(
            id=1,
            title="技术协议-V1",
            version_no=1,
            status="DRAFT",
            content=content_builder.build_technical_agreement_content(
                opportunity_name="Demo",
                plan={"stations": [{"name": "A"}], "overview": "ov"},
            ),
        )
        docx = _agreement_to_docx(row)
        pdf = _agreement_to_pdf(row)
        assert docx[:2] == b"PK"
        assert pdf.startswith(b"%PDF")

    def test_contract_docx_and_pdf(self):
        row = SimpleNamespace(
            id=2,
            title="合同草稿-V1",
            version_no=1,
            status="DRAFT",
            payment_plan=content_builder.default_payment_plan(),
            redline_deviations=[
                {
                    "code": "ADVANCE_BELOW_MIN",
                    "severity": "HIGH",
                    "message": "预付款偏低",
                }
            ],
            content=content_builder.build_contract_draft_content(
                opportunity_name="Demo",
                quote_code="Q1",
                total_amount=Decimal("1"),
            ),
        )
        assert _contract_to_docx(row)[:2] == b"PK"
        assert _contract_to_pdf(row).startswith(b"%PDF")


@pytest.mark.unit
class TestTechnicalAgreementService:
    def test_tenant_isolation_rejects_other_tenant_opportunity(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc:
            generate_technical_agreement(db, _user(tenant_id=1), opportunity_id=99)
        assert exc.value.status_code == 404

    def test_generate_creates_draft_from_upstream(self):
        user = _user()
        opp = SimpleNamespace(id=5, tenant_id=1, opp_name="线体", opp_code="OPP001")
        created = SimpleNamespace(
            id=1,
            tenant_id=1,
            opportunity_id=5,
            ticket_id=None,
            flow_id=None,
            requirement_freeze_id=None,
            proposal_id=None,
            solution_version=None,
            version_no=1,
            status="DRAFT",
            title="技术协议-OPP001-V1",
            content={"stations": []},
            source_snapshot={"requirement": {}, "proposal": {}},
            source_hash="abc",
            sync_status="IN_SYNC",
            out_of_sync_reasons=[],
            acceptance_synced_at=None,
            acceptance_sync_ref=None,
            created_by=9,
            finalized_by=None,
            finalized_at=None,
            is_active=True,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        db = MagicMock()
        with patch(
            "app.modules.presale.services.document_suite.technical_agreement_service.collect_agreement_upstream",
            return_value={
                "opportunity": opp,
                "freeze": None,
                "ticket": None,
                "flow": None,
                "requirements": [],
                "plan": {"overview": "demo"},
                "source_snapshot": {"requirement": {}, "proposal": {}},
                "source_hash": "abc",
                "proposal_id": None,
                "solution_version": None,
            },
        ), patch(
            "app.modules.presale.services.document_suite.technical_agreement_service._next_version",
            return_value=1,
        ), patch(
            "app.modules.presale.services.document_suite.technical_agreement_service._supersede_active_drafts",
        ), patch(
            "app.modules.presale.services.document_suite.technical_agreement_service.PresaleTechnicalAgreement",
            return_value=created,
        ):
            # existing same-hash lookup returns None
            db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None
            result = generate_technical_agreement(db, user, opportunity_id=5)
            assert result["status"] == "DRAFT"
            assert result["opportunity_id"] == 5
            db.add.assert_called()
            db.commit.assert_called()

    def test_finalize_rejects_wrong_tenant(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc:
            finalize_technical_agreement(db, _user(tenant_id=2), agreement_id=1)
        assert exc.value.status_code == 404

    def test_update_content_locked_when_finalized(self):
        row = SimpleNamespace(id=1, tenant_id=1, status="FINALIZED", content={})
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = row
        with pytest.raises(HTTPException) as exc:
            update_technical_agreement_content(db, _user(), 1, {"a": 1})
        assert exc.value.status_code == 400


@pytest.mark.unit
class TestContractDraftAndOutOfSync:
    def test_generate_contract_requires_approved_quote(self):
        user = _user()
        opp = SimpleNamespace(id=5, tenant_id=1, opp_name="线体", opp_code="OPP001")
        quote = SimpleNamespace(
            id=8, tenant_id=1, opportunity_id=5, status="DRAFT", quote_code="Q1"
        )
        db = MagicMock()

        def query_side_effect(model):
            name = getattr(model, "__name__", str(model))
            q = MagicMock()
            if "Opportunity" in name:
                q.filter.return_value.first.return_value = opp
            elif "Quote" in name and "Version" not in name and "Item" not in name:
                q.filter.return_value.first.return_value = quote
            else:
                q.filter.return_value.first.return_value = None
                q.filter.return_value.order_by.return_value.first.return_value = None
                q.filter.return_value.all.return_value = []
            return q

        db.query.side_effect = query_side_effect
        with pytest.raises(HTTPException) as exc:
            generate_contract_draft(db, user, opportunity_id=5, quote_id=8)
        assert exc.value.status_code == 400
        assert "批准" in str(exc.value.detail)

    def test_mark_out_of_sync_on_hash_drift(self):
        user = _user()
        opp = SimpleNamespace(id=5, tenant_id=1, opp_name="线体")
        agreement = SimpleNamespace(
            id=3,
            tenant_id=1,
            opportunity_id=5,
            is_active=True,
            status="DRAFT",
            source_hash="old-hash",
            sync_status="IN_SYNC",
            out_of_sync_reasons=None,
        )
        draft = SimpleNamespace(
            id=4,
            tenant_id=1,
            opportunity_id=5,
            is_active=True,
            status="DRAFT",
            source_hash="old-contract",
            source_snapshot={
                "quote": {"quote_id": 1, "quote_version_id": 1},
                "technical_agreement": {"source_hash": "old-hash"},
            },
            technical_agreement_id=3,
            contract_template_id=None,
            sync_status="IN_SYNC",
            out_of_sync_reasons=None,
        )

        db = MagicMock()

        def query_side_effect(model):
            name = getattr(model, "__name__", str(model))
            q = MagicMock()
            if name.endswith("Opportunity") or name == "Opportunity":
                q.filter.return_value.first.return_value = opp
            elif "PresaleTechnicalAgreement" in name:
                q.filter.return_value.all.return_value = [agreement]
                q.filter.return_value.order_by.return_value.first.return_value = agreement
                q.filter.return_value.first.return_value = agreement
            elif "PresaleContractDraft" in name:
                q.filter.return_value.all.return_value = [draft]
                q.filter.return_value.order_by.return_value.first.return_value = draft
            else:
                q.filter.return_value.first.return_value = None
                q.filter.return_value.order_by.return_value.first.return_value = None
                q.filter.return_value.all.return_value = []
            return q

        db.query.side_effect = query_side_effect

        with patch(
            "app.modules.presale.services.document_suite.version_chain.current_upstream_hashes",
            return_value={
                "agreement_hash": "new-hash",
                "quote": None,
                "quote_snap": {
                    "quote_id": 2,
                    "quote_version_id": 9,
                    "selected_tier": None,
                    "total_amount": None,
                    "status": None,
                },
                "contract_hash_without_template": "x",
                "ticket": None,
                "flow": None,
                "freeze": None,
                "agreement_upstream": {},
            },
        ):
            result = mark_downstream_out_of_sync(db, user, 5)

        assert "technical_agreement:3" in result["marked"]
        assert agreement.status == "OUT_OF_SYNC"
        assert agreement.sync_status == "OUT_OF_SYNC"
        assert "contract_draft:4" in result["marked"]
        assert draft.status == "OUT_OF_SYNC"

    def test_cross_tenant_suite_rejected(self):
        from app.modules.presale.services.document_suite.version_chain import (
            get_document_suite,
        )

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc:
            get_document_suite(db, _user(tenant_id=1), opportunity_id=99)
        assert exc.value.status_code == 404
