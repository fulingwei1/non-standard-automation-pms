# -*- coding: utf-8 -*-
"""IPO 内控主入口薄层门禁：拦截与放行双分支。"""

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException


@pytest.mark.unit
class TestPurchaseEntryGates:
    def test_avl_inactive_tenant_allows(self):
        from app.services.ipo_entry_gates.purchase import assert_purchase_supplier_avl

        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.assert_supplier_po_allowed",
            return_value={"allowed": True, "message": "兼容放行"},
        ):
            result = assert_purchase_supplier_avl(db, tenant_id=1, vendor_id=10)
        assert result["allowed"] is True

    def test_avl_blocked_raises_403(self):
        from app.services.ipo_entry_gates.purchase import assert_purchase_supplier_avl
        from app.services.supplier_onboarding.constants import SupplierOnboardingError

        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.assert_supplier_po_allowed",
            side_effect=SupplierOnboardingError("未入 AVL", "SUPPLIER_NOT_IN_AVL"),
        ):
            with pytest.raises(HTTPException) as exc:
                assert_purchase_supplier_avl(db, tenant_id=1, vendor_id=10)
        assert exc.value.status_code == 403
        assert exc.value.detail["error_code"] == "SUPPLIER_NOT_IN_AVL"

    def test_price_fairness_inactive_allows(self):
        from app.services.ipo_entry_gates.purchase import assert_purchase_price_fairness

        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.is_price_fairness_enforcement_active",
            return_value=False,
        ):
            result = assert_purchase_price_fairness(
                db, tenant_id=1, estimated_amount=50000, quotes=[]
            )
        assert result["allowed"] is True

    def test_price_fairness_blocks_without_quotes(self):
        from app.services.ipo_entry_gates.purchase import assert_purchase_price_fairness

        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.is_price_fairness_enforcement_active",
            return_value=True,
        ), patch(
            "app.services.ipo_entry_gates.purchase._load_ppf_thresholds",
            return_value=(Decimal("10000"), 3, Decimal("0.1"), True),
        ):
            with pytest.raises(HTTPException) as exc:
                assert_purchase_price_fairness(
                    db,
                    tenant_id=1,
                    estimated_amount=50000,
                    quotes=[],
                    is_single_source=False,
                )
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "PRICE_COMPARISON_GATE"

    def test_price_fairness_allows_with_three_quotes(self):
        from app.services.ipo_entry_gates.purchase import assert_purchase_price_fairness

        db = MagicMock()
        quotes = [
            {"unit_price": 10, "is_valid": True},
            {"unit_price": 11, "is_valid": True},
            {"unit_price": 12, "is_valid": True},
        ]
        with patch(
            "app.services.ipo_entry_gates.purchase.is_price_fairness_enforcement_active",
            return_value=True,
        ), patch(
            "app.services.ipo_entry_gates.purchase._load_ppf_thresholds",
            return_value=(Decimal("10000"), 3, Decimal("0.1"), True),
        ):
            result = assert_purchase_price_fairness(
                db,
                tenant_id=1,
                estimated_amount=50000,
                quotes=quotes,
                award_unit_price=10,
                historical_avg_price=10,
            )
        assert result["allowed"] is True

    def test_related_party_blocks_without_approval(self):
        from app.services.ipo_entry_gates.purchase import (
            assert_purchase_order_related_party,
        )

        party = SimpleNamespace(
            id=7, party_name="关联供应商A", relation_type="控股股东"
        )
        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.find_related_party_for_vendor",
            return_value=party,
        ):
            with pytest.raises(HTTPException) as exc:
                assert_purchase_order_related_party(
                    db, tenant_id=1, vendor_id=3, related_party_approved=False
                )
        assert exc.value.status_code == 403
        assert exc.value.detail["error_code"] == "RELATED_PARTY_APPROVAL_REQUIRED"

    def test_related_party_allows_with_approval_and_recusal(self):
        from app.services.ipo_entry_gates.purchase import (
            assert_purchase_order_related_party,
        )

        party = SimpleNamespace(
            id=7, party_name="关联供应商A", relation_type="控股股东"
        )
        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.purchase.find_related_party_for_vendor",
            return_value=party,
        ):
            result = assert_purchase_order_related_party(
                db,
                tenant_id=1,
                vendor_id=3,
                related_party_approved=True,
                related_party_recusal_done=True,
            )
        assert result["allowed"] is True


