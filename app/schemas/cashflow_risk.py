# -*- coding: utf-8 -*-
"""回款风控 API 请求体。"""

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ConfigUpdateRequest(BaseModel):
    annual_capital_cost_rate: Optional[Decimal] = Field(None, description="年化资金成本率%")
    net_margin_redline: Optional[Decimal] = Field(None, description="扣息后净毛利红线%")
    enable_special_ship: Optional[bool] = Field(None, description="允许带欠款特批发货")
    warranty_remind_days: Optional[int] = Field(None, ge=1, le=365)


class OccupationCalculateRequest(BaseModel):
    contract_amount: Decimal
    total_cost: Decimal
    payment_scheme: Optional[str] = None
    payment_ratios: Optional[List[Decimal]] = None
    payment_node_days: Optional[List[int]] = None
    payment_types: Optional[List[str]] = None
    cost_schedule: Optional[List[Dict[str, Any]]] = None
    annual_capital_cost_rate: Optional[Decimal] = None
    net_margin_redline: Optional[Decimal] = None
    project_id: Optional[int] = None
    quote_id: Optional[int] = None
    contract_id: Optional[int] = None
    save_snapshot: bool = False
    scheme_name: str = ""


class OccupationCompareRequest(BaseModel):
    contract_amount: Decimal
    total_cost: Decimal
    payment_node_days: Optional[List[int]] = None
    payment_types: Optional[List[str]] = None
    cost_schedule: Optional[List[Dict[str, Any]]] = None
    annual_capital_cost_rate: Optional[Decimal] = None
    net_margin_redline: Optional[Decimal] = None
    schemes: List[Dict[str, Any]] = Field(
        ..., description="对比方案列表，含 payment_scheme/payment_ratios/scheme_name"
    )


class SpecialShipSubmitRequest(BaseModel):
    delivery_order_id: int
    justification: str = ""


class SpecialShipReviewRequest(BaseModel):
    approve: bool
    review_note: str = ""


class CollectionFollowupCreate(BaseModel):
    payment_plan_id: int
    contact_name: str = ""
    collection_method: str = "CALL"
    result_note: str = ""
    promised_payment_date: Optional[date] = None
    next_follow_up_date: Optional[date] = None
