# -*- coding: utf-8 -*-
"""
IPO 内控模块 4：零配件签收硬门禁 + 贸易采销关联与总额/净额法判定 Mixin
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status

from app.models.distributor_trade_control import (
    SparePartSalesOrder,
    TradeBusinessTransaction,
)
from app.schemas.distributor_trade_control import (
    SparePartOrderCreate,
    SparePartOrderUpdate,
    TradeConfirmRequest,
    TradeTransactionCreate,
    TradeTransactionUpdate,
)

ZERO = Decimal("0")


def _dec(value: Any) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _ratio(numerator: Decimal, denominator: Decimal) -> Optional[Decimal]:
    if denominator <= ZERO:
        return None
    return (numerator / denominator).quantize(Decimal("0.0001"))


class SparePartTradeMixin:
    """零配件与贸易业务操作（依赖宿主提供 db / tenant_id / _tenant_filter / _require_same_tenant）"""

    def _classify_spare_part(self, sale_type: str) -> Dict[str, Optional[str]]:
        if sale_type == "WARRANTY_FREE":
            return {"revenue_category": None, "expense_category": "PROVISION"}
        return {"revenue_category": "OTHER", "expense_category": None}

    def create_spare_part_order(self, data: SparePartOrderCreate) -> SparePartSalesOrder:
        if data.sale_type not in ("PAID", "WARRANTY_FREE"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="sale_type 必须为 PAID 或 WARRANTY_FREE",
            )
        classification = self._classify_spare_part(data.sale_type)
        row = SparePartSalesOrder(
            tenant_id=self.tenant_id,
            order_no=data.order_no,
            customer_name=data.customer_name,
            order_date=data.order_date,
            amount=_dec(data.amount),
            sale_type=data.sale_type,
            revenue_category=classification["revenue_category"],
            expense_category=classification["expense_category"],
            outbound_no=data.outbound_no,
            logistics_receipt_no=data.logistics_receipt_no,
            customer_confirm_no=data.customer_confirm_no,
            has_logistics_receipt_attachment=data.has_logistics_receipt_attachment,
            has_customer_receipt_attachment=data.has_customer_receipt_attachment,
            invoice_no=data.invoice_no,
            revenue_status="DRAFT",
            remark=data.remark,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_spare_part_order(self, order_id: int) -> SparePartSalesOrder:
        row = (
            self.db.query(SparePartSalesOrder)
            .filter(SparePartSalesOrder.id == order_id)
            .first()
        )
        self._require_same_tenant(row)
        return row

    def update_spare_part_order(
        self, order_id: int, data: SparePartOrderUpdate
    ) -> SparePartSalesOrder:
        row = self.get_spare_part_order(order_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_spare_part_orders(
        self,
        sale_type: Optional[str] = None,
        revenue_status: Optional[str] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> Tuple[List[SparePartSalesOrder], int]:
        query = self._tenant_filter(
            self.db.query(SparePartSalesOrder), SparePartSalesOrder
        )
        if sale_type:
            query = query.filter(SparePartSalesOrder.sale_type == sale_type)
        if revenue_status:
            query = query.filter(SparePartSalesOrder.revenue_status == revenue_status)
        total = query.count()
        items = (
            query.order_by(SparePartSalesOrder.id.desc()).offset(skip).limit(limit).all()
        )
        return items, total

    def check_spare_part_receipt_gate(
        self, order: SparePartSalesOrder
    ) -> Tuple[bool, Optional[str]]:
        """硬门禁：无物流签收或客户签收附件时拦截收入确认。"""
        if order.sale_type == "WARRANTY_FREE":
            return False, "质保期内免费更换备件严禁确认收入，应计入预计负债/销售费用"
        has_logistics = bool(
            order.has_logistics_receipt_attachment or order.logistics_receipt_no
        )
        has_customer = bool(
            order.has_customer_receipt_attachment or order.customer_confirm_no
        )
        if not has_logistics and not has_customer:
            return False, "缺少物流签收或客户签收单据附件，禁止收入确认"
        return True, None

    def confirm_spare_part_revenue(self, order_id: int) -> SparePartSalesOrder:
        order = self.get_spare_part_order(order_id)
        ok, reason = self.check_spare_part_receipt_gate(order)
        if not ok:
            order.revenue_status = "BLOCKED"
            order.block_reason = reason
            self.db.commit()
            self.db.refresh(order)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
        order.revenue_status = "CONFIRMED"
        order.block_reason = None
        if order.sale_type == "PAID" and not order.revenue_category:
            order.revenue_category = "OTHER"
        self.db.commit()
        self.db.refresh(order)
        return order

    def recommend_recognition_method(
        self,
        bears_inventory_risk: Optional[bool],
        has_pricing_power: Optional[bool],
        bears_primary_obligation: Optional[bool],
    ) -> str:
        """三项判定满足两项及以上 → GROSS，否则 → NET。"""
        flags = [
            bool(bears_inventory_risk),
            bool(has_pricing_power),
            bool(bears_primary_obligation),
        ]
        return "GROSS" if sum(1 for f in flags if f) >= 2 else "NET"

    def evaluate_trade_alerts(
        self,
        sales_amount: Decimal,
        purchase_amount: Decimal,
        linked_po_ids: Optional[List[int]],
        has_logistics_receipt: bool,
        is_same_control: bool,
        gross_margin_rate: Optional[Decimal],
    ) -> Dict[str, Any]:
        reasons: List[str] = []
        is_circular = not has_logistics_receipt and not linked_po_ids
        if is_same_control:
            reasons.append("同一控制下采销")
        if gross_margin_rate is not None and gross_margin_rate <= ZERO:
            reasons.append("零毛利或负毛利贸易")
        if is_circular:
            reasons.append("空转无物流单据")
        if not linked_po_ids:
            reasons.append("缺少上游采购关联单据")
        if not has_logistics_receipt:
            reasons.append("缺少物流签收凭证")
        return {
            "is_circular_trade": is_circular,
            "alert_level": "RED" if reasons else "NONE",
            "alert_reasons": reasons or None,
        }

    def create_trade_transaction(
        self, data: TradeTransactionCreate
    ) -> TradeBusinessTransaction:
        sales = _dec(data.sales_amount)
        purchase = _dec(data.purchase_amount)
        margin = _ratio(sales - purchase, sales)
        recommended = self.recommend_recognition_method(
            data.bears_inventory_risk,
            data.has_pricing_power,
            data.bears_primary_obligation,
        )
        alerts = self.evaluate_trade_alerts(
            sales,
            purchase,
            data.linked_po_ids,
            data.has_logistics_receipt,
            data.is_same_control,
            margin,
        )
        row = TradeBusinessTransaction(
            tenant_id=self.tenant_id,
            sales_order_no=data.sales_order_no,
            customer_name=data.customer_name,
            sales_amount=sales,
            purchase_amount=purchase,
            linked_po_ids=data.linked_po_ids,
            linked_receipt_nos=data.linked_receipt_nos,
            has_logistics_receipt=data.has_logistics_receipt,
            gross_margin_rate=margin,
            bears_inventory_risk=data.bears_inventory_risk,
            has_pricing_power=data.has_pricing_power,
            bears_primary_obligation=data.bears_primary_obligation,
            recommended_method=recommended,
            is_same_control=data.is_same_control,
            revenue_status="DRAFT",
            remark=data.remark,
            **alerts,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_trade_transaction(self, txn_id: int) -> TradeBusinessTransaction:
        row = (
            self.db.query(TradeBusinessTransaction)
            .filter(TradeBusinessTransaction.id == txn_id)
            .first()
        )
        self._require_same_tenant(row)
        return row

    def update_trade_transaction(
        self, txn_id: int, data: TradeTransactionUpdate
    ) -> TradeBusinessTransaction:
        row = self.get_trade_transaction(txn_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        margin = _ratio(
            _dec(row.sales_amount) - _dec(row.purchase_amount), _dec(row.sales_amount)
        )
        row.gross_margin_rate = margin
        row.recommended_method = self.recommend_recognition_method(
            row.bears_inventory_risk,
            row.has_pricing_power,
            row.bears_primary_obligation,
        )
        alerts = self.evaluate_trade_alerts(
            _dec(row.sales_amount),
            _dec(row.purchase_amount),
            row.linked_po_ids,
            bool(row.has_logistics_receipt),
            bool(row.is_same_control),
            margin,
        )
        for key, value in alerts.items():
            setattr(row, key, value)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_trade_transactions(
        self,
        alert_only: bool = False,
        revenue_status: Optional[str] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> Tuple[List[TradeBusinessTransaction], int]:
        query = self._tenant_filter(
            self.db.query(TradeBusinessTransaction), TradeBusinessTransaction
        )
        if alert_only:
            query = query.filter(TradeBusinessTransaction.alert_level == "RED")
        if revenue_status:
            query = query.filter(TradeBusinessTransaction.revenue_status == revenue_status)
        total = query.count()
        items = (
            query.order_by(TradeBusinessTransaction.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    def check_trade_revenue_gate(
        self, txn: TradeBusinessTransaction
    ) -> Tuple[bool, Optional[str]]:
        """硬门禁：缺少上游采购关联或物流签收时阻断收入确认。"""
        if not (txn.linked_po_ids or []):
            return False, "贸易业务缺少上游采购关联单据，禁止收入确认"
        if not txn.has_logistics_receipt:
            return False, "贸易业务缺少物流签收凭证，禁止收入确认"
        return True, None

    def confirm_trade_revenue(
        self, txn_id: int, data: Optional[TradeConfirmRequest] = None
    ) -> TradeBusinessTransaction:
        txn = self.get_trade_transaction(txn_id)
        ok, reason = self.check_trade_revenue_gate(txn)
        if not ok:
            txn.revenue_status = "BLOCKED"
            txn.block_reason = reason
            self.db.commit()
            self.db.refresh(txn)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
        if data:
            if data.finance_review_method:
                txn.finance_review_method = data.finance_review_method
            if data.finance_review_conclusion:
                txn.finance_review_conclusion = data.finance_review_conclusion
        if not txn.finance_review_method:
            txn.finance_review_method = txn.recommended_method
        if not txn.finance_review_conclusion:
            txn.finance_review_conclusion = f"按推荐口径 {txn.recommended_method} 确认"
        txn.revenue_status = "CONFIRMED"
        txn.block_reason = None
        self.db.commit()
        self.db.refresh(txn)
        return txn
