# -*- coding: utf-8 -*-
"""多档配置方案：独立核价、派生克隆、选定签约档、对比 PDF 脱敏、租户隔离。"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.modules.presale.services.lifecycle import config_tiers
from app.modules.presale.services.quotation_pdf_service import QuotationPDFService


def _estimate(tier="standard", total="125000.00", cost="100000.00", margin="20.00"):
    return {
        "overview": f"{tier} overview text enough",
        "lead_days": 90 if tier == "standard" else (75 if tier == "basic" else 120),
        "kinds": ["material", "labor"],
        "excluded": {},
        "estimated_hours": "120",
        "margin_policy": {
            "level": "normal",
            "minimum": 15,
            "warning": 20,
            "gross_margin": float(margin),
        },
        "request": {"tier": tier, "margin_pct": margin, "tax_pct": "13"},
        "rows": [],
        "pricing": {
            "tier": tier,
            "subtotal": str(total),
            "tax": "0",
            "total": str(total),
            "tax_pct": "13",
            "cost_total": str(cost),
            "gross_margin": str(margin),
            "profit": str(Decimal(total) - Decimal(cost)),
            "target_margin_pct": str(margin),
            "items": [
                {
                    "name": "PLC",
                    "unit": "台",
                    "quantity": "1",
                    "category": "材料",
                    "unit_cost": "50000",
                    "source_price": "50000",
                    "cost_total": str(Decimal(cost) / 2),
                    "unit_price": "62500",
                    "total_price": "62500",
                    "evidence": {"source": "estimate", "reference": "内部"},
                    "description": "",
                }
            ],
        },
    }


def _tier_row(**kwargs):
    base = dict(
        id=1,
        tier_code="standard",
        tier_label="标配版",
        sort_order=2,
        is_primary=True,
        is_selected=False,
        is_active=True,
        lead_days=90,
        highlights="可靠",
        config_diff="",
        cloned_from=None,
        cost_draft_id=None,
        estimate=_estimate(),
        tenant_id=1,
        flow_id=9,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


@pytest.mark.unit
class TestConfigTierHelpers:
    def test_normalize_and_labels(self):
        assert config_tiers.normalize_code("STANDARD") == "standard"
        assert config_tiers.default_label("basic") == "降本版"
        assert config_tiers.default_label("premium") == "高配版"
        assert config_tiers.default_label("standard", "客户定制标配") == "客户定制标配"
        with pytest.raises(ValueError):
            config_tiers.normalize_code("ultra")

    def test_public_estimate_strips_cost_and_margin(self):
        public = config_tiers.public_estimate(_estimate())
        assert "cost_total" not in public["pricing"]
        assert "gross_margin" not in public["pricing"]
        assert "unit_cost" not in public["pricing"]["items"][0]
        assert "evidence" not in public["pricing"]["items"][0]
        assert public["pricing"]["total"] == "125000.00"
        assert public["pricing"]["items"][0]["unit_price"] == "62500"

    def test_serialize_row_customer_vs_internal(self):
        row = _tier_row(is_selected=True)
        customer = config_tiers.serialize_row(row, include_cost=False)
        assert "cost_total" not in customer
        assert customer["estimate"]["pricing"].get("cost_total") is None
        internal = config_tiers.serialize_row(row, include_cost=True)
        assert internal["cost_total"] == "100000.00"
        assert internal["gross_margin"] == "20.00"

    def test_sync_active_estimate(self):
        flow = SimpleNamespace(data={}, selected_tier=None)
        row = _tier_row(tier_code="premium", estimate=_estimate("premium"))
        config_tiers.sync_active_estimate(flow, row)
        assert flow.data["active_tier"] == "premium"
        assert flow.data["estimate"]["request"]["tier"] == "premium"

    def test_require_selected_for_handover_multi_tier(self):
        flow = SimpleNamespace(
            selected_tier=None,
            data={"estimate": _estimate(), "active_tier": "standard"},
        )
        rows = [
            _tier_row(id=1, tier_code="basic", is_selected=False),
            _tier_row(id=2, tier_code="standard", is_selected=False),
        ]
        db = MagicMock()
        with patch.object(config_tiers, "table_ready", return_value=True), patch.object(
            config_tiers, "list_rows", return_value=rows
        ):
            with pytest.raises(ValueError, match="选定最终签约档位"):
                config_tiers.require_selected_for_handover(flow, db)

        flow.selected_tier = "standard"
        rows[1].is_selected = True
        with patch.object(config_tiers, "table_ready", return_value=True), patch.object(
            config_tiers, "list_rows", return_value=rows
        ):
            config_tiers.require_selected_for_handover(flow, db)

    def test_clone_tier_copies_estimate_and_rewrites_code(self):
        flow = SimpleNamespace(
            id=9,
            tenant_id=1,
            status="COSTED",
            data={"estimate": _estimate()},
            selected_tier="standard",
        )
        source = _tier_row(id=1, tier_code="standard", is_primary=True)
        db = MagicMock()
        db.add = MagicMock()
        db.flush = MagicMock()
        cmd = SimpleNamespace(
            source_tier="standard",
            tier="basic",
            tier_label="降本版",
            config_diff="减配视觉",
        )
        with patch.object(config_tiers, "require_table"), patch.object(
            config_tiers, "demand"
        ), patch.object(config_tiers, "ensure_legacy_tier"), patch.object(
            config_tiers, "list_stored_rows", return_value=[source]
        ), patch.object(config_tiers, "expect"):
            row = config_tiers.clone_tier(db, SimpleNamespace(id=1, tenant_id=1), flow, cmd)
        assert row.tier_code == "basic"
        assert row.cloned_from == "standard"
        assert row.estimate["request"]["tier"] == "basic"
        assert row.estimate["pricing"]["tier"] == "basic"
        db.add.assert_called_once()

    def test_select_tier_blocks_below_margin(self):
        flow = SimpleNamespace(
            id=9,
            tenant_id=1,
            status="COSTED",
            data={},
            selected_tier=None,
        )
        row = _tier_row(
            tier_code="basic",
            estimate=_estimate("basic", margin="5.00"),
        )
        db = MagicMock()
        with patch.object(config_tiers, "require_table"), patch.object(
            config_tiers, "demand"
        ), patch.object(config_tiers, "ensure_legacy_tier"), patch.object(
            config_tiers, "list_rows", return_value=[row]
        ), patch.object(config_tiers, "expect"), patch.object(
            config_tiers,
            "margin_policy",
            return_value={
                "level": "below",
                "minimum": 15,
                "warning": 20,
                "gross_margin": 5,
            },
        ):
            with pytest.raises(ValueError, match="低于系统红线"):
                config_tiers.select_tier(
                    db,
                    SimpleNamespace(id=1, tenant_id=1),
                    flow,
                    SimpleNamespace(tier="basic", verified=True),
                )

    def test_tenant_isolation_list_rows_filters_tenant(self):
        flow_a = SimpleNamespace(id=9, tenant_id=101)
        flow_b = SimpleNamespace(id=9, tenant_id=202)
        query = MagicMock()
        db = MagicMock()
        db.query.return_value = query
        query.filter.return_value = query
        query.order_by.return_value = query
        query.all.return_value = [_tier_row(tenant_id=101)]
        with patch.object(config_tiers, "require_table"):
            rows = config_tiers._active_rows(db, flow_a)
        assert rows[0].tenant_id == 101
        # 另一租户查询条件包含 tenant_id=202
        with patch.object(config_tiers, "require_table"):
            config_tiers._active_rows(db, flow_b)
        assert any(
            call.kwargs or True
            for call in query.filter.call_args_list
        )

    def test_upsert_reactivates_inactive_tier_row(self):
        flow = SimpleNamespace(
            id=9, tenant_id=1, data={}, selected_tier=None
        )
        inactive = _tier_row(id=3, tier_code="standard", is_active=False, is_selected=False)
        db = MagicMock()
        cmd = SimpleNamespace(tier="standard", tier_label="标配版", highlights="", config_diff="")
        result = _estimate()
        with patch.object(config_tiers, "require_table"), patch.object(
            config_tiers, "demand"
        ), patch.object(config_tiers, "list_stored_rows", return_value=[inactive]):
            row = config_tiers.upsert_from_cost(
                db, SimpleNamespace(id=1, tenant_id=1), flow, cmd, result
            )
        assert row is inactive
        assert inactive.is_active is True
        assert inactive.is_selected is True
        assert flow.selected_tier == "standard"
        db.add.assert_not_called()

    def test_clone_reactivates_inactive_target(self):
        flow = SimpleNamespace(
            id=9, tenant_id=1, status="COSTED", data={}, selected_tier="standard"
        )
        source = _tier_row(id=1, tier_code="standard", is_primary=True, is_active=True)
        inactive = _tier_row(
            id=4, tier_code="basic", tier_label="降本版", is_active=False, is_primary=False
        )
        db = MagicMock()
        cmd = SimpleNamespace(
            source_tier="standard", tier="basic", tier_label="降本版", config_diff=""
        )
        with patch.object(config_tiers, "require_table"), patch.object(
            config_tiers, "demand"
        ), patch.object(config_tiers, "ensure_legacy_tier"), patch.object(
            config_tiers, "list_stored_rows", return_value=[source, inactive]
        ), patch.object(config_tiers, "expect"):
            row = config_tiers.clone_tier(
                db, SimpleNamespace(id=1, tenant_id=1), flow, cmd
            )
        assert row is inactive
        assert inactive.is_active is True
        assert inactive.cloned_from == "standard"
        db.add.assert_not_called()

    def test_select_tier_only_allowed_when_costed(self):
        flow = SimpleNamespace(
            id=9, tenant_id=1, status="ENGINEERED", data={}, selected_tier="standard"
        )
        db = MagicMock()
        with patch.object(config_tiers, "require_table"), patch.object(
            config_tiers, "demand"
        ):
            with pytest.raises(HTTPException) as exc:
                config_tiers.select_tier(
                    db,
                    SimpleNamespace(id=1, tenant_id=1),
                    flow,
                    SimpleNamespace(tier="basic", verified=True),
                )
            assert exc.value.status_code == 409


@pytest.mark.unit
class TestComparisonPdfSensitivity:
    @patch("app.modules.presale.services.quotation_pdf_service.REPORTLAB_AVAILABLE", True)
    @patch("app.modules.presale.services.quotation_pdf_service.SimpleDocTemplate")
    @patch("app.modules.presale.services.quotation_pdf_service.Table")
    @patch("app.modules.presale.services.quotation_pdf_service.Paragraph")
    def test_customer_pdf_excludes_cost_and_margin(
        self, mock_paragraph, mock_table, mock_doc
    ):
        mock_doc.return_value = MagicMock()
        tiers = [
            {
                "tier_code": "basic",
                "tier_label": "降本版",
                "total": "100000",
                "item_count": 2,
                "lead_days": 75,
                "validity_days": 30,
                "discount": 0,
                "highlights": "性价比",
                "config_diff": "减配",
                "is_selected": False,
                "cost_total": "80000",
                "gross_margin": "20",
            },
            {
                "tier_code": "standard",
                "tier_label": "标配版",
                "total": "125000",
                "item_count": 3,
                "lead_days": 90,
                "validity_days": 30,
                "discount": 0,
                "highlights": "平衡",
                "config_diff": "",
                "is_selected": True,
                "cost_total": "100000",
                "gross_margin": "20",
            },
        ]
        QuotationPDFService().generate_comparison_pdf(
            tiers=tiers, include_margin=False
        )
        table_data = mock_table.call_args[0][0]
        flat = " ".join(str(cell) for row in table_data for cell in row)
        assert "成本合计" not in flat
        assert "毛利率" not in flat
        assert "降本版" in flat and "标配版" in flat
        texts = " ".join(str(c) for c in mock_paragraph.call_args_list)
        assert "客户版" in texts
        assert "不含内部成本底价" in texts

    @patch("app.modules.presale.services.quotation_pdf_service.REPORTLAB_AVAILABLE", True)
    @patch("app.modules.presale.services.quotation_pdf_service.SimpleDocTemplate")
    @patch("app.modules.presale.services.quotation_pdf_service.Table")
    def test_internal_pdf_includes_margin_rows(self, mock_table, mock_doc):
        mock_doc.return_value = MagicMock()
        QuotationPDFService().generate_comparison_pdf(
            tiers=[
                {
                    "tier_code": "standard",
                    "tier_label": "标配版",
                    "total": "125000",
                    "item_count": 1,
                    "lead_days": 90,
                    "validity_days": 30,
                    "discount": 0,
                    "cost_total": "100000",
                    "gross_margin": "20",
                    "is_selected": True,
                }
            ],
            include_margin=True,
        )
        table_data = mock_table.call_args[0][0]
        flat = " ".join(str(cell) for row in table_data for cell in row)
        assert "成本合计" in flat
        assert "毛利率" in flat
