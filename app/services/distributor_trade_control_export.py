# -*- coding: utf-8 -*-
"""
IPO 内控模块 4 审计证据导出辅助
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.distributor_trade_control import (
    DistributorSellthroughReport,
    SparePartSalesOrder,
    TradeBusinessTransaction,
)


def rows_to_csv(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return ""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def export_sellthrough_summary(
    db: Session,
    tenant_id: Optional[int],
    period_year: Optional[int] = None,
    period_month: Optional[int] = None,
) -> List[Dict[str, Any]]:
    query = db.query(DistributorSellthroughReport)
    if tenant_id is not None:
        query = query.filter(DistributorSellthroughReport.tenant_id == tenant_id)
    if period_year is not None:
        query = query.filter(DistributorSellthroughReport.period_year == period_year)
    if period_month is not None:
        query = query.filter(DistributorSellthroughReport.period_month == period_month)
    rows = []
    for item in query.order_by(DistributorSellthroughReport.id.asc()).all():
        rows.append(
            {
                "id": item.id,
                "distributor_id": item.distributor_id,
                "period_year": item.period_year,
                "period_month": item.period_month,
                "ship_amount": str(item.ship_amount),
                "terminal_sales_amount": str(item.terminal_sales_amount),
                "ending_inventory_amount": str(item.ending_inventory_amount),
                "sellthrough_rate": (
                    str(item.sellthrough_rate) if item.sellthrough_rate is not None else ""
                ),
                "inventory_ratio": (
                    str(item.inventory_ratio) if item.inventory_ratio is not None else ""
                ),
                "alert_level": item.alert_level,
                "alert_reasons": ";".join(item.alert_reasons or []),
            }
        )
    return rows


def export_spare_part_completeness(
    db: Session,
    tenant_id: Optional[int],
    check_gate,
) -> List[Dict[str, Any]]:
    query = db.query(SparePartSalesOrder)
    if tenant_id is not None:
        query = query.filter(SparePartSalesOrder.tenant_id == tenant_id)
    rows = []
    for item in query.order_by(SparePartSalesOrder.id.asc()).all():
        ok, reason = check_gate(item)
        rows.append(
            {
                "id": item.id,
                "order_no": item.order_no,
                "customer_name": item.customer_name,
                "sale_type": item.sale_type,
                "amount": str(item.amount),
                "has_logistics_receipt_attachment": item.has_logistics_receipt_attachment,
                "has_customer_receipt_attachment": item.has_customer_receipt_attachment,
                "revenue_status": item.revenue_status,
                "docs_complete": ok if item.sale_type == "PAID" else False,
                "block_or_note": reason or "",
            }
        )
    return rows


def export_trade_method_worksheet(
    db: Session, tenant_id: Optional[int]
) -> List[Dict[str, Any]]:
    query = db.query(TradeBusinessTransaction)
    if tenant_id is not None:
        query = query.filter(TradeBusinessTransaction.tenant_id == tenant_id)
    rows = []
    for item in query.order_by(TradeBusinessTransaction.id.asc()).all():
        rows.append(
            {
                "id": item.id,
                "sales_order_no": item.sales_order_no,
                "customer_name": item.customer_name,
                "sales_amount": str(item.sales_amount),
                "purchase_amount": str(item.purchase_amount),
                "gross_margin_rate": (
                    str(item.gross_margin_rate) if item.gross_margin_rate is not None else ""
                ),
                "linked_po_ids": ",".join(str(x) for x in (item.linked_po_ids or [])),
                "has_logistics_receipt": item.has_logistics_receipt,
                "bears_inventory_risk": item.bears_inventory_risk,
                "has_pricing_power": item.has_pricing_power,
                "bears_primary_obligation": item.bears_primary_obligation,
                "recommended_method": item.recommended_method or "",
                "finance_review_method": item.finance_review_method or "",
                "finance_review_conclusion": item.finance_review_conclusion or "",
                "alert_level": item.alert_level,
                "alert_reasons": ";".join(item.alert_reasons or []),
                "revenue_status": item.revenue_status,
            }
        )
    return rows


def build_export_payload(
    report_type: str,
    data: List[Dict[str, Any]],
    fmt: str = "json",
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "report_type": report_type,
        "format": fmt,
        "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "row_count": len(data),
        "data": data,
    }
    if fmt == "csv":
        result["csv_content"] = rows_to_csv(data)
    return result


def resolve_export_data(
    db: Session,
    tenant_id: Optional[int],
    report_type: str,
    check_spare_gate,
    period_year: Optional[int] = None,
    period_month: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if report_type == "sellthrough_summary":
        return export_sellthrough_summary(db, tenant_id, period_year, period_month)
    if report_type == "spare_part_completeness":
        return export_spare_part_completeness(db, tenant_id, check_spare_gate)
    if report_type == "trade_method_worksheet":
        return export_trade_method_worksheet(db, tenant_id)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"不支持的报告类型: {report_type}",
    )
