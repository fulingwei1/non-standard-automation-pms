# -*- coding: utf-8 -*-
"""标准财务凭证导出单元测试。"""

from decimal import Decimal
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from app.services.finance_voucher_export.account_mapping import (
    FinanceAccountMappingService,
)
from app.services.finance_voucher_export.constants import (
    DEFAULT_ACCOUNT_MAPPINGS,
    FIELD_DESCRIPTIONS,
    FORMAT_GENERIC,
    FORMAT_KINGDEE,
    FORMAT_YONYOU,
)
from app.services.finance_voucher_export.exporters import FinanceVoucherExporter, HEADERS
from app.services.finance_voucher_export.generator import (
    FinanceVoucherGenerator,
    VoucherBalanceError,
)


@pytest.fixture
def db_session():
    session = MagicMock()
    # list_mappings / ensure_defaults path
    session.query.return_value.filter.return_value.count.return_value = 0
    session.query.return_value.filter.return_value.first.return_value = None
    session.query.return_value.filter.return_value.all.return_value = []
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    return session


class TestAccountMappingDefaults:
    def test_default_mappings_cover_core_keys(self):
        keys = {m["mapping_key"] for m in DEFAULT_ACCOUNT_MAPPINGS}
        for required in (
            "material_out",
            "labor_cost",
            "manufacturing_overhead",
            "project_cost",
            "after_sales",
            "rd_expense",
            "selling_expense",
            "admin_expense",
            "finance_expense",
        ):
            assert required in keys

    def test_after_sales_is_post_acceptance_not_cogs(self):
        after = next(m for m in DEFAULT_ACCOUNT_MAPPINGS if m["mapping_key"] == "after_sales")
        assert after["is_post_acceptance"] is True
        assert not after["account_code"].startswith("5401")
        cogs = next(m for m in DEFAULT_ACCOUNT_MAPPINGS if m["mapping_key"] == "project_cost")
        assert cogs["account_code"].startswith("5401")

    def test_reject_post_acceptance_mapped_to_cogs(self, db_session):
        # simulate existing mapping row query returning None then add
        svc = FinanceAccountMappingService(db_session)
        with patch.object(svc, "ensure_defaults", return_value=[]):
            with patch.object(
                db_session.query.return_value.filter.return_value,
                "first",
                return_value=None,
            ):
                with pytest.raises(ValueError, match="主营业务成本"):
                    svc.upsert(
                        1,
                        "after_sales",
                        "5401",
                        "主营业务成本",
                        is_post_acceptance=True,
                    )


class TestVoucherGenerator:
    def _accounts(self):
        return {
            m["mapping_key"]: (
                m["account_code"],
                m["account_name"],
                m["is_post_acceptance"],
            )
            for m in DEFAULT_ACCOUNT_MAPPINGS
        }

    def test_balance_hard_check(self, db_session):
        gen = FinanceVoucherGenerator(db_session)
        with patch.object(gen.mapping_svc, "get_map", return_value=self._accounts()):
            with patch.object(
                gen.accounting,
                "sum_split_costs",
                return_value=(
                    Decimal("100.00"),
                    Decimal("50.00"),
                    Decimal("80.00"),
                    Decimal("20.00"),
                ),
            ):
                with patch.object(
                    gen.accounting,
                    "sum_revenue_receipt",
                    return_value=(Decimal("0"), Decimal("0"), Decimal("0")),
                ):
                    with patch.object(gen, "_sum_manufacturing_overhead", return_value=Decimal("0")):
                        with patch.object(gen, "_sum_rd_expense", return_value=Decimal("0")):
                            with patch.object(
                                gen, "_build_allocation_vouchers", return_value=([], 99)
                            ):
                                preview = gen.generate_preview(1, "2026-12")
        assert preview["balanced"] is True
        assert preview["imbalances"] == []
        # 终验后费用不得进 5401
        after_v = next(v for v in preview["vouchers"] if v["source_type"] == "AFTER_SALES")
        debit_codes = [
            ln["account_code"] for ln in after_v["lines"] if Decimal(str(ln["debit"])) > 0
        ]
        assert all(not c.startswith("5401") for c in debit_codes)
        assert preview["post_acceptance_guard"]["after_sales_amount"] == Decimal("20.00")

    def test_imbalance_intercept(self):
        gen = FinanceVoucherGenerator(MagicMock())
        preview = {
            "balanced": False,
            "imbalances": [
                {
                    "voucher_no": "JZ-1",
                    "total_debit": "10",
                    "total_credit": "9",
                    "difference": "1",
                }
            ],
        }
        with pytest.raises(VoucherBalanceError) as exc:
            gen.assert_balanced(preview)
        assert exc.value.imbalances[0]["voucher_no"] == "JZ-1"


