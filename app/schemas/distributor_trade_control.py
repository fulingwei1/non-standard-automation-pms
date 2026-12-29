# -*- coding: utf-8 -*-
"""
IPO 内控模块 4 Schema：经销商终端穿透 + 零配件/贸易收入确认
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ==================== 经销商 ====================


class DistributorCreate(BaseModel):
    """创建经销商"""

    code: str = Field(max_length=50, description="经销商编码")
    name: str = Field(max_length=200, description="经销商名称")
    region: Optional[str] = Field(default=None, max_length=100)
    mode: str = Field(default="BUYOUT", description="BUYOUT/AGENCY")
    credit_level: Optional[str] = None
    credit_limit: Decimal = Field(default=Decimal("0"))
    annual_target_amount: Decimal = Field(default=Decimal("0"))
    rebate_rate: Decimal = Field(default=Decimal("0"))
    return_policy: Optional[str] = None
    is_related_party: bool = False
    is_active: bool = True
    remark: Optional[str] = None


class DistributorUpdate(BaseModel):
    """更新经销商"""

    name: Optional[str] = None
    region: Optional[str] = None
    mode: Optional[str] = None
    credit_level: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    annual_target_amount: Optional[Decimal] = None
    rebate_rate: Optional[Decimal] = None
    return_policy: Optional[str] = None
    is_related_party: Optional[bool] = None
    is_active: Optional[bool] = None
    remark: Optional[str] = None


class DistributorResponse(BaseModel):
    """经销商响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    code: str
    name: str
    region: Optional[str] = None
    mode: str
    credit_level: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    annual_target_amount: Optional[Decimal] = None
    rebate_rate: Optional[Decimal] = None
    return_policy: Optional[str] = None
    is_related_party: bool = False
    is_active: bool = True
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ==================== 终端穿透台账 ====================


class SellthroughReportCreate(BaseModel):
    """创建终端穿透台账"""

    distributor_id: int
    period_year: int
    period_month: int = Field(ge=1, le=12)
    ship_amount: Decimal = Field(default=Decimal("0"))
    terminal_customer_name: Optional[str] = None
    terminal_receipt_date: Optional[date] = None
    terminal_sales_amount: Decimal = Field(default=Decimal("0"))
    ending_inventory_amount: Decimal = Field(default=Decimal("0"))
    return_amount: Decimal = Field(default=Decimal("0"))
    remark: Optional[str] = None


class SellthroughReportResponse(BaseModel):
    """终端穿透台账响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    distributor_id: int
    period_year: int
    period_month: int
    ship_amount: Decimal
    terminal_customer_name: Optional[str] = None
    terminal_receipt_date: Optional[date] = None
    terminal_sales_amount: Decimal
    ending_inventory_amount: Decimal
    return_amount: Decimal
    sellthrough_rate: Optional[Decimal] = None
    inventory_ratio: Optional[Decimal] = None
    is_quarter_end_push: bool = False
    is_year_end_push: bool = False
    alert_level: str = "NONE"
    alert_reasons: Optional[List[str]] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ==================== 返利计提 ====================


class RebateCreate(BaseModel):
    """创建返利计提"""

    distributor_id: int
    period_year: int
    period_month: int = Field(ge=1, le=12)
    base_sales_amount: Decimal = Field(default=Decimal("0"))
    rebate_rate: Optional[Decimal] = None
    remark: Optional[str] = None


class RebateResponse(BaseModel):
    """返利计提响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    distributor_id: int
    period_year: int
    period_month: int
    base_sales_amount: Decimal
    rebate_rate: Decimal
    rebate_amount: Decimal
    reduces_revenue: bool = True
    status: str = "ACCRUED"
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ==================== 零配件销售 ====================


class SparePartOrderCreate(BaseModel):
    """创建零配件销售订单"""

    order_no: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    order_date: date
    amount: Decimal = Field(default=Decimal("0"))
    sale_type: str = Field(default="PAID", description="PAID/WARRANTY_FREE")
    outbound_no: Optional[str] = None
    logistics_receipt_no: Optional[str] = None
    customer_confirm_no: Optional[str] = None
    has_logistics_receipt_attachment: bool = False
    has_customer_receipt_attachment: bool = False
    invoice_no: Optional[str] = None
    remark: Optional[str] = None


