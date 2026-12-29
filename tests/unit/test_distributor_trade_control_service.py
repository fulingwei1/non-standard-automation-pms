# -*- coding: utf-8 -*-
"""
IPO 内控模块 4 单元测试：
- 经销商终端穿透率与压货预警（ZG-069）
- 返利冲减营业收入（ZG-069）
- 零配件签收硬门禁与质保免费件隔离（ZG-075）
- 贸易采销关联硬门禁与总额/净额法判定（ZG-076/ZG-084）
- 多租户隔离
"""

from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models.distributor_trade_control import (
    Distributor,
    SparePartSalesOrder,
    TradeBusinessTransaction,
)
from app.schemas.distributor_trade_control import (
    DistributorCreate,
    RebateCreate,
    SellthroughReportCreate,
    SparePartOrderCreate,
    SparePartOrderUpdate,
    TradeConfirmRequest,
    TradeTransactionCreate,
    TradeTransactionUpdate,
)
from app.services.distributor_trade_control_service import DistributorTradeControlService


@pytest.fixture
def svc_a(db_session):
    return DistributorTradeControlService(db_session, tenant_id=101)


@pytest.fixture
def svc_b(db_session):
    return DistributorTradeControlService(db_session, tenant_id=202)


def _make_distributor(svc, code="D001", rebate_rate="0.05"):
    return svc.create_distributor(
        DistributorCreate(
            code=code,
            name=f"Distributor {code}",
            region="East",
            mode="BUYOUT",
            rebate_rate=Decimal(rebate_rate),
            annual_target_amount=Decimal("1000000"),
            is_related_party=False,
        )
    )


class TestSellthroughAlerts:
    def test_low_sellthrough_rate_alerts_red(self, svc_a):
        dist = _make_distributor(svc_a)
        report = svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=5,
                ship_amount=Decimal("100000"),
                terminal_sales_amount=Decimal("50000"),
                ending_inventory_amount=Decimal("40000"),
                return_amount=Decimal("0"),
            )
        )
        assert report.sellthrough_rate == Decimal("0.5000")
        assert report.alert_level == "RED"
        assert any("穿透率" in r for r in (report.alert_reasons or []))

    def test_quarter_end_push_alert(self, svc_a):
        dist = _make_distributor(svc_a, code="D002")
        report = svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=3,
                ship_amount=Decimal("100000"),
                terminal_sales_amount=Decimal("80000"),
                ending_inventory_amount=Decimal("60000"),
                return_amount=Decimal("0"),
            )
        )
        assert report.is_quarter_end_push is True
        assert report.alert_level == "RED"
        assert any("季度末" in r for r in (report.alert_reasons or []))

    def test_year_end_push_alert(self, svc_a):
        dist = _make_distributor(svc_a, code="D003")
        report = svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=12,
                ship_amount=Decimal("100000"),
                terminal_sales_amount=Decimal("90000"),
                ending_inventory_amount=Decimal("45000"),
                return_amount=Decimal("0"),
            )
        )
        assert report.is_year_end_push is True
        assert report.alert_level == "RED"

    def test_abnormal_return_alert(self, svc_a):
        dist = _make_distributor(svc_a, code="D004")
        report = svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=4,
                ship_amount=Decimal("100000"),
                terminal_sales_amount=Decimal("85000"),
                ending_inventory_amount=Decimal("5000"),
                return_amount=Decimal("20000"),
            )
        )
        assert report.alert_level == "RED"
        assert any("退换货" in r for r in (report.alert_reasons or []))

    def test_healthy_sellthrough_no_alert(self, svc_a):
        dist = _make_distributor(svc_a, code="D005")
        report = svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=4,
                ship_amount=Decimal("100000"),
                terminal_sales_amount=Decimal("85000"),
                ending_inventory_amount=Decimal("10000"),
                return_amount=Decimal("1000"),
            )
        )
        assert report.sellthrough_rate == Decimal("0.8500")
        assert report.alert_level == "NONE"


class TestRebateRevenueReduction:
    def test_rebate_accrual_reduces_net_revenue(self, svc_a):
        dist = _make_distributor(svc_a, code="R001", rebate_rate="0.10")
        rebate = svc_a.create_rebate(
            RebateCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=6,
                base_sales_amount=Decimal("200000"),
            )
        )
        assert rebate.rebate_amount == Decimal("20000.00")
        assert rebate.reduces_revenue is True
        result = svc_a.revenue_after_rebate(Decimal("500000"), 2026, 6)
        assert result["rebate_deduction"] == Decimal("20000.00")
        assert result["net_revenue"] == Decimal("480000.00")