class TestExporters:
    def test_headers_for_formats(self):
        assert "科目代码" in HEADERS[FORMAT_KINGDEE]
        assert "科目编码" in HEADERS[FORMAT_YONYOU]
        assert "是否终验后费用" in HEADERS[FORMAT_GENERIC]
        assert FIELD_DESCRIPTIONS

    def test_excel_and_csv_export_parse(self, db_session):
        preview = {
            "period": "2026-12",
            "allocation_scheme": "STANDARD_SCIENTIFIC",
            "voucher_count": 1,
            "line_count": 2,
            "total_debit": Decimal("100.00"),
            "total_credit": Decimal("100.00"),
            "balanced": True,
            "imbalances": [],
            "post_acceptance_guard": {"rule": "终验后费用规则"},
            "vouchers": [
                {
                    "voucher_no": "JZ-202612-0001",
                    "voucher_date": "2026-12-01",
                    "source_type": "LABOR",
                    "summary": "人工",
                    "total_debit": Decimal("100.00"),
                    "total_credit": Decimal("100.00"),
                    "is_balanced": True,
                    "lines": [
                        {
                            "line_no": 1,
                            "account_code": "5001.02",
                            "account_name": "生产成本-直接人工",
                            "summary": "人工",
                            "debit": Decimal("100.00"),
                            "credit": Decimal("0"),
                            "project_code": "PJ260101001",
                            "department": None,
                            "customer_name": None,
                            "supplier_name": None,
                            "is_post_acceptance": False,
                        },
                        {
                            "line_no": 2,
                            "account_code": "2211",
                            "account_name": "应付职工薪酬",
                            "summary": "人工",
                            "debit": Decimal("0"),
                            "credit": Decimal("100.00"),
                            "project_code": "PJ260101001",
                            "department": None,
                            "customer_name": None,
                            "supplier_name": None,
                            "is_post_acceptance": False,
                        },
                    ],
                }
            ],
        }
        exporter = FinanceVoucherExporter(db_session)
        with patch.object(
            exporter.generator, "generate_preview", return_value=preview
        ):
            with patch.object(exporter, "_record_batch", return_value=MagicMock(batch_no="B1")):
                content, name, media, _ = exporter.export(
                    1, "2026-12", FORMAT_KINGDEE, as_csv=False
                )
        assert name.endswith(".xlsx")
        assert "spreadsheet" in media
        from openpyxl import load_workbook

        wb = load_workbook(BytesIO(content))
        assert "金蝶导入" in wb.sheetnames
        assert "字段说明" in wb.sheetnames
        assert "借贷校验" in wb.sheetnames
        ws = wb["金蝶导入"]
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        assert headers == HEADERS[FORMAT_KINGDEE]
        row2 = [c.value for c in next(ws.iter_rows(min_row=2, max_row=2))]
        assert row2[0] == "JZ-202612-0001"
        assert row2[3] == "5001.02"

        with patch.object(
            exporter.generator, "generate_preview", return_value=preview
        ):
            with patch.object(exporter, "_record_batch", return_value=MagicMock(batch_no="B2")):
                csv_bytes, csv_name, csv_media, _ = exporter.export(
                    1, "2026-12", FORMAT_YONYOU, as_csv=True
                )
        text = csv_bytes.decode("utf-8-sig")
        assert "凭证号" in text.splitlines()[0]
        assert "JZ-202612-0001" in text
        assert csv_name.endswith(".csv")
        assert csv_media == "text/csv"

    def test_unbalanced_blocks_export(self, db_session):
        preview = {
            "period": "2026-12",
            "voucher_count": 1,
            "line_count": 1,
            "total_debit": Decimal("10"),
            "total_credit": Decimal("9"),
            "balanced": False,
            "imbalances": [{"voucher_no": "X", "difference": "1"}],
            "vouchers": [{"voucher_no": "X", "lines": [{"debit": 10, "credit": 9}]}],
            "allocation_scheme": "SIMPLE_REVENUE",
            "post_acceptance_guard": {},
        }
        exporter = FinanceVoucherExporter(db_session)
        with patch.object(
            exporter.generator, "generate_preview", return_value=preview
        ):
            with patch.object(exporter, "_record_batch", return_value=MagicMock()):
                with pytest.raises(VoucherBalanceError):
                    exporter.export(1, "2026-12", FORMAT_GENERIC)


class TestRouterRegistration:
    def test_no_duplicate_prefixes(self):
        from app.api.v1.endpoints import finance_voucher_export, feishu_integration

        assert finance_voucher_export.router.prefix == "/finance/voucher-export"
        assert feishu_integration.router.prefix == "/integrations/feishu"
        assert finance_voucher_export.router.prefix != feishu_integration.router.prefix