class SparePartOrderUpdate(BaseModel):
    """更新零配件销售订单（签收/附件等）"""

    outbound_no: Optional[str] = None
    logistics_receipt_no: Optional[str] = None
    customer_confirm_no: Optional[str] = None
    has_logistics_receipt_attachment: Optional[bool] = None
    has_customer_receipt_attachment: Optional[bool] = None
    invoice_no: Optional[str] = None
    remark: Optional[str] = None


class SparePartConfirmRequest(BaseModel):
    """确认收入请求"""

    force: bool = Field(default=False, description="仅测试用，生产忽略")


class SparePartOrderResponse(BaseModel):
    """零配件销售订单响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    order_no: str
    customer_name: str
    order_date: date
    amount: Decimal
    sale_type: str
    revenue_category: Optional[str] = None
    expense_category: Optional[str] = None
    outbound_no: Optional[str] = None
    logistics_receipt_no: Optional[str] = None
    customer_confirm_no: Optional[str] = None
    has_logistics_receipt_attachment: bool = False
    has_customer_receipt_attachment: bool = False
    invoice_no: Optional[str] = None
    revenue_status: str = "DRAFT"
    block_reason: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ==================== 贸易业务 ====================


class TradeTransactionCreate(BaseModel):
    """创建贸易业务单据"""

    sales_order_no: str = Field(max_length=50)
    customer_name: str = Field(max_length=200)
    sales_amount: Decimal = Field(default=Decimal("0"))
    purchase_amount: Decimal = Field(default=Decimal("0"))
    linked_po_ids: Optional[List[int]] = None
    linked_receipt_nos: Optional[List[str]] = None
    has_logistics_receipt: bool = False
    bears_inventory_risk: Optional[bool] = None
    has_pricing_power: Optional[bool] = None
    bears_primary_obligation: Optional[bool] = None
    is_same_control: bool = False
    remark: Optional[str] = None


class TradeTransactionUpdate(BaseModel):
    """更新贸易业务单据"""

    linked_po_ids: Optional[List[int]] = None
    linked_receipt_nos: Optional[List[str]] = None
    has_logistics_receipt: Optional[bool] = None
    bears_inventory_risk: Optional[bool] = None
    has_pricing_power: Optional[bool] = None
    bears_primary_obligation: Optional[bool] = None
    is_same_control: Optional[bool] = None
    finance_review_method: Optional[str] = None
    finance_review_conclusion: Optional[str] = None
    remark: Optional[str] = None


class TradeConfirmRequest(BaseModel):
    """贸易收入确认请求"""

    finance_review_method: Optional[str] = Field(
        default=None, description="财务复核口径 GROSS/NET"
    )
    finance_review_conclusion: Optional[str] = None


class TradeTransactionResponse(BaseModel):
    """贸易业务单据响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tenant_id: Optional[int] = None
    sales_order_no: str
    customer_name: str
    sales_amount: Decimal
    purchase_amount: Decimal
    linked_po_ids: Optional[List[int]] = None
    linked_receipt_nos: Optional[List[str]] = None
    has_logistics_receipt: bool = False
    gross_margin_rate: Optional[Decimal] = None
    bears_inventory_risk: Optional[bool] = None
    has_pricing_power: Optional[bool] = None
    bears_primary_obligation: Optional[bool] = None
    recommended_method: Optional[str] = None
    finance_review_method: Optional[str] = None
    finance_review_conclusion: Optional[str] = None
    is_same_control: bool = False
    is_circular_trade: bool = False
    alert_level: str = "NONE"
    alert_reasons: Optional[List[str]] = None
    revenue_status: str = "DRAFT"
    block_reason: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ==================== 导出 ====================


class ExportRequest(BaseModel):
    """审计证据导出请求"""

    report_type: str = Field(
        description="sellthrough_summary / spare_part_completeness / trade_method_worksheet"
    )
    format: str = Field(default="json", description="json/csv")
    period_year: Optional[int] = None
    period_month: Optional[int] = None


class ExportPayload(BaseModel):
    """导出结果"""

    report_type: str
    format: str
    generated_at: str
    row_count: int
    data: List[Dict[str, Any]]
    csv_content: Optional[str] = None