class TestSparePartGates:
    def test_confirm_blocked_without_receipt(self, svc_a):
        order = svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="SP-001",
                customer_name="Customer A",
                order_date=date(2026, 6, 1),
                amount=Decimal("5000"),
                sale_type="PAID",
            )
        )
        with pytest.raises(HTTPException) as exc:
            svc_a.confirm_spare_part_revenue(order.id)
        assert exc.value.status_code == 400
        assert "签收" in exc.value.detail
        refreshed = svc_a.get_spare_part_order(order.id)
        assert refreshed.revenue_status == "BLOCKED"

    def test_confirm_allowed_with_logistics_receipt(self, svc_a):
        order = svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="SP-002",
                customer_name="Customer B",
                order_date=date(2026, 6, 2),
                amount=Decimal("8000"),
                sale_type="PAID",
                has_logistics_receipt_attachment=True,
                logistics_receipt_no="LR-001",
            )
        )
        confirmed = svc_a.confirm_spare_part_revenue(order.id)
        assert confirmed.revenue_status == "CONFIRMED"
        assert confirmed.revenue_category == "OTHER"

    def test_warranty_free_forbidden_for_revenue(self, svc_a):
        order = svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="SP-003",
                customer_name="Customer C",
                order_date=date(2026, 6, 3),
                amount=Decimal("3000"),
                sale_type="WARRANTY_FREE",
                has_customer_receipt_attachment=True,
            )
        )
        assert order.expense_category == "PROVISION"
        assert order.revenue_category is None
        with pytest.raises(HTTPException) as exc:
            svc_a.confirm_spare_part_revenue(order.id)
        assert "严禁确认收入" in exc.value.detail


class TestTradeGatesAndMethod:
    def test_recommend_gross_when_two_flags_true(self, svc_a):
        method = svc_a.recommend_recognition_method(True, True, False)
        assert method == "GROSS"

    def test_recommend_net_when_fewer_than_two_flags(self, svc_a):
        method = svc_a.recommend_recognition_method(True, False, False)
        assert method == "NET"

    def test_confirm_blocked_without_linked_po(self, svc_a):
        txn = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="TSO-001",
                customer_name="Trade Customer",
                sales_amount=Decimal("100000"),
                purchase_amount=Decimal("80000"),
                linked_po_ids=[],
                has_logistics_receipt=True,
                bears_inventory_risk=True,
                has_pricing_power=True,
                bears_primary_obligation=True,
            )
        )
        assert txn.recommended_method == "GROSS"
        assert txn.alert_level == "RED"
        with pytest.raises(HTTPException) as exc:
            svc_a.confirm_trade_revenue(txn.id)
        assert "采购关联" in exc.value.detail

    def test_confirm_blocked_without_logistics(self, svc_a):
        txn = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="TSO-002",
                customer_name="Trade Customer 2",
                sales_amount=Decimal("100000"),
                purchase_amount=Decimal("90000"),
                linked_po_ids=[11, 12],
                has_logistics_receipt=False,
                bears_inventory_risk=False,
                has_pricing_power=False,
                bears_primary_obligation=True,
            )
        )
        assert txn.recommended_method == "NET"
        with pytest.raises(HTTPException) as exc:
            svc_a.confirm_trade_revenue(txn.id)
        assert "物流签收" in exc.value.detail

    def test_confirm_with_finance_review(self, svc_a):
        txn = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="TSO-003",
                customer_name="Trade Customer 3",
                sales_amount=Decimal("120000"),
                purchase_amount=Decimal("100000"),
                linked_po_ids=[21],
                has_logistics_receipt=True,
                bears_inventory_risk=True,
                has_pricing_power=True,
                bears_primary_obligation=False,
            )
        )
        confirmed = svc_a.confirm_trade_revenue(
            txn.id,
            TradeConfirmRequest(
                finance_review_method="GROSS",
                finance_review_conclusion="经复核确认为主要责任人",
            ),
        )
        assert confirmed.revenue_status == "CONFIRMED"
        assert confirmed.finance_review_method == "GROSS"
        assert "主要责任人" in confirmed.finance_review_conclusion

    def test_zero_margin_and_same_control_alert(self, svc_a):
        txn = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="TSO-004",
                customer_name="Related Trade",
                sales_amount=Decimal("50000"),
                purchase_amount=Decimal("50000"),
                linked_po_ids=[31],
                has_logistics_receipt=True,
                is_same_control=True,
                bears_inventory_risk=False,
                has_pricing_power=False,
                bears_primary_obligation=False,
            )
        )
        assert txn.alert_level == "RED"
        reasons = txn.alert_reasons or []
        assert any("同一控制" in r for r in reasons)
        assert any("零毛利" in r or "负毛利" in r for r in reasons)


