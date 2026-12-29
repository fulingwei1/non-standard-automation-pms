# -*- coding: utf-8 -*-
"""研发税务辅助账服务单元测试。"""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException


def _project(**kwargs):
    p = MagicMock()
    defaults = {
        "id": 1,
        "tenant_id": 1,
        "initiation_no": "RDTAX2026001",
        "project_name": "测试立项",
        "status": "APPROVED",
        "is_active": True,
        "planned_start_date": date(2026, 1, 1),
        "planned_end_date": date(2026, 12, 31),
        "budget_amount": Decimal("100000"),
    }
    defaults.update(kwargs)
    for k, v in defaults.items():
        setattr(p, k, v)
    return p


class TestRdTaxExpenseCompliance:
    def test_block_expense_before_approval(self):
        from app.services.rd_tax_ledger.expense_service import RdTaxExpenseService

        db = MagicMock()
        svc = RdTaxExpenseService(db)
        project = _project(status="DRAFT")
        with patch.object(svc, "_get_project", return_value=project):
            with pytest.raises(HTTPException) as exc:
                svc.create(
                    1,
                    {
                        "project_id": 1,
                        "fiscal_year": 2026,
                        "expense_date": date(2026, 3, 1),
                        "category": "PERSONNEL",
                        "amount": Decimal("1000"),
                    },
                )
            assert "未立项" in exc.value.detail

    def test_block_expense_after_closure(self):
        from app.services.rd_tax_ledger.expense_service import RdTaxExpenseService

        db = MagicMock()
        svc = RdTaxExpenseService(db)
        project = _project(status="CLOSED")
        with patch.object(svc, "_get_project", return_value=project):
            with pytest.raises(HTTPException) as exc:
                svc.create(
                    1,
                    {
                        "project_id": 1,
                        "fiscal_year": 2026,
                        "expense_date": date(2026, 3, 1),
                        "category": "PERSONNEL",
                        "amount": Decimal("1000"),
                    },
                )
            assert "结题后" in exc.value.detail

    def test_other_cap_exceeded(self):
        from app.services.rd_tax_ledger.expense_service import RdTaxExpenseService

        db = MagicMock()
        svc = RdTaxExpenseService(db)
        totals = {
            "PERSONNEL": {"amount": Decimal("1000"), "deductible": Decimal("1000")},
            "DIRECT_INPUT": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "DEPRECIATION": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "INTANGIBLE_AMORT": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "DESIGN": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "OTHER": {"amount": Decimal("200"), "deductible": Decimal("200")},
        }
        ok, msg = svc._check_other_cap(totals, Decimal("10"))
        assert ok is False
        assert "超过" in msg

    def test_other_cap_ok(self):
        from app.services.rd_tax_ledger.expense_service import RdTaxExpenseService

        db = MagicMock()
        svc = RdTaxExpenseService(db)
        totals = {
            "PERSONNEL": {"amount": Decimal("1000"), "deductible": Decimal("1000")},
            "DIRECT_INPUT": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "DEPRECIATION": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "INTANGIBLE_AMORT": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "DESIGN": {"amount": Decimal("0"), "deductible": Decimal("0")},
            "OTHER": {"amount": Decimal("100"), "deductible": Decimal("100")},
        }
        ok, msg = svc._check_other_cap(totals, Decimal("10"))
        assert ok is True
        assert msg is None


class TestRdTaxPersonnelRatio:
    def test_full_time_at_threshold(self):
        from app.services.rd_tax_ledger.personnel_service import RdTaxPersonnelService

        db = MagicMock()
        svc = RdTaxPersonnelService(db)
        with patch.object(svc.config, "full_time_threshold", return_value=Decimal("50")):
            ratio, is_ft, warning, reason = svc._calc_ratio_flags(
                1, Decimal("80"), Decimal("160")
            )
        assert ratio == Decimal("50.00")
        assert is_ft is True
        assert warning is False

    def test_mix_warning_below_threshold(self):
        from app.services.rd_tax_ledger.personnel_service import RdTaxPersonnelService

        db = MagicMock()
        svc = RdTaxPersonnelService(db)
        with patch.object(svc.config, "full_time_threshold", return_value=Decimal("50")):
            ratio, is_ft, warning, reason = svc._calc_ratio_flags(
                1, Decimal("40"), Decimal("160")
            )
        assert ratio == Decimal("25.00")
        assert is_ft is False
        assert warning is True
        assert "混同" in reason


class TestRdTaxProjectLifecycle:
    def test_close_sets_terminated(self):
        from app.services.rd_tax_ledger.project_service import RdTaxProjectService

        db = MagicMock()
        svc = RdTaxProjectService(db)
        project = _project(status="IN_PROGRESS")
        with patch.object(svc, "get", return_value=project):
            result = svc.close(1, 1, "失败", "技术路线不可行", True)
        assert result.status == "TERMINATED"
        assert result.closure_failure_reason == "技术路线不可行"
        db.commit.assert_called()


class TestRdTaxExport:
    def test_flat_rows_include_six_categories(self):
        from app.services.rd_tax_ledger.export_service import RdTaxExportService

        db = MagicMock()
        svc = RdTaxExportService(db)
        preview = {
            "fiscal_year": 2026,
            "other_cap_ratio": Decimal("10"),
            "grand_total_amount": Decimal("1100"),
            "grand_total_deductible": Decimal("1100"),
            "projects": [
                {
                    "project_id": 1,
                    "initiation_no": "RD001",
                    "project_name": "P1",
                    "other_cap_ok": True,
                    "other_cap_message": None,
                    "total_amount": Decimal("1100"),
                    "total_deductible": Decimal("1100"),
                    "categories": [
                        {
                            "category": code,
                            "category_label": label,
                            "amount": Decimal("100") if code != "OTHER" else Decimal("100"),
                            "deductible_amount": Decimal("100"),
                        }
                        for code, label in [
                            ("PERSONNEL", "人员人工费用"),
                            ("DIRECT_INPUT", "直接投入费用"),
                            ("DEPRECIATION", "折旧费用"),
                            ("INTANGIBLE_AMORT", "无形资产摊销"),
                            ("DESIGN", "新产品设计费等"),
                            ("OTHER", "其他相关费用"),
                        ]
                    ],
                }
            ],
        }
        with patch.object(svc.expense, "build_auxiliary_preview", return_value=preview):
            rows = svc._flat_rows(2026, 1, None)
        assert rows[0][0] == "年度"
        assert any(r[3] == "PERSONNEL" for r in rows[1:])
        assert any(r[3] == "OTHER" for r in rows[1:])
        assert rows[-1][3] == "TOTAL"


class TestRdTaxConstants:
    def test_six_categories(self):
        from app.services.rd_tax_ledger.constants import (
            BASE_CATEGORIES,
            EXPENSE_CATEGORIES,
            OTHER_CATEGORY,
        )

        assert len(EXPENSE_CATEGORIES) == 6
        assert OTHER_CATEGORY not in BASE_CATEGORIES
        assert len(BASE_CATEGORIES) == 5