@pytest.mark.unit
class TestBomEntryGates:
    def test_release_inactive_allows(self):
        from app.services.ipo_entry_gates.bom import assert_bom_release_allowed

        bom = SimpleNamespace(id=1, project_id=9, machine_id=None)
        actor = SimpleNamespace(id=1, tenant_id=1)
        db = MagicMock()
        with patch(
            "app.services.ipo_entry_gates.bom.is_design_review_enforcement_active",
            return_value=False,
        ), patch(
            "app.services.ipo_entry_gates.bom.has_active_baseline_for_bom",
            return_value=None,
        ):
            result = assert_bom_release_allowed(
                db, tenant_id=1, actor=actor, bom=bom
            )
        assert result["allowed"] is True

    def test_release_blocks_without_design_review(self):
        from app.services.ipo_entry_gates.bom import assert_bom_release_allowed

        bom = SimpleNamespace(id=1, project_id=9, machine_id=None)
        actor = SimpleNamespace(id=1, tenant_id=1)
        db = MagicMock()
        db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )
        with patch(
            "app.services.ipo_entry_gates.bom.is_design_review_enforcement_active",
            return_value=True,
        ):
            # Simplify query chain for auto-find review → None
            chain = MagicMock()
            chain.filter.return_value = chain
            chain.order_by.return_value = chain
            chain.first.return_value = None
            db.query.return_value = chain
            with pytest.raises(HTTPException) as exc:
                assert_bom_release_allowed(
                    db, tenant_id=1, actor=actor, bom=bom
                )
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "DESIGN_REVIEW_REQUIRED"

    def test_mutation_blocks_frozen_baseline_without_ecn(self):
        from app.services.ipo_entry_gates.bom import assert_bom_mutation_allowed

        bom = SimpleNamespace(id=5, project_id=1, machine_id=None)
        frozen = SimpleNamespace(id=88, version="V1.0")
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = frozen
        with pytest.raises(HTTPException) as exc:
            assert_bom_mutation_allowed(db, tenant_id=1, bom=bom, ecn_id=None)
        assert exc.value.status_code == 403
        assert exc.value.detail["error_code"] == "BASELINE_FROZEN_REQUIRE_ECN"

    def test_mutation_allows_with_ecn(self):
        from app.services.ipo_entry_gates.bom import assert_bom_mutation_allowed

        bom = SimpleNamespace(id=5, project_id=1, machine_id=None)
        frozen = SimpleNamespace(id=88, version="V1.0")
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = frozen
        result = assert_bom_mutation_allowed(
            db, tenant_id=1, bom=bom, ecn_id=123
        )
        assert result["allowed"] is True


@pytest.mark.unit
class TestCostEntryGates:
    def test_rd_isolation_allows_unclassified(self):
        from app.services.ipo_entry_gates.cost import assert_rd_cost_posting_allowed

        db = MagicMock()
        mock_svc = MagicMock()
        mock_svc.check_and_intercept.return_value = SimpleNamespace(
            model_dump=lambda: {
                "allowed": True,
                "intercepted": False,
                "message": "未配置项目分类，放行",
            }
        )
        with patch(
            "app.services.ipo_entry_gates.cost.RdCostIsolationService",
            return_value=mock_svc,
        ):
            result = assert_rd_cost_posting_allowed(
                db,
                tenant_id=1,
                project_code="PJ260101001",
                attempt_type="TIMESHEET",
                amount=8,
            )
        assert result["allowed"] is True

    def test_rd_isolation_blocks_when_intercepted(self):
        from app.services.ipo_entry_gates.cost import assert_rd_cost_posting_allowed

        db = MagicMock()
        mock_svc = MagicMock()
        mock_svc.check_and_intercept.return_value = SimpleNamespace(
            model_dump=lambda: {
                "allowed": False,
                "intercepted": True,
                "message": "订单时点后禁止归集研发费用",
                "forced_account": "1471/5001",
                "requires_spinoff_approval": True,
                "log_id": 9,
            }
        )
        with patch(
            "app.services.ipo_entry_gates.cost.RdCostIsolationService",
            return_value=mock_svc,
        ):
            with pytest.raises(HTTPException) as exc:
                assert_rd_cost_posting_allowed(
                    db,
                    tenant_id=1,
                    project_code="PJ260101001",
                    attempt_type="EXPENSE",
                    amount=1000,
                    attempted_account="6604",
                )
        assert exc.value.status_code == 409
        assert exc.value.detail["error_code"] == "RD_CONTRACT_ISOLATION"