class TestTenantIsolation:
    def test_distributor_isolated_across_tenants(self, svc_a, svc_b, db_session):
        dist_a = _make_distributor(svc_a, code="ISO-A")
        dist_b = _make_distributor(svc_b, code="ISO-B")
        assert dist_a.tenant_id == 101
        assert dist_b.tenant_id == 202

        items_a, total_a = svc_a.list_distributors()
        items_b, total_b = svc_b.list_distributors()
        assert total_a == 1
        assert total_b == 1
        assert items_a[0].id == dist_a.id
        assert items_b[0].id == dist_b.id

        with pytest.raises(HTTPException) as exc:
            svc_a.get_distributor(dist_b.id)
        assert exc.value.status_code == 404

    def test_spare_part_and_trade_tenant_isolation(self, svc_a, svc_b):
        order_a = svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="ISO-SP-A",
                customer_name="A",
                order_date=date(2026, 1, 1),
                amount=Decimal("1"),
                sale_type="PAID",
            )
        )
        order_b = svc_b.create_spare_part_order(
            SparePartOrderCreate(
                order_no="ISO-SP-B",
                customer_name="B",
                order_date=date(2026, 1, 1),
                amount=Decimal("2"),
                sale_type="PAID",
            )
        )
        with pytest.raises(HTTPException):
            svc_a.get_spare_part_order(order_b.id)
        with pytest.raises(HTTPException):
            svc_b.get_spare_part_order(order_a.id)

        txn_a = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="ISO-T-A",
                customer_name="A",
                sales_amount=Decimal("10"),
                purchase_amount=Decimal("8"),
                linked_po_ids=[1],
                has_logistics_receipt=True,
            )
        )
        txn_b = svc_b.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="ISO-T-B",
                customer_name="B",
                sales_amount=Decimal("20"),
                purchase_amount=Decimal("15"),
                linked_po_ids=[2],
                has_logistics_receipt=True,
            )
        )
        with pytest.raises(HTTPException):
            svc_a.get_trade_transaction(txn_b.id)
        with pytest.raises(HTTPException):
            svc_b.get_trade_transaction(txn_a.id)


class TestExport:
    def test_export_json_and_csv(self, svc_a):
        dist = _make_distributor(svc_a, code="EX-001")
        svc_a.create_sellthrough_report(
            SellthroughReportCreate(
                distributor_id=dist.id,
                period_year=2026,
                period_month=6,
                ship_amount=Decimal("100"),
                terminal_sales_amount=Decimal("80"),
                ending_inventory_amount=Decimal("20"),
            )
        )
        svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="EX-SP",
                customer_name="C",
                order_date=date(2026, 6, 1),
                amount=Decimal("10"),
                sale_type="PAID",
                has_logistics_receipt_attachment=True,
            )
        )
        svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="EX-T",
                customer_name="C",
                sales_amount=Decimal("100"),
                purchase_amount=Decimal("70"),
                linked_po_ids=[9],
                has_logistics_receipt=True,
                bears_inventory_risk=True,
                has_pricing_power=True,
                bears_primary_obligation=True,
            )
        )

        st = svc_a.export_audit_evidence("sellthrough_summary", fmt="json")
        assert st["row_count"] >= 1
        assert st["data"][0]["distributor_id"] == dist.id

        sp = svc_a.export_audit_evidence("spare_part_completeness", fmt="csv")
        assert "csv_content" in sp
        assert "order_no" in (sp["csv_content"] or "")

        tr = svc_a.export_audit_evidence("trade_method_worksheet", fmt="json")
        assert tr["row_count"] >= 1
        assert tr["data"][0]["recommended_method"] == "GROSS"


class TestUpdatePaths:
    def test_update_spare_then_confirm(self, svc_a):
        order = svc_a.create_spare_part_order(
            SparePartOrderCreate(
                order_no="UP-SP",
                customer_name="U",
                order_date=date(2026, 7, 1),
                amount=Decimal("100"),
                sale_type="PAID",
            )
        )
        svc_a.update_spare_part_order(
            order.id,
            SparePartOrderUpdate(
                has_customer_receipt_attachment=True,
                customer_confirm_no="CC-1",
            ),
        )
        confirmed = svc_a.confirm_spare_part_revenue(order.id)
        assert confirmed.revenue_status == "CONFIRMED"

    def test_update_trade_relinks_and_clears_block(self, svc_a):
        txn = svc_a.create_trade_transaction(
            TradeTransactionCreate(
                sales_order_no="UP-T",
                customer_name="U",
                sales_amount=Decimal("100"),
                purchase_amount=Decimal("60"),
                linked_po_ids=[],
                has_logistics_receipt=False,
            )
        )
        assert txn.is_circular_trade is True
        updated = svc_a.update_trade_transaction(
            txn.id,
            TradeTransactionUpdate(
                linked_po_ids=[100],
                has_logistics_receipt=True,
                bears_inventory_risk=True,
                has_pricing_power=True,
                bears_primary_obligation=True,
            ),
        )
        assert updated.is_circular_trade is False
        assert updated.recommended_method == "GROSS"