@pytest.mark.unit
class TestAcceptanceEntryGates:
    def test_final_without_evidence_blocked(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_final_acceptance_evidence,
        )

        order = SimpleNamespace(
            acceptance_type="FINAL",
            overall_result=None,
            customer_signed_file_path=None,
            evidence_type=None,
            seal_type=None,
            customer_signed_at=None,
        )
        with pytest.raises(HTTPException) as exc:
            assert_final_acceptance_evidence(
                order, overall_result="PASSED", hard_block=True
            )
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "FINAL_SIGNED_EVIDENCE_REQUIRED"

    def test_final_with_evidence_allows(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_final_acceptance_evidence,
        )

        order = SimpleNamespace(
            acceptance_type="FINAL",
            customer_signed_file_path="/a.pdf",
            evidence_type="FINAL_REPORT",
            seal_type="CUSTOMER_OFFICIAL",
            customer_signed_at=datetime(2026, 7, 1),
        )
        result = assert_final_acceptance_evidence(
            order, overall_result="PASSED", hard_block=True
        )
        assert result["allowed"] is True

    def test_non_final_skips_evidence(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_final_acceptance_evidence,
        )

        order = SimpleNamespace(acceptance_type="FAT")
        result = assert_final_acceptance_evidence(
            order, overall_result="PASSED", hard_block=True
        )
        assert result["required"] is False

    def test_timeline_backdate_blocked(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_acceptance_timeline_dates,
        )

        with pytest.raises(HTTPException) as exc:
            assert_acceptance_timeline_dates(
                shipped_at=date(2026, 7, 10),
                logistics_signed_at=date(2026, 7, 1),
                customer_accepted_at=date(2026, 7, 15),
            )
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "TIMELINE_BACKDATE_BLOCKED"

    def test_retention_withheld_blocks_payment(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_payment_retention_unlocked,
        )

        release = SimpleNamespace(
            id=1,
            release_status="WITHHELD",
            withheld_amount=Decimal("10000"),
            items=[SimpleNamespace(is_blocking=True, status="OPEN")],
        )
        db = MagicMock()
        chain = MagicMock()
        chain.options.return_value = chain
        chain.filter.return_value = chain
        chain.all.return_value = [release]
        db.query.return_value = chain

        with pytest.raises(HTTPException) as exc:
            assert_payment_retention_unlocked(db, tenant_id=1, project_id=99)
        assert exc.value.status_code == 400
        assert exc.value.detail["error_code"] == "OPEN_BLOCKING_ITEMS"

    def test_retention_released_allows_payment(self):
        from app.services.ipo_entry_gates.acceptance import (
            assert_payment_retention_unlocked,
        )

        release = SimpleNamespace(
            id=1,
            release_status="RELEASED",
            withheld_amount=Decimal("0"),
            items=[],
        )
        db = MagicMock()
        chain = MagicMock()
        chain.options.return_value = chain
        chain.filter.return_value = chain
        chain.all.return_value = [release]
        db.query.return_value = chain

        result = assert_payment_retention_unlocked(db, tenant_id=1, project_id=99)
        assert result["allowed"] is True
